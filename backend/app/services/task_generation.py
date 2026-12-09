"""Task card generation: pm.md → extraction agent → validated, scheduled draft list."""

import asyncio
import json
import re
import uuid

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.task_extractor.agent import task_extractor_agent
from app.agents.task_extractor.schemas import ExtractedItem, TaskList
from app.core.constants import MAX_ESTIMATE_POINTS, PRIORITIES, TASK_EXTRACT_CHUNK_CHARS
from app.core.llm import is_model_error, model_scope
from app.core.logging_config import get_logger
from app.core.parsing import is_invalid_output, run_agent_with_schema_retry
from app.db.models import Run, RunStatus, Task
from app.db.session import session_scope, use_database
from app.orchestrator.planner import AGENT_OUTPUT_MAP
from app.repositories import projects, run_documents, runs, tasks
from app.schemas.messages import TASKS_INTERRUPTED_TEXT, make_error_entry, make_tasks_output_entry
from app.schemas.tasks import round_points
from app.services.scheduler import children_by_parent, is_leaf, schedule
from app.services.sections import PM_DOC, Section, latest_doc_versions, list_sections, without_pm
from app.services.storage import get_storage

logger = get_logger(__name__)

NO_PLAN_MESSAGE = "This run has no project plan (pm.md) to create tasks from."
TASK_TYPES = {"frontend", "backend", "database", "api", "security", "qa", "devops", "documentation"}
PARENT_TYPE = {"story": "epic", "task": "story", "subtask": "task"}
UNASSIGNED_EPIC_KEY = "EP-00"

_EPIC_LINE = re.compile(r"^\s*\**EPIC:\s*EP-\d+")
_WBS_END = re.compile(r"artifact 2|implementation plan", re.IGNORECASE)
_DEFINED_ID = re.compile(
    r"^\s*\**(EPIC|USER STORY|TASK|SUB-TASK):\s*\**\s*((EP|US|T|ST)-\d{2,4})\b", re.MULTILINE
)
_EXTRACTOR_APP = "task_extractor"
_EXTRACTOR_USER = "task_extractor"


class TaskGenerationError(Exception):
    """A failure whose message is safe to show in the error chat entry."""


# ── Job ───────────────────────────────────────────────────────────────────────

async def generate_tasks_job(
    run_id: str, list_no: int, user_email: str, url: str | None = None, kind: str | None = None
) -> None:
    """Background job: build list `list_no` in the database pinned when it was started (`url`);
    on failure or cancellation restore the previous status."""
    with use_database(user_email, url, kind):
        logger.info("tasks.generate.started", run_id=run_id, list_no=list_no)
        try:
            async with model_scope():
                await _generate(run_id, list_no)
        except asyncio.CancelledError:
            logger.warning("tasks.generate.cancelled", run_id=run_id, list_no=list_no)
            await _abandon(run_id, list_no, "interrupted", TASKS_INTERRUPTED_TEXT)
            raise
        except Exception as exc:
            logger.error("tasks.generate.failed", run_id=run_id, list_no=list_no, error=str(exc), exc_info=True)
            if is_model_error(exc):
                await _abandon(run_id, list_no, "model_error", None)
            elif is_invalid_output(exc):
                await _abandon(run_id, list_no, "model_output_error", None)
            else:
                message = str(exc) if isinstance(exc, TaskGenerationError) else None
                await _abandon(run_id, list_no, "tasks_failed", message)


async def _generate(run_id: str, list_no: int) -> None:
    async with session_scope() as db:
        run = await runs.get(db, run_id)
        pm_row = await run_documents.get_version(db, run_id, AGENT_OUTPUT_MAP[PM_DOC][1], None)
        if pm_row is None:
            raise TaskGenerationError(NO_PLAN_MESSAGE)
        storage = await get_storage(db)
        if storage is None:
            raise RuntimeError("Document storage is not configured.")
        pm_markdown = (await storage.read(pm_row.storage_key)).decode("utf-8", errors="replace")
        versions = await latest_doc_versions(db, run_id)
        sections = await list_sections(db, run, without_pm(versions))

    items: list[ExtractedItem] = []
    for chunk in split_pm(pm_markdown):
        items.extend((await _extract(chunk, sections)).items)

    cards, missing = build_cards(items, pm_markdown, {s.id for s in sections}, run_id, list_no)
    overflow, days_late = schedule(cards, run.start_date, run.target_end_date, run.hours_per_point)

    async with session_scope() as db:
        run = await runs.get(db, run_id)
        tasks.insert_list(db, cards)
        if run.draft_list_no is not None:
            await tasks.delete_list(db, run_id, run.draft_list_no)
        run.draft_list_no = list_no
        run.task_source_versions = versions
        run.schedule_overflow = overflow
        run.overflow_working_days = days_late
        run.status = RunStatus.TASKS_DRAFT
        run.previous_status = None
        await projects.touch(db, run.project_id)
        stage_no = run.current_stage_no

    content = f"{len(cards)} task cards are ready"
    projected_end = None
    if days_late:
        projected_end = max(card.planned_end for card in cards if card.planned_end).isoformat()
        content += (
            f". This plan needs about {days_late} more working days than the time set: it would finish on "
            f"{projected_end} instead of {run.target_end_date.isoformat()}."
        )
    await runs.append_message(run_id, make_tasks_output_entry(
        stage_no, content, task_count=len(cards), missing_items=missing,
        overflow_working_days=days_late, projected_end=projected_end,
    ))
    logger.info("tasks.generate.done", run_id=run_id, list_no=list_no, cards=len(cards), missing=missing)


async def _abandon(run_id: str, list_no: int, error_code: str, message: str | None) -> None:
    """Undo an attempt: restore previous_status (only while still generating this list),
    delete the attempt's cards, add an error entry. failed_step and runs.error stay untouched."""
    async with session_scope() as db:
        await db.execute(
            update(Run)
            .where(Run.session_id == run_id, Run.status == RunStatus.GENERATING_TASKS)
            .values(status=Run.previous_status, previous_status=None)
        )
        run = await runs.get(db, run_id)
        if list_no not in (run.draft_list_no, run.final_list_no):
            await tasks.delete_list(db, run_id, list_no)
        await projects.touch(db, run.project_id)
        stage_no = run.current_stage_no
    await runs.append_message(run_id, make_error_entry(stage_no, error_code, message))


async def recover_interrupted(db: AsyncSession, user_email: str | None = None) -> int:
    """Restart recovery for runs left in generating_tasks (only `user_email`'s when given): restore
    previous_status, add an `interrupted` entry and delete cards a crashed attempt left behind."""
    query = select(Run).where(Run.status == RunStatus.GENERATING_TASKS)
    if user_email is not None:
        query = query.where(Run.user_email == user_email)
    stuck = list(await db.scalars(query))
    for run in stuck:
        run.status, run.previous_status = run.previous_status, None
        await tasks.delete_other_lists(db, run)
        await projects.touch(db, run.project_id)
        await db.commit()
        await runs.append_message(
            run.session_id, make_error_entry(run.current_stage_no, "interrupted", TASKS_INTERRUPTED_TEXT)
        )
    return len(stuck)


# ── Extraction ────────────────────────────────────────────────────────────────

def split_pm(pm_markdown: str) -> list[str]:
    """pm.md as one chunk, or one chunk per epic when longer than TASK_EXTRACT_CHUNK_CHARS."""
    if len(pm_markdown) <= TASK_EXTRACT_CHUNK_CHARS:
        return [pm_markdown]
    lines = pm_markdown.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if _EPIC_LINE.match(line)]
    if not starts:
        return [pm_markdown]
    end = next((i for i in range(starts[0] + 1, len(lines)) if _WBS_END.search(lines[i])), len(lines))
    header = "".join(lines[:starts[0]])
    bounds = [s for s in starts if s < end] + [end]
    return [header + "".join(lines[a:b]) for a, b in zip(bounds, bounds[1:])]


async def _extract(pm_chunk: str, sections: list[Section]) -> TaskList:
    """Call the extraction agent with an ephemeral runner (once more if its output is invalid)."""
    runner = Runner(agent=task_extractor_agent, app_name=_EXTRACTOR_APP, session_service=InMemorySessionService())
    payload = json.dumps({
        "pm_markdown": pm_chunk,
        "sections": [{"id": s.id, "heading": s.heading} for s in sections],
    })

    async def run(text: str) -> str:
        """One call in a fresh session, so a retry doesn't resend the first attempt."""
        session = await runner.session_service.create_session(app_name=_EXTRACTOR_APP, user_id=_EXTRACTOR_USER)
        message = genai_types.Content(role="user", parts=[genai_types.Part(text=text)])
        raw = ""
        async for event in runner.run_async(user_id=_EXTRACTOR_USER, session_id=session.id, new_message=message):
            if event.is_final_response() and event.content and event.content.parts:
                raw = "".join(p.text or "" for p in event.content.parts)
        return raw

    return await run_agent_with_schema_retry(run, payload, TaskList)


# ── Validation and normalisation ───────────────────────────────────────

def build_cards(
    items: list[ExtractedItem], pm_markdown: str, section_ids: set[str], run_id: str, list_no: int
) -> tuple[list[Task], list[str]]:
    """Validated cards in depth-first order (parents first), plus the missing pm.md IDs."""
    unique: dict[str, ExtractedItem] = {}
    for item in items:
        if item.item_key in unique:
            logger.warning("tasks.extract.duplicate_key", item_key=item.item_key)
            continue
        unique[item.item_key] = item

    # Attach each item to a parent of the right level, top level first.
    kept: dict[str, ExtractedItem] = {}
    parent_of: dict[str, str | None] = {}
    dropped: list[str] = []
    for item_type in ("epic", "story", "task", "subtask"):
        for item in (i for i in unique.values() if i.item_type == item_type):
            if item_type == "epic":
                parent_of[item.item_key] = None
            else:
                parent = kept.get(item.parent_key or "")
                if parent is None or parent.item_type != PARENT_TYPE[item_type]:
                    if item_type != "story":
                        logger.warning("tasks.extract.dropped_orphan", item_key=item.item_key)
                        dropped.append(item.item_key)
                        continue
                    if UNASSIGNED_EPIC_KEY not in kept:
                        kept[UNASSIGNED_EPIC_KEY] = ExtractedItem(
                            item_key=UNASSIGNED_EPIC_KEY, item_type="epic", parent_key=None, title="Unassigned",
                        )
                        parent_of[UNASSIGNED_EPIC_KEY] = None
                    parent = kept[UNASSIGNED_EPIC_KEY]
                parent_of[item.item_key] = parent.item_key
            kept[item.item_key] = item

    depends = {key: _valid_dependencies(item, kept) for key, item in kept.items()}
    _break_cycles(depends)

    ids = {key: str(uuid.uuid4()) for key in kept}
    appearance = {key: n for n, key in enumerate(unique)}  # the Unassigned epic goes last
    children: dict[str | None, list[str]] = {}
    for key in sorted(kept, key=lambda k: appearance.get(k, len(appearance))):
        children.setdefault(parent_of[key], []).append(key)

    cards: list[Task] = []

    def add(key: str, position: int) -> None:
        item = kept[key]
        unknown = [r for r in item.spec_refs if r not in section_ids]
        if unknown:
            logger.warning("tasks.extract.unknown_spec_refs", item_key=key, spec_refs=unknown)
        cards.append(_card(item, run_id, list_no, ids, parent_of[key], position, depends[key], section_ids))
        for n, child in enumerate(children.get(key, [])):
            add(child, n)

    for n, epic in enumerate(children.get(None, [])):
        add(epic, n)
    _set_estimates(cards)
    _copy_priorities(cards)

    defined = [m.group(2) for m in _DEFINED_ID.finditer(pm_markdown)]
    missing = list(dict.fromkeys([k for k in defined if k not in kept] + dropped))
    return cards, missing


def _valid_dependencies(item: ExtractedItem, kept: dict[str, ExtractedItem]) -> list[str]:
    """depends_on_keys that exist, are of the same type and aren't the item itself."""
    return list(dict.fromkeys(
        k for k in item.depends_on_keys
        if k in kept and k != item.item_key and kept[k].item_type == item.item_type
    ))


def _break_cycles(depends: dict[str, list[str]]) -> None:
    """Remove each edge that closes a cycle, found by DFS in item_key order."""
    state: dict[str, int] = {}  # 1 = on the DFS stack, 2 = done

    def visit(key: str) -> None:
        state[key] = 1
        for dep in sorted(depends[key]):
            if state.get(dep) == 1:
                logger.warning("tasks.extract.dependency_cycle_removed", item_key=key, depends_on=dep)
                depends[key].remove(dep)
            elif dep not in state:
                visit(dep)
        state[key] = 2

    for key in sorted(depends):
        if key not in state:
            visit(key)


def _set_estimates(cards: list[Task]) -> None:
    """Story points on leaves only: rounded to 1 decimal place and capped; missing or negative → 1."""
    children = children_by_parent(cards)
    for card in cards:
        if not is_leaf(card, children):
            if card.estimate is not None and card.item_type != "epic":
                logger.warning("tasks.parent_estimate_dropped", item_key=card.item_key, estimate=card.estimate)
            card.estimate = card.estimate_unit = None
            continue
        if card.estimate is None or card.estimate < 0:
            card.estimate = 1
        card.estimate = min(round_points(card.estimate), MAX_ESTIMATE_POINTS)
        card.estimate_unit = "points"


def _normalise_priority(item: ExtractedItem) -> str | None:
    """One of PRIORITIES (critical → highest), else None; an unknown value is logged."""
    value = (item.priority or "").strip().lower()
    if value == "critical":
        return "highest"
    if value and value not in PRIORITIES:
        logger.warning("tasks.unknown_priority", item_key=item.item_key, priority=item.priority)
        return None
    return value or None


def _copy_priorities(cards: list[Task]) -> None:
    """Tasks and sub-tasks without a priority take their parent's (cards are parents first)."""
    by_id = {card.id: card for card in cards}
    for card in cards:
        if card.item_type in ("task", "subtask") and card.priority is None:
            card.priority = by_id[card.parent_id].priority


def _card(
    item: ExtractedItem, run_id: str, list_no: int, ids: dict[str, str], parent_key: str | None,
    position: int, depends_keys: list[str], section_ids: set[str],
) -> Task:
    """The Task row of one validated item; estimates are set by _set_estimates."""
    t = item.item_type
    task_type = (item.type or "").strip().lower()
    return Task(
        id=ids[item.item_key],
        run_id=run_id,
        list_no=list_no,
        parent_id=ids[parent_key] if parent_key else None,
        item_type=t,
        item_key=item.item_key[:16],
        title=item.title[:300],
        description=item.description or None,
        type=task_type if t in ("task", "subtask") and task_type in TASK_TYPES else None,
        persona=item.persona[:200] if t == "story" and item.persona else None,
        narrative=item.narrative if t == "story" else None,
        linked_br=item.linked_br[:32] if t == "story" and item.linked_br else None,
        acceptance_criteria=[c for c in item.acceptance_criteria if c.strip()],
        spec_refs=list(dict.fromkeys(r for r in item.spec_refs if r in section_ids)),
        depends_on=[ids[k] for k in depends_keys],
        estimate=item.estimate,
        priority=_normalise_priority(item),
        status=None if t == "epic" else "backlog",
        position=position,
        is_edited=False,
    )
