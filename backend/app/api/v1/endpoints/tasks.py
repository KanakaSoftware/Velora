"""Task card endpoints: generate, list, edit, save, board status, sections and export."""

import json
from collections import Counter
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUserEmailDep, DbDep, OwnedRunDep, RunSettingsDep, not_found
from app.api.v1.endpoints.runs import build_run_outs
from app.core.logging_config import bind_request_context, get_logger
from app.db.base import utcnow
from app.db.models import Run, RunStatus, Task
from app.repositories import projects, run_documents, runs, tasks
from app.repositories.run_documents import TASKS_KEY
from app.repositories.tasks import BOARD_TYPES
from app.schemas.messages import make_tasks_output_entry
from app.schemas.runs import RunOut
from app.schemas.tasks import (
    BOARD_STATUSES,
    DeletedCard,
    DeleteTaskOut,
    FinalizedListOut,
    GenerateRequest,
    GenerateResponse,
    ListName,
    SectionOut,
    SectionsOut,
    StatusPatch,
    TaskListOut,
    TaskOut,
    TaskPatch,
    TaskSummary,
    TasksView,
    UnlinkedCard,
    round_points,
)
from app.services import workflow_service
from app.services.scheduler import (
    children_by_parent, depth_first, is_leaf, leaves_of, overflow_working_days, schedule,
)
from app.services.sections import latest_doc_versions, list_sections, specs_changed, stale_checker, without_pm
from app.services.storage import build_storage_key, get_storage
from app.services.task_generation import PARENT_TYPE

logger = get_logger(__name__)

run_router = APIRouter()
task_router = APIRouter()

_SAVED_DETAIL = "Saved task lists can't be edited. Regenerate to change them."
_GENERATING_DETAIL = "Task cards are being created. Try again when they are ready."
_CONFIRM_DETAIL = "Regenerating will replace your edited draft."
_GENERATE_CONFLICTS = {
    RunStatus.GENERATING_TASKS: "Task cards are already being created.",
    RunStatus.GENERATING_SPEC: "Wait until the documents are ready.",
    RunStatus.QNA_RUNNING: "Wait until the documents are ready.",
    RunStatus.QNA_WAITING: "Wait until the documents are ready.",
    RunStatus.CREATED: "This run has no documents to create tasks from.",
    RunStatus.FAILED: "This run has no documents to create tasks from.",
}
_STORY_FIELDS = ("persona", "narrative", "linked_br")
_RESCHEDULE_FIELDS = ("estimate", "depends_on")

ListQuery = Annotated[ListName | None, Query(alias="list")]
TasksViewQuery = Annotated[TasksView | None, Query(alias="list")]


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail)


async def get_owned_task(task_id: str, user_email: CurrentUserEmailDep, db: DbDep) -> Task:
    """404 unless the card's run is owned by the caller and not deleted."""
    task = await tasks.get(db, task_id)
    if task is None or await runs.get_for_user(db, task.run_id, user_email) is None:
        raise not_found()
    return task


OwnedTaskDep = Annotated[Task, Depends(get_owned_task)]


# ── Read model ────────────────────────────────────────────────────────────────

async def _is_finalized(db: AsyncSession, run: Run, list_no: int) -> bool:
    """Whether the list was saved (it has a tasks.json row), current or superseded."""
    return await run_documents.get_version(db, run.session_id, TASKS_KEY, list_no) is not None


def _never_stale(refs: list[str]) -> bool:
    """Superseded cards are not checked for stale spec_refs."""
    return False


async def _card_view(db: AsyncSession, run: Run, card: Task) -> tuple[Callable[[list[str]], bool], bool] | None:
    """(stale check, superseded) for the card's list; None if the list is neither the draft nor finalized."""
    if card.list_no == run.draft_list_no:
        return await _stale_checker(db, run, "draft"), False
    if card.list_no == run.final_list_no:
        return await _stale_checker(db, run, "final"), False
    if await _is_finalized(db, run, card.list_no):
        return _never_stale, True
    return None


def _source_versions(run: Run, list_name: ListName) -> dict[str, int]:
    return (run.task_source_versions if list_name == "draft" else run.final_source_versions) or {}


def _task_out(
    card: Task, children: dict, is_stale: Callable[[list[str]], bool], superseded: bool = False
) -> TaskOut:
    """TaskOut with roll-ups for epics and for stories and tasks that have children."""
    out = TaskOut.model_validate(card)
    out.stale = is_stale(card.spec_refs)
    out.superseded = superseded
    if not is_leaf(card, children):
        leaves = leaves_of(card, children)
        starts = [leaf.planned_start for leaf in leaves if leaf.planned_start]
        ends = [leaf.planned_end for leaf in leaves if leaf.planned_end]
        out.planned_start = min(starts) if starts else None
        out.planned_end = max(ends) if ends else None
        out.estimate_total = _total(card, children)
    return out


def _total(card: Task, children: dict) -> float:
    """The sum of the estimates of the leaves at or under `card`."""
    return round_points(sum(leaf.estimate or 0 for leaf in leaves_of(card, children)))


async def _stale_checker(db: AsyncSession, run: Run, list_name: ListName) -> Callable[[list[str]], bool]:
    latest = await latest_doc_versions(db, run.session_id)
    return await stale_checker(db, run, _source_versions(run, list_name), latest)


async def build_list_out(
    db: AsyncSession, run: Run, list_name: ListName, cards: list[Task] | None = None
) -> TaskListOut:
    """The GET …/tasks body for the run's draft or final list."""
    list_no = run.draft_list_no if list_name == "draft" else run.final_list_no
    if cards is None:
        cards = await tasks.get_list(db, run.session_id, list_no)
    source = _source_versions(run, list_name)
    latest = await latest_doc_versions(db, run.session_id)
    is_stale = await stale_checker(db, run, source, latest)
    children = children_by_parent(cards)
    leaves = [c for c in cards if is_leaf(c, children)]
    board = [c for c in cards if c.item_type in BOARD_TYPES]
    by_status = {s: sum(1 for c in board if c.status == s) for s in BOARD_STATUSES}
    starts = [c.planned_start for c in leaves if c.planned_start]
    ends = [c.planned_end for c in leaves if c.planned_end]
    per_type = Counter(c.item_type for c in cards)
    days_late = overflow_working_days(ends, run.target_end_date)
    return TaskListOut(
        run_id=run.session_id,
        list_name=list_name,
        list_no=list_no,
        source_versions=source,
        specs_changed_since_tasks=specs_changed(source, latest),
        schedule_overflow=days_late > 0,
        overflow_working_days=days_late,
        summary=TaskSummary(
            epics=per_type["epic"], stories=per_type["story"], tasks=per_type["task"], subtasks=per_type["subtask"],
            planned_start=min(starts) if starts else None,
            planned_end=max(ends) if ends else None,
            by_status=by_status,
            done=by_status["done"],
            total=len(board),
        ),
        tasks=[_task_out(c, children, is_stale) for c in depth_first(None, children)],
    )


async def build_board_out(db: AsyncSession, run: Run) -> TaskListOut:
    """The GET …/tasks?list=board body: the current list, then older finalized lists (superseded), newest first."""
    out = await build_list_out(db, run, "final")
    out.list_name = "board"
    out.lists = []
    for row in await run_documents.finalized_lists(db, run.session_id):
        superseded = row.version != run.final_list_no
        out.lists.append(FinalizedListOut(list_no=row.version, finalized_at=row.created_at, superseded=superseded))
        if superseded:
            children = children_by_parent(await tasks.get_list(db, run.session_id, row.version))
            out.tasks += [_task_out(c, children, _never_stale, True) for c in depth_first(None, children)]
    return out


def _requested_list(run: Run, requested: TasksView | None) -> TasksView:
    """The requested list, defaulting to the draft if present, else the final list; 404 if missing."""
    list_name = requested or ("draft" if run.draft_list_no else "final")
    if (run.draft_list_no if list_name == "draft" else run.final_list_no) is None:
        raise not_found()
    return list_name


# ── Run-scoped endpoints ──────────────────────────────────────────────────────

@run_router.post(
    "/{run_id}/tasks/generate",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=GenerateResponse,
    dependencies=[RunSettingsDep],
)
async def generate_tasks(run: OwnedRunDep, db: DbDep, body: Annotated[GenerateRequest | None, Body()] = None):
    """Start (or restart) task card generation in the background; poll GET /runs/{id}/status."""
    run_id = run.session_id
    bind_request_context(session_id=run_id)
    confirm = body.confirm if body else False
    async with workflow_service.run_lock(run_id):
        await db.refresh(run)
        if run.status in (RunStatus.TASKS_DRAFT, RunStatus.TASKS_FINALIZED):
            edited = await tasks.count_edited(db, run)
            if edited and not confirm:
                return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={
                    "detail": _CONFIRM_DETAIL,
                    "code": "confirm_required",
                    "edited_draft_cards": edited,
                })
        elif run.status != RunStatus.SPEC_READY:
            raise _conflict(_GENERATE_CONFLICTS[run.status])

        list_no = run.next_list_no
        run.previous_status = run.status
        run.status = RunStatus.GENERATING_TASKS
        run.next_list_no = list_no + 1
        await projects.touch(db, run.project_id)
        await db.commit()
        workflow_service.start_tasks_job(run_id, list_no, run.user_email)
    return GenerateResponse(run_id=run_id, status=RunStatus.GENERATING_TASKS, list_no=list_no)


@run_router.get("/{run_id}/tasks", response_model=TaskListOut)
async def get_tasks(run: OwnedRunDep, db: DbDep, list_name: TasksViewQuery = None):
    list_name = _requested_list(run, list_name)
    if list_name == "board":
        return await build_board_out(db, run)
    return await build_list_out(db, run, list_name)


@run_router.post("/{run_id}/tasks/finalize", response_model=TaskListOut)
async def finalize_tasks(run: OwnedRunDep, db: DbDep):
    """Save the draft as the current list; earlier saved lists stay (superseded). Board cards start in backlog."""
    run_id = run.session_id
    bind_request_context(session_id=run_id)
    async with workflow_service.run_lock(run_id):
        await db.refresh(run)
        if run.status != RunStatus.TASKS_DRAFT:
            raise _conflict("There is no task draft to save.")
        storage = await get_storage(db)
        if storage is None:
            raise RuntimeError("Document storage is not configured.")

        cards = await tasks.get_list(db, run_id, run.draft_list_no)
        for card in cards:
            card.status = None if card.item_type == "epic" else "backlog"
        run.final_list_no, run.draft_list_no = run.draft_list_no, None
        run.final_source_versions, run.task_source_versions = run.task_source_versions, None
        run.tasks_finalized_at = utcnow()
        run.status = RunStatus.TASKS_FINALIZED
        run.schedule_overflow, run.overflow_working_days = False, 0

        out = await build_list_out(db, run, "final", cards)
        saved = out.model_dump(mode="json", by_alias=True)
        for task in saved["tasks"]:
            del task["stale"], task["superseded"]
        key = build_storage_key(
            run.user_email, run.project_id, run_id, "tasks", f"v{run.final_list_no}", "tasks.json"
        )
        await storage.write(key, json.dumps(saved, indent=2).encode(), "application/json")
        # Commits the list changes together with the tasks.json row.
        await run_documents.add(db, run_id, TASKS_KEY, run.final_list_no, key, stage_no=run.current_stage_no)
        await runs.append_message(
            run_id, make_tasks_output_entry(run.current_stage_no, f"Task list saved ({len(cards)} cards)")
        )
        logger.info("tasks.finalized", run_id=run_id, list_no=run.final_list_no, cards=len(cards))
    return out


@run_router.delete("/{run_id}/tasks/draft", response_model=RunOut)
async def discard_draft(run: OwnedRunDep, db: DbDep):
    """Drop the draft without saving; saved lists, if any, are untouched."""
    run_id = run.session_id
    bind_request_context(session_id=run_id)
    async with workflow_service.run_lock(run_id):
        await db.refresh(run)
        if run.status != RunStatus.TASKS_DRAFT:
            raise _conflict("There is no task draft to discard.")
        await tasks.delete_list(db, run_id, run.draft_list_no)
        run.draft_list_no = None
        run.task_source_versions = None
        run.schedule_overflow, run.overflow_working_days = False, 0
        run.status = RunStatus.TASKS_FINALIZED if run.final_list_no else RunStatus.SPEC_READY
        await projects.touch(db, run.project_id)
        await db.commit()
        logger.info("tasks.draft_discarded", run_id=run_id)
        return (await build_run_outs(db, [run]))[0]


@run_router.get("/{run_id}/sections", response_model=SectionsOut)
async def get_sections(run: OwnedRunDep, db: DbDep, list_name: ListQuery = None):
    """Sections a card may link to: the list's source versions, else the latest documents."""
    if list_name is None and not (run.draft_list_no or run.final_list_no):
        source = await latest_doc_versions(db, run.session_id)
    else:
        source = _source_versions(run, _requested_list(run, list_name))
    source = without_pm(source)
    sections = await list_sections(db, run, source)
    return SectionsOut(
        source_versions=source,
        sections=[SectionOut(id=s.id, doc=s.doc, version=s.version, heading=s.heading, level=s.level) for s in sections],
    )


@run_router.get("/{run_id}/tasks/export")
async def export_tasks(run: OwnedRunDep, db: DbDep):
    """Download the stored tasks.json of the current final list."""
    if run.final_list_no is None:
        raise not_found()
    row = await run_documents.get_version(db, run.session_id, TASKS_KEY, run.final_list_no)
    if row is None:
        raise not_found()
    storage = await get_storage(db)
    if storage is None:
        raise RuntimeError("Document storage is not configured.")
    return Response(
        content=await storage.read(row.storage_key),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="run-{run.run_number}-tasks.json"'},
    )


# ── Card-scoped endpoints ─────────────────────────────────────────────────────

async def _locked_draft_card(db: AsyncSession, run: Run, task_id: str) -> tuple[Task, list[Task]]:
    """Inside the run's lock: the card and its list, fresh from the database, if it may be edited."""
    await db.refresh(run)
    card = await tasks.get(db, task_id)
    if card is None:
        raise not_found()
    if card.list_no != run.draft_list_no:
        raise _conflict(_SAVED_DETAIL)
    if run.status == RunStatus.GENERATING_TASKS:
        raise _conflict(_GENERATING_DETAIL)
    cards = await tasks.get_list(db, run.session_id, card.list_no)
    return card, cards


def _check_depends_on(card: Task, ids: list[str], by_id: dict[str, Task]) -> None:
    """Same item_type, same list, not itself, no cycle."""
    if card.id in ids:
        raise _invalid("A card can't depend on itself.")
    if any(i not in by_id or by_id[i].item_type != card.item_type for i in ids):
        raise _invalid("depends_on must list cards of the same type in the same list.")
    stack, seen = list(ids), set()
    while stack:
        current = stack.pop()
        if current == card.id:
            raise _invalid("depends_on would create a dependency cycle.")
        if current not in seen and current in by_id:
            seen.add(current)
            stack.extend(by_id[current].depends_on)


def _move(card: Task, parent_id: str | None, position: int | None, cards: list[Task], by_id: dict[str, Task]) -> bool:
    """Place the card under parent_id at position, renumbering siblings; returns whether the parent changed."""
    if card.item_type == "epic":
        if parent_id is not None:
            raise _invalid("Epics can't have a parent.")
    elif parent_id not in by_id or by_id[parent_id].item_type != PARENT_TYPE[card.item_type]:
        raise _invalid(f"parent_id must be a card of type {PARENT_TYPE[card.item_type]} in the same list.")

    ordered = sorted(cards, key=lambda c: c.position)
    old_siblings = [c for c in ordered if c.parent_id == card.parent_id and c is not card]
    moved = parent_id != card.parent_id
    if moved:
        for n, sibling in enumerate(old_siblings):
            sibling.position = n
        siblings = [c for c in ordered if c.parent_id == parent_id and c is not card]
        index = len(siblings) if position is None else min(position, len(siblings))
    else:
        siblings = old_siblings
        index = min(card.position if position is None else position, len(siblings))
    siblings.insert(index, card)
    card.parent_id = parent_id
    for n, sibling in enumerate(siblings):
        sibling.position = n
    return moved


def _clear_new_parent_estimates(before: dict, after: dict, cards: list[Task]) -> None:
    """After a move: a story or task that got its first child loses its estimate. One left with no
    children keeps its null estimate (0 points) until the user sets one."""
    for card in cards:
        if card.item_type != "epic" and is_leaf(card, before) and not is_leaf(card, after):
            card.estimate = card.estimate_unit = None


def _reschedule(run: Run, cards: list[Task]) -> None:
    """Re-plan the draft list and store its delay on the run."""
    run.schedule_overflow, run.overflow_working_days = schedule(
        cards, run.start_date, run.target_end_date, run.hours_per_point
    )


@task_router.get("/{task_id}", response_model=TaskOut)
async def get_task(task: OwnedTaskDep, db: DbDep):
    run = await runs.get(db, task.run_id)
    view = await _card_view(db, run, task)
    if view is None:
        raise not_found()
    cards = await tasks.get_list(db, run.session_id, task.list_no)
    return _task_out(task, children_by_parent(cards), *view)


@task_router.patch("/{task_id}", response_model=TaskOut)
async def patch_task(body: TaskPatch, task: OwnedTaskDep, db: DbDep):
    """Edit a draft card; re-schedules the list when estimate, depends_on or parent_id change."""
    run = await runs.get(db, task.run_id)
    async with workflow_service.run_lock(run.session_id):
        card, cards = await _locked_draft_card(db, run, task.id)
        by_id = {c.id: c for c in cards}
        before = children_by_parent(cards)
        fields = body.model_dump(include=body.model_fields_set)

        if "type" in fields and card.item_type not in ("task", "subtask"):
            raise _invalid("type can only be set on tasks and sub-tasks.")
        if any(f in fields for f in _STORY_FIELDS) and card.item_type != "story":
            raise _invalid("persona, narrative and linked_br can only be set on stories.")
        if "estimate" in fields:
            if not is_leaf(card, before):
                raise _invalid("Only items with nothing under them have an estimate.")
            fields["estimate_unit"] = None if fields["estimate"] is None else "points"
        if "spec_refs" in fields:
            allowed = {s.id for s in await list_sections(db, run, without_pm(run.task_source_versions or {}))}
            unknown = [r for r in fields["spec_refs"] if r not in allowed]
            if unknown:
                raise _invalid(f"Unknown spec_refs: {', '.join(unknown)}")
            fields["spec_refs"] = list(dict.fromkeys(fields["spec_refs"]))
        if "depends_on" in fields:
            _check_depends_on(card, fields["depends_on"], by_id)
            fields["depends_on"] = list(dict.fromkeys(fields["depends_on"]))

        reschedule = any(f in fields and fields[f] != getattr(card, f) for f in _RESCHEDULE_FIELDS)
        if "parent_id" in fields or "position" in fields:
            parent_id = fields.pop("parent_id", card.parent_id)
            if _move(card, parent_id, fields.pop("position", None), cards, by_id):
                reschedule = True
                _clear_new_parent_estimates(before, children_by_parent(cards), cards)
        tasks.update(card, fields)
        if reschedule:
            _reschedule(run, cards)
        await projects.touch(db, run.project_id)
        await db.commit()
        return _task_out(card, children_by_parent(cards), lambda refs: False)


@task_router.delete("/{task_id}", response_model=DeleteTaskOut)
async def delete_task(task: OwnedTaskDep, db: DbDep):
    """Delete a draft card with its descendants and unlink it from other cards' depends_on."""
    run = await runs.get(db, task.run_id)
    async with workflow_service.run_lock(run.session_id):
        card, cards = await _locked_draft_card(db, run, task.id)
        before = children_by_parent(cards)
        deleted = depth_first(card, before)
        deleted_ids = {c.id for c in deleted}
        await tasks.delete_with_children(db, deleted)
        remaining = [c for c in cards if c.id not in deleted_ids]
        unlinked = tasks.remove_from_depends_on(remaining, deleted_ids)
        _reschedule(run, remaining)
        await projects.touch(db, run.project_id)
        await db.commit()
        return DeleteTaskOut(
            deleted=[DeletedCard(id=c.id, item_key=c.item_key) for c in deleted],
            unlinked=[UnlinkedCard(id=c.id, item_key=c.item_key, title=c.title) for c in unlinked],
        )


@task_router.patch("/{task_id}/status", response_model=TaskOut)
async def patch_task_status(body: StatusPatch, task: OwnedTaskDep, db: DbDep):
    """Move a story, task or sub-task of a saved list (current or superseded) to another board column."""
    run = await runs.get(db, task.run_id)
    async with workflow_service.run_lock(run.session_id):
        await db.refresh(run)
        card = await tasks.get(db, task.id)
        if card is None:
            raise not_found()
        if card.item_type == "epic":
            raise _invalid("Epics are not on the board.")
        if card.list_no == run.draft_list_no or not await _is_finalized(db, run, card.list_no):
            raise _conflict("Status can be changed after the task list is saved.")
        card.status = body.status
        await projects.touch(db, run.project_id)
        await db.commit()
        cards = await tasks.get_list(db, run.session_id, card.list_no)
        return _task_out(card, children_by_parent(cards), *await _card_view(db, run, card))
