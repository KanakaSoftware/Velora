"""Run endpoints: details, messages (first request, answers, feedback), status, chat and documents."""

import json
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import DbDep, OwnedRunDep, RunSettingsDep, not_found
from app.core.constants import MAX_HOURS_PER_POINT
from app.core.llm import model_scope
from app.core.logging_config import bind_request_context, get_logger
from app.db.models import Run, RunStatus
from app.orchestrator.planner import AGENT_FILENAMES, AGENT_OUTPUT_MAP
from app.repositories import run_documents, runs, tasks
from app.repositories.tasks import TaskCounts
from app.schemas.runs import (
    NOTE_MAX_LENGTH,
    DocumentOut,
    DocumentsOut,
    DocumentVersionOut,
    MessagesOut,
    RunMessageResponse,
    RunOut,
    RunStatusResponse,
    RunUpdate,
    StageDocument,
)
from app.services import run_summary, workflow_service
from app.services.sections import doc_versions, specs_changed
from app.services.storage import get_storage

logger = get_logger(__name__)

router = APIRouter()

# Registry name (doc) by session_key.
_DOC_BY_SESSION_KEY = {session_key: doc for doc, (_, session_key) in AGENT_OUTPUT_MAP.items()}

# 409 details for a message the run's status doesn't accept.
_BUSY_DETAILS = {
    RunStatus.QNA_RUNNING: "Pick my Brain is still working. Try again in a moment.",
    RunStatus.GENERATING_SPEC: "Documents are being generated. Try again when they are ready.",
    RunStatus.GENERATING_TASKS: "Task cards are being created. Try again when they are ready.",
    RunStatus.TASKS_DRAFT: "Save the task list before sending feedback.",
    RunStatus.FAILED: "This run failed. Start a new run.",
}
# 409 details for PATCH /runs/{id} where they differ from _BUSY_DETAILS.
_SETUP_LOCKED_DETAILS = {
    RunStatus.CREATED: "The setup of a new run is sent with its first message.",
    RunStatus.QNA_WAITING: "Run is waiting for an answer.",
    RunStatus.TASKS_DRAFT: "Save or discard the task list before changing the run's setup.",
}
_SETUP_EDITABLE = (RunStatus.SPEC_READY, RunStatus.TASKS_FINALIZED, RunStatus.FAILED)


def build_run_out(
    run: Run,
    max_doc_version: int | None,
    today: date,
    counts: TaskCounts | None = None,
    latest_versions: dict[str, int] | None = None,
) -> RunOut:
    """latest_versions: {session_key: version} of the run's documents, for specs_changed_since_tasks."""
    source = run.task_source_versions if run.draft_list_no else run.final_source_versions
    return RunOut(
        run_id=run.session_id,
        project_id=run.project_id,
        run_number=run.run_number,
        note=run.note,
        start_date=run.start_date,
        target_end_date=run.target_end_date,
        hours_per_point=run.hours_per_point,
        status=run.status,
        current_stage_no=run.current_stage_no,
        failed_step=run.failed_step,
        error=run.error,
        steps=run_summary.compute_steps(run, max_doc_version, today, counts),
        task_source_versions=run.task_source_versions,
        final_source_versions=run.final_source_versions,
        draft_list_no=run.draft_list_no,
        final_list_no=run.final_list_no,
        schedule_overflow=run.schedule_overflow,
        overflow_working_days=run.overflow_working_days,
        tasks_finalized_at=run.tasks_finalized_at,
        specs_changed_since_tasks=specs_changed(source, doc_versions(latest_versions or {})),
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


async def build_run_outs(db: AsyncSession, run_list: list[Run]) -> list[RunOut]:
    """RunOut for each run, loading document versions and task counts in a fixed number of queries."""
    run_ids = [r.session_id for r in run_list]
    max_versions = await run_documents.max_version_by_run(db, run_ids)
    latest = await run_documents.latest_versions_by_run(db, run_ids)
    counts = await tasks.counts(db, run_list)
    today = run_summary.today_utc()
    return [
        build_run_out(r, max_versions.get(r.session_id), today, counts.get(r.session_id), latest.get(r.session_id))
        for r in run_list
    ]


def _end_before_start_error(target_end_date: date) -> dict:
    """The 422 error for a target_end_date before start_date."""
    return {
        "type": "value_error",
        "loc": ("body", "target_end_date"),
        "msg": "Value error, target_end_date must be on or after start_date",
        "input": target_end_date.isoformat(),
    }


def _setup_fields(
    start_date: date | None, target_end_date: date | None, note: str | None, hours_per_point: float | None
) -> tuple[date, date, str | None, float | None]:
    """The first request's start_date (default today, UTC), target_end_date, trimmed note and
    hours_per_point (None keeps the default); 422 if invalid."""
    start_date = start_date or run_summary.today_utc()
    note = (note or "").strip() or None
    errors = []
    if target_end_date is None:
        errors.append({"type": "missing", "loc": ("body", "target_end_date"), "msg": "Field required", "input": None})
    elif target_end_date < start_date:
        errors.append(_end_before_start_error(target_end_date))
    if hours_per_point is not None and not 0 < hours_per_point <= MAX_HOURS_PER_POINT:
        errors.append({
            "type": "value_error",
            "loc": ("body", "hours_per_point"),
            "msg": f"Value error, hours_per_point must be greater than 0 and at most {MAX_HOURS_PER_POINT}",
            "input": hours_per_point,
        })
    if note and len(note) > NOTE_MAX_LENGTH:
        errors.append({
            "type": "string_too_long",
            "loc": ("body", "note"),
            "msg": f"String should have at most {NOTE_MAX_LENGTH} characters",
            "input": note,
        })
    if errors:
        raise RequestValidationError(errors)
    return start_date, target_end_date, note, hours_per_point


def _pending_question(run: Run) -> dict | None:
    """The latest question entry while the run waits for an answer."""
    if run.status != RunStatus.QNA_WAITING:
        return None
    return next((m for m in reversed(run.messages) if m["kind"] == "question"), None)


@router.get("/{run_id}", response_model=RunOut)
async def get_run(run: OwnedRunDep, db: DbDep):
    return (await build_run_outs(db, [run]))[0]


@router.patch("/{run_id}", response_model=RunOut)
async def update_run(body: RunUpdate, run: OwnedRunDep, db: DbDep):
    """Change a started run's note, dates or point value. No task list is rescheduled."""
    run_id = run.session_id
    bind_request_context(session_id=run_id)
    async with workflow_service.run_lock(run_id):
        await db.refresh(run)  # another request may have changed it before we got the lock
        if run.status not in _SETUP_EDITABLE:
            detail = _SETUP_LOCKED_DETAILS.get(run.status) or _BUSY_DETAILS[run.status]
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)

        fields = body.model_dump(include=body.model_fields_set)
        target_end_date = fields.get("target_end_date", run.target_end_date)
        if target_end_date < fields.get("start_date", run.start_date):
            raise RequestValidationError([_end_before_start_error(target_end_date)])
        if "note" in fields:
            fields["note"] = fields["note"] or None
        await runs.update_setup(db, run, fields)
        logger.info("runs.updated", run_id=run_id, fields=sorted(fields))
        return (await build_run_outs(db, [run]))[0]


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(run: OwnedRunDep, db: DbDep):
    """Soft delete; messages, documents and files are kept and a running task finishes."""
    await runs.soft_delete(db, run)
    logger.info("runs.deleted", run_id=run.session_id)


@router.post("/{run_id}/messages", response_model=RunMessageResponse, dependencies=[RunSettingsDep])
async def post_message(
    run: OwnedRunDep,
    db: DbDep,
    start_date: Annotated[date | None, Form(description="First request; defaults to today (UTC)")] = None,
    target_end_date: Annotated[date | None, Form(description="First request; required, on or after start_date")] = None,
    note: Annotated[str | None, Form(description=f"First request; optional, at most {NOTE_MAX_LENGTH} characters")] = None,
    hours_per_point: Annotated[float | None, Form(description=f"First request; optional, hours one story point means (default 8, greater than 0, at most {MAX_HOURS_PER_POINT})")] = None,
    message: Annotated[str | None, Form(description="First request")] = None,
    files: Annotated[list[UploadFile], File(description="Attachments for the first request or feedback")] = [],
    repo_url: Annotated[str | None, Form(description="Git repository (http/https) to read an existing codebase from")] = None,
    repo_branch: Annotated[str | None, Form(description="Branch of repo_url; defaults to the repository's default branch")] = None,
    repo_token: Annotated[str | None, Form(description="Token for a private repo_url (used once, never stored or logged)")] = None,
    answer: Annotated[str | None, Form(description="Answer to the pending question")] = None,
    feedback: Annotated[str | None, Form(description="Feedback on the generated documents; optional with files")] = None,
):
    """Send the first request, an answer or feedback. The run's status decides which is accepted.
    Pick my Brain works on it in the background (qna_running); poll /status for the question."""
    run_id = run.session_id
    bind_request_context(session_id=run_id)

    async with workflow_service.run_lock(run_id), model_scope():
        await db.refresh(run)  # another request may have changed it before we got the lock
        first_request = bool(message) or bool(files) or bool(repo_url)
        has_setup = any(field is not None for field in (start_date, target_end_date, note, hours_per_point))

        if run.status == RunStatus.CREATED:
            setup = _setup_fields(start_date, target_end_date, note, hours_per_point)
            if not first_request or answer is not None or feedback is not None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Provide `message`, upload files, or set `repo_url` for the first request.",
                )
            await workflow_service.start_first_request(
                db, run, setup, message, files, repo_url, repo_branch, repo_token
            )

        elif run.status == RunStatus.QNA_WAITING:
            if answer is None or first_request or has_setup or feedback is not None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Run is waiting for an answer.")
            await workflow_service.send_answer(db, run, answer)

        elif run.status in (RunStatus.SPEC_READY, RunStatus.TASKS_FINALIZED):
            feedback = (feedback or "").strip()
            if not (feedback or files) or message or repo_url or has_setup or answer is not None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Send feedback to change the documents.")
            await workflow_service.send_feedback(db, run, feedback, files)

        else:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_BUSY_DETAILS[run.status])

        await db.refresh(run)
        return RunMessageResponse(
            run_id=run_id,
            status=run.status,
            stage_no=run.current_stage_no,
            question=_pending_question(run),
        )


@router.get("/{run_id}/status", response_model=RunStatusResponse)
async def get_run_status(run: OwnedRunDep, db: DbDep):
    """Lightweight poll while the run is qna_running or generating_spec."""
    run_id = run.session_id
    bind_request_context(session_id=run_id)

    active_agent: str | None = None
    if run.status == RunStatus.GENERATING_SPEC:
        session = await workflow_service.get_session_or_404(run_id, run.user_email)
        try:
            active_agents: list[str] = json.loads(session.state.get("_active_agents", "[]"))
        except Exception as exc:
            logger.warning(
                "workflow.status.active_agents_parse_failed",
                session_id=run_id,
                raw=session.state.get("_active_agents"),
                error=str(exc),
            )
            active_agents = []
        active_agent = active_agents[0] if active_agents else None

        # Paused on the sentinel with no task running: start the agents.
        if not workflow_service.agents_task_running(run_id):
            interrupt = workflow_service.get_active_interrupt_info(session)
            if interrupt and interrupt["is_sentinel"]:
                workflow_service.ensure_agents_background(run_id, run.user_email, interrupt["interrupt_id"])

    stage_docs = await run_documents.latest_in_stage(db, run_id, run.current_stage_no)
    logger.debug("workflow.status.poll", session_id=run_id, run_status=run.status)
    return RunStatusResponse(
        run_id=run_id,
        status=run.status,
        stage_no=run.current_stage_no,
        active_agent=active_agent,
        question=_pending_question(run),
        documents=[
            StageDocument(doc=_DOC_BY_SESSION_KEY[d.session_key], version=d.version, stage_no=d.stage_no)
            for d in stage_docs if d.session_key in _DOC_BY_SESSION_KEY
        ],
        error=run.error if run.status == RunStatus.FAILED else None,
    )


@router.get("/{run_id}/messages", response_model=MessagesOut)
async def get_messages(run: OwnedRunDep):
    return MessagesOut(run_id=run.session_id, current_stage_no=run.current_stage_no, messages=run.messages)


@router.get("/{run_id}/documents", response_model=DocumentsOut)
async def list_documents(run: OwnedRunDep, db: DbDep):
    """Every document with its versions, in the order of their first version."""
    versions_by_key: dict[str, list] = {}
    for row in await run_documents.list_versions(db, run.session_id):
        if row.session_key in _DOC_BY_SESSION_KEY:
            versions_by_key.setdefault(row.session_key, []).append(row)

    documents = []
    for session_key, rows in versions_by_key.items():
        doc = _DOC_BY_SESSION_KEY[session_key]
        newest_first = sorted(rows, key=lambda r: r.version, reverse=True)
        documents.append(DocumentOut(
            doc=doc,
            display_name=AGENT_OUTPUT_MAP[doc][0],
            file_name=AGENT_FILENAMES[doc],
            latest_version=newest_first[0].version,
            versions=[
                DocumentVersionOut(version=r.version, stage_no=r.stage_no, created_at=r.created_at)
                for r in newest_first
            ],
        ))
    return DocumentsOut(documents=documents)


@router.get("/{run_id}/documents/{doc}")
async def get_document(
    doc: str,
    run: OwnedRunDep,
    db: DbDep,
    version: Annotated[int | None, Query(ge=1)] = None,
):
    """Stream one version of a document (default: latest). No header carries the storage key."""
    if doc not in AGENT_OUTPUT_MAP:
        raise not_found()
    row = await run_documents.get_version(db, run.session_id, AGENT_OUTPUT_MAP[doc][1], version)
    if row is None:
        raise not_found()
    storage = await get_storage(db)
    if storage is None:
        raise RuntimeError("Document storage is not configured.")
    content = await storage.read(row.storage_key)
    download_name = f"{Path(AGENT_FILENAMES[doc]).stem}-v{row.version}.md"
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'inline; filename="{download_name}"'},
    )
