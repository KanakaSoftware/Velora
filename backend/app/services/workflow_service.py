"""Run workflow plumbing: uploads, repo reading, runner turns, background agents and per-run locks."""

import asyncio
import inspect
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Any, Callable

from fastapi import HTTPException, UploadFile, status
from google.adk.workflow.utils._workflow_hitl_utils import create_request_input_response
from google.genai import types as genai_types
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.runner import build_runner
from app.core.constants import (
    APP_NAME,
    AGENTS_STARTING_SENTINEL,
    REQUEST_INPUT_FUNCTION_CALL_NAME,
)
from app.core.llm import ModelNotConfigured, ModelSettingsUnreadable, is_model_error, model_scope
from app.core.logging_config import get_logger
from app.core.parsing import is_invalid_output
from app.core.user_errors import find_error, step_error_message
from app.db.models import FailedStep, Run, RunStatus
from app.db.session import pinned_database, session_scope, use_database
from app.orchestrator.orchestrator import root_agent
from app.orchestrator.planner import AGENT_OUTPUT_MAP
from app.repositories import runs
from app.schemas.messages import FILES_UNREADABLE, make_error_entry, make_feedback_entry, make_request_entry
from app.services.git_reader import GitReadError, RepoContent, fetch_repo_content
from app.services.task_generation import generate_tasks_job
from app.services.uploads import UPLOADS_FOLDER, ChangeFilesUnread, UploadsUnreadable, read_uploads, store_uploads

logger = get_logger(__name__)


# ── Constants ─────────────────────────────────────────────────────────────────

# runs.error of a run whose background task was cancelled.
CANCELLED_ERROR = "Cancelled"

# 409 detail when a second request arrives while one is working on the run.
RUN_BUSY_DETAIL = "Another action on this run is in progress."

# The feedback when the user sends only files: the feedback check reads this text, not the files.
FILES_ONLY_FEEDBACK = "Update the documents based on the attached files."


# ── HITL helpers ──────────────────────────────────────────────────────────────

def extract_hitl_question(event) -> str | None:
    """Return the HITL question string if the event is a RequestInput pause, else None."""
    if not (event.content and event.content.parts):
        return None
    for part in event.content.parts:
        if (
            part.function_call
            and part.function_call.name == REQUEST_INPUT_FUNCTION_CALL_NAME
        ):
            return (part.function_call.args or {}).get("message") or ""
    return None


def _extract_hitl_interrupt_id(event) -> str | None:
    """Return the HITL interrupt ID from a live RequestInput event, else None."""
    if not (event.content and event.content.parts):
        return None
    for part in event.content.parts:
        if (
            part.function_call
            and part.function_call.name == REQUEST_INPUT_FUNCTION_CALL_NAME
            and part.function_call.id
        ):
            return part.function_call.id
    return None


def find_active_interrupt_id(session) -> str | None:
    """Scan session events to find the last active RequestInput interrupt that has not been answered."""
    if not session or not session.events:
        return None
    resolved = set()
    for event in session.events:
        if event.author == "user" and event.content and event.content.parts:
            for part in event.content.parts:
                fr = part.function_response
                if fr and fr.name == REQUEST_INPUT_FUNCTION_CALL_NAME and fr.id:
                    resolved.add(fr.id)
    for event in reversed(session.events):
        if event.author != "user" and event.content and event.content.parts:
            for part in event.content.parts:
                fc = part.function_call
                if fc and fc.name == REQUEST_INPUT_FUNCTION_CALL_NAME and fc.id:
                    if fc.id not in resolved:
                        return fc.id
    return None


def get_active_interrupt_info(session) -> dict | None:
    """Return {"interrupt_id", "question", "is_sentinel"} for the active HITL interrupt, or None."""
    if not session or not session.events:
        return None
    resolved = set()
    for event in session.events:
        if event.author == "user" and event.content and event.content.parts:
            for part in event.content.parts:
                fr = part.function_response
                if fr and fr.name == REQUEST_INPUT_FUNCTION_CALL_NAME and fr.id:
                    resolved.add(fr.id)
    for event in reversed(session.events):
        if event.author != "user" and event.content and event.content.parts:
            for part in event.content.parts:
                fc = part.function_call
                if fc and fc.name == REQUEST_INPUT_FUNCTION_CALL_NAME and fc.id:
                    if fc.id not in resolved:
                        question = (fc.args or {}).get("message") or ""
                        return {
                            "interrupt_id": fc.id,
                            "question": question,
                            "is_sentinel": AGENTS_STARTING_SENTINEL in question,
                        }
    return None

async def read_repo_or_422(
    repo_url: str,
    branch: str | None,
    token: str | None,
    session_id: str | None,
) -> RepoContent:
    """Fetch and bundle an existing codebase from a git repo, or raise a 422
    with a user-safe message."""
    logger.info(
        "workflow.run.repo_read.start",
        session_id=session_id,
        branch=branch,
        has_token=bool(token),
    )
    try:
        result = await fetch_repo_content(repo_url, branch=branch, token=token)
    except GitReadError as exc:
        logger.warning(
            "workflow.run.repo_read.failed",
            session_id=session_id,
            error=str(exc),
        )
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    logger.info(
        "workflow.run.repo_read.done",
        session_id=session_id,
        repo_url=result.source_url,
        branch=result.branch,
        files=result.file_count,
        chars=len(result.content),
        truncated=result.truncated,
    )
    return result


def repo_section(repo: RepoContent | None) -> str:
    """Render a RepoContent bundle as a labeled block for the input pipeline,
    the same role StoredUploads.text plays for uploaded documents."""
    if repo is None:
        return ""
    header = f"[Source: {repo.source_url} — branch: {repo.branch} — {repo.file_count} files read"
    header += ", content truncated to fit the input budget]" if repo.truncated else "]"
    return f"{header}\n\nFile tree:\n{repo.tree}\n\nFile contents:\n{repo.content}"


def compose_effective_message(message: str, doc_text: str, repo_text: str) -> str:
    """Combine the user's message with extracted document text and/or an
    existing codebase into one labeled payload for the orchestrator. Order is
    codebase (broadest, most foundational context) -> uploaded docs -> the
    user's own instructions, so the instructions read last and carry the most
    weight if anything conflicts."""
    parts = []
    if repo_text:
        parts.append(f"EXISTING CODEBASE CONTENT:\n{repo_text}")
    if doc_text:
        parts.append(f"UPLOADED DOCUMENT CONTENT:\n{doc_text}")
    if message:
        parts.append(f"USER MESSAGE: {message}")
    return "\n\n".join(parts)


# ── Runner, background tasks and per-run locks ────────────────────────────────

# One shared runner for the full orchestrator workflow, built on first use (needs the database).
_runner = None

# Background agent-run tasks keyed by run ID. Only used to avoid starting a
# second task for the same run; the run's status lives in runs.status.
_agent_tasks: dict[str, asyncio.Task] = {}
# Separate from _agent_tasks: a turn starts the agents while its own task is still running.
_turn_tasks: dict[str, asyncio.Task] = {}

# One request at a time per run. In-process locks suffice: the backend is a single process.
_run_locks: dict[str, asyncio.Lock] = {}


@asynccontextmanager
async def run_lock(run_id: str) -> AsyncIterator[None]:
    """Hold the run's lock for the whole request; 409 if another request holds it.
    The entry is removed afterwards so the dict doesn't grow."""
    lock = _run_locks.setdefault(run_id, asyncio.Lock())
    if lock.locked():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=RUN_BUSY_DETAIL)
    try:
        async with lock:
            yield
    finally:
        if not lock.locked() and _run_locks.get(run_id) is lock:
            del _run_locks[run_id]


def get_runner():
    """The shared runner for the full orchestrator workflow."""
    global _runner
    if _runner is None:
        _runner = build_runner(root_agent)
    return _runner


def _failure(exc: BaseException, session_id: str, step: FailedStep) -> tuple[str, str | None]:
    """runs.error (a user message; the raw error is logged) and error_code for a failed step."""
    message = step_error_message(exc, session_id, step)
    if find_error(exc, UploadsUnreadable):
        return message, FILES_UNREADABLE
    if is_model_error(exc):
        return message, "model_error"
    return message, "model_output_error" if is_invalid_output(exc) else None


async def _set_run_status(session_id: str, run_status: RunStatus) -> None:
    """Update runs.status outside a request's DB session (runner turns, background tasks)."""
    async with session_scope() as db:
        await runs.set_status(db, session_id, run_status)


def status_after_spec_round(run: Run) -> str:
    """Where a finished spec round leaves the run: back to its saved task list, if any."""
    return RunStatus.TASKS_FINALIZED if run.final_list_no else RunStatus.SPEC_READY


async def get_session_or_404(session_id: str, user_id: str):
    """Return the run's ADK session or raise 404. Never creates one."""
    session = await get_runner().session_service.get_session(
        app_name=APP_NAME, user_id=user_id, session_id=session_id
    )
    if session is None:
        logger.warning("workflow.session_not_found", session_id=session_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    return session


async def run_until_pause_or_done(
    session_id: str,
    user_email: str,
    message: str | genai_types.Content,
    step: FailedStep,
    state_delta: dict | None = None,
    event_callback: Callable[[dict], Any] | None = None,
) -> None:
    """
    Run one workflow turn and record its outcome in runs.status: a question →
    qna_waiting, the sentinel → generating_spec (agents start in the background),
    the end of the workflow → status_after_spec_round. Any exception fails the run
    at `step` before re-raising, except a change whose files couldn't be read.
    """
    try:
        await _run_turn(session_id, user_email, message, state_delta, event_callback)
    except Exception as exc:
        message, error_code = _failure(exc, session_id, step)
        if find_error(exc, ChangeFilesUnread):
            unreadable = find_error(exc, UploadsUnreadable)
            await _reject_change(session_id, unreadable.change_message if unreadable else message)
            return
        await runs.set_failed(session_id, step, message, error_code=error_code)
        raise


async def _reject_change(session_id: str, message: str) -> None:
    """Drop a change whose files couldn't be read: `message` goes to the chat and the run returns to
    its earlier status, as no document was touched yet."""
    async with session_scope() as db:
        run = await runs.get(db, session_id)
    await runs.append_message(session_id, make_error_entry(run.current_stage_no, FILES_UNREADABLE, message))
    await _set_run_status(session_id, status_after_spec_round(run))


async def _run_turn(
    session_id: str,
    user_email: str,
    message: str | genai_types.Content,
    state_delta: dict | None,
    event_callback: Callable[[dict], Any] | None,
) -> None:
    """Call runner.run_async with the message and read its whole event stream,
    noting the first HITL pause (a question or the agents sentinel)."""
    logger.debug(
        "workflow.runner.enter",
        session_id=session_id,
        message_type=type(message).__name__,
    )

    content = message
    if isinstance(message, str):
        content = genai_types.Content(role="user", parts=[genai_types.Part(text=message)])

    pending_question: str | None = None
    pending_interrupt_id: str | None = None
    event_count = 0
    t0 = time.perf_counter()

    # Read to the end, never break: ADK saves only the events it yields, and the
    # event carrying the orchestrator's state changes comes after the pause event.
    try:
        async for event in get_runner().run_async(
            user_id=user_email, session_id=session_id, new_message=content, state_delta=state_delta
        ):
            event_count += 1

            if event_callback and event.node_name:
                try:
                    if inspect.iscoroutinefunction(event_callback):
                        await event_callback({"event": "progress", "node_name": event.node_name})
                    else:
                        event_callback({"event": "progress", "node_name": event.node_name})
                except Exception as cb_exc:
                    logger.warning(
                        "workflow.runner.event_callback_error",
                        session_id=session_id,
                        node_name=event.node_name,
                        error=str(cb_exc),
                        exc_info=True,
                    )

            if pending_question is None:
                hitl_question = extract_hitl_question(event)
                if hitl_question is not None:
                    pending_question = hitl_question
                    pending_interrupt_id = _extract_hitl_interrupt_id(event)
                    logger.debug(
                        "workflow.runner.hitl_event_detected",
                        session_id=session_id,
                        events_seen=event_count,
                        question_preview=hitl_question[:100],
                    )
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.error(
            "workflow.runner.unexpected_error",
            session_id=session_id,
            elapsed_ms=elapsed_ms,
            events_seen=event_count,
            error=str(exc),
            exc_info=True,
        )
        raise

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    logger.debug(
        "workflow.runner.exit",
        session_id=session_id,
        elapsed_ms=elapsed_ms,
        events_seen=event_count,
        hitl_found=pending_question is not None,
    )

    # ── Sentinel: Q&A done, agents about to run ───────────────────────────────
    if pending_question is not None and AGENTS_STARTING_SENTINEL in pending_question:
        logger.info(
            "workflow.agents_starting",
            session_id=session_id,
            elapsed_ms=elapsed_ms,
            interrupt_id=pending_interrupt_id,
        )
        if not pending_interrupt_id:
            raise RuntimeError("Agents sentinel reached without an interrupt ID; cannot start the agents.")
        await _set_run_status(session_id, RunStatus.GENERATING_SPEC)
        ensure_agents_background(session_id, user_email, pending_interrupt_id)
        return

    # ── Normal question pause ─────────────────────────────────────────────────
    if pending_question is not None:
        logger.info(
            "workflow.awaiting_input",
            session_id=session_id,
            question_preview=pending_question[:120],
            elapsed_ms=elapsed_ms,
        )
        await _set_run_status(session_id, RunStatus.QNA_WAITING)
        return

    # ── Workflow completed: check it produced outputs ─────────────────────────
    session = await get_runner().session_service.get_session(
        app_name=APP_NAME, user_id=user_email, session_id=session_id
    )
    if session is None:
        logger.error(
            "workflow.session_missing_after_completion",
            session_id=session_id,
            elapsed_ms=elapsed_ms,
        )
        raise RuntimeError("Session disappeared after workflow completed.")

    output_agents = [
        display_name
        for display_name, session_key in AGENT_OUTPUT_MAP.values()
        if session.state.get(session_key)
    ]
    if not output_agents:
        logger.error(
            "workflow.no_outputs",
            session_id=session_id,
            elapsed_ms=elapsed_ms,
            state_keys=list(session.state.keys()),
        )
        raise RuntimeError("Workflow completed but no agent outputs found in session state.")

    logger.info(
        "workflow.completed",
        session_id=session_id,
        elapsed_ms=elapsed_ms,
        output_agents=output_agents,
    )
    async with session_scope() as db:
        run = await runs.get(db, session_id)
        await runs.set_status(db, session_id, status_after_spec_round(run))


async def _run_agents_background(
    session_id: str, user_email: str, sentinel_id: str, url: str | None = None, kind: str | None = None
) -> None:
    """Resume the workflow past the __AGENTS_STARTING__ sentinel and run all agents, on the database
    pinned when the job was started (`url`)."""
    part = create_request_input_response(
        interrupt_id=sentinel_id,
        response={"result": "start"},
    )
    content = genai_types.Content(role="user", parts=[part])
    with use_database(user_email, url, kind):
        await _run_background_turn(session_id, user_email, content, FailedStep.SPEC)


async def _run_background_turn(
    session_id: str,
    user_email: str,
    message: str | genai_types.Content,
    step: FailedStep,
    state_delta: dict | None = None,
) -> None:
    """run_until_pause_or_done outside a request: a failure is recorded on the run, not raised
    (error "Cancelled" if cancelled)."""
    logger.info("background_task.started", session_id=session_id, step=step)
    t0 = time.perf_counter()
    try:
        async with model_scope():
            await run_until_pause_or_done(session_id, user_email, message, step, state_delta)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.info("background_task.completed", session_id=session_id, elapsed_ms=elapsed_ms)
    except asyncio.CancelledError:
        # Not a subclass of Exception — record it, then let the cancellation complete.
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.warning(
            "background_task.cancelled",
            session_id=session_id,
            elapsed_ms=elapsed_ms,
        )
        await runs.set_failed(session_id, step, CANCELLED_ERROR, error_code="interrupted")
        raise
    except (ModelNotConfigured, ModelSettingsUnreadable) as exc:
        # model_scope couldn't load the model, so run_until_pause_or_done never ran.
        logger.error("background_task.model_unavailable", session_id=session_id, error=str(exc))
        await runs.set_failed(session_id, step, str(exc), error_code="model_error")
    except Exception as exc:
        # Already recorded by run_until_pause_or_done; the status endpoint reports it.
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.error(
            "background_task.failed",
            session_id=session_id,
            elapsed_ms=elapsed_ms,
            error=str(exc),
            exc_info=True,
        )


def ensure_agents_background(session_id: str, user_email: str, sentinel_id: str) -> None:
    """Start background agent task for session if not already running, on the request's pinned database."""
    if agents_task_running(session_id):
        logger.debug("background_task.already_running", session_id=session_id)
        return
    logger.info("background_task.scheduling", session_id=session_id, sentinel_id=sentinel_id)
    url, kind = pinned_database()
    _agent_tasks[session_id] = asyncio.create_task(
        _run_agents_background(session_id, user_email, sentinel_id, url, kind)
    )


async def _run_turn_background(
    session_id: str,
    user_email: str,
    message: str | genai_types.Content,
    state_delta: dict | None,
    url: str | None,
    kind: str | None,
) -> None:
    """Run one Pick my Brain turn on the database pinned when it was started (`url`)."""
    with use_database(user_email, url, kind):
        await _run_background_turn(session_id, user_email, message, FailedStep.QNA, state_delta)


def start_turn_background(
    session_id: str,
    user_email: str,
    message: str | genai_types.Content,
    state_delta: dict | None = None,
) -> None:
    """Start a Pick my Brain turn on the request's pinned database. The run must already be qna_running,
    which is what rejects another message meanwhile."""
    logger.info("workflow.turn.scheduling", session_id=session_id)
    url, kind = pinned_database()
    _turn_tasks[session_id] = asyncio.create_task(
        _run_turn_background(session_id, user_email, message, state_delta, url, kind)
    )


def start_tasks_job(run_id: str, list_no: int, user_email: str) -> None:
    """Start task card generation in the background on the request's pinned database, tracked like the agent tasks."""
    logger.info("tasks.generate.scheduling", run_id=run_id, list_no=list_no)
    url, kind = pinned_database()
    _agent_tasks[run_id] = asyncio.create_task(generate_tasks_job(run_id, list_no, user_email, url, kind))


def agents_task_running(session_id: str) -> bool:
    task = _agent_tasks.get(session_id)
    return task is not None and not task.done()


# ── Message flows (POST /runs/{run_id}/messages) ──────────────────────────────

async def start_first_request(
    db: AsyncSession,
    run: Run,
    setup: tuple[date, date, str | None, float | None],
    message: str | None,
    files: list[UploadFile],
    repo_url: str | None,
    repo_branch: str | None,
    repo_token: str | None,
) -> None:
    """First message of a `created` run: setup (start_date, target_end_date, note, hours_per_point), sources,
    the request entry, then Pick my Brain's first turn in the background."""
    sid, user_email = run.session_id, run.user_email
    logger.info(
        "workflow.run.first_request",
        session_id=sid,
        file_count=len(files),
        has_repo=bool(repo_url),
        message_length=len(message) if message else 0,
        message_preview=(message or "")[:120],
    )
    read_files = await read_uploads(files)
    await runs.set_status(db, sid, RunStatus.QNA_RUNNING)

    # Read the existing codebase first: a bad repo_url fails the request outright
    # rather than silently falling back to a message-only run.
    repo_result: RepoContent | None = None
    if repo_url:
        try:
            repo_result = await read_repo_or_422(repo_url, repo_branch, repo_token, sid)
        except BaseException:
            try:
                async with session_scope() as reset_db:
                    await runs.set_status(reset_db, sid, RunStatus.CREATED)
            except Exception:
                logger.exception("workflow.run.reset_status_failed", session_id=sid)
            raise

    try:
        uploads = await store_uploads(read_files, user_email, run.project_id, sid)
        effective_message = compose_effective_message(
            message or "", uploads.text, repo_section(repo_result)
        )
        logger.info(
            "workflow.run.effective_message_built",
            session_id=sid,
            original_len=len(message) if message else 0,
            effective_len=len(effective_message),
            has_repo=repo_result is not None,
            has_doc=bool(uploads.text),
        )
        await runs.set_setup(db, sid, *setup)
        await runs.set_requirements(db, sid, effective_message)
        stage_no = await runs.next_stage(db, sid)
        await runs.append_message(sid, make_request_entry(
            stage_no,
            message or "",
            uploads.attachments,
            unread_images=uploads.unread_images,
            repo_url=repo_result.source_url if repo_result else None,
            repo_branch=repo_result.branch if repo_result else None,
        ))
    except Exception as exc:
        await runs.set_failed(sid, FailedStep.QNA, step_error_message(exc, sid, FailedStep.QNA))
        raise

    # The ADK session already exists (empty, from run creation); state_delta is
    # applied before the orchestrator runs, so doc_reader finds the files.
    start_turn_background(
        sid,
        user_email,
        effective_message,
        state_delta={
            "_uploaded_file_keys": uploads.file_keys,
            "codebase_content": repo_section(repo_result),  # "" when no repository
        },
    )


async def send_answer(db: AsyncSession, run: Run, answer: str) -> None:
    """Resume the pending question with the user's answer, in the background."""
    sid = run.session_id
    logger.info(
        "workflow.run.hitl_resume",
        session_id=sid,
        answer_length=len(answer),
        answer_preview=answer[:80],
    )
    session = await get_session_or_404(sid, run.user_email)
    interrupt_id = find_active_interrupt_id(session)
    if interrupt_id:
        logger.debug("workflow.run.hitl_resume.interrupt_found", session_id=sid, interrupt_id=interrupt_id)
        part = create_request_input_response(interrupt_id=interrupt_id, response={"result": answer})
        content: str | genai_types.Content = genai_types.Content(role="user", parts=[part])
    else:
        logger.warning(
            "workflow.run.hitl_resume.no_active_interrupt",
            session_id=sid,
            total_events=len(session.events) if session.events else 0,
        )
        content = answer
    await runs.set_status(db, sid, RunStatus.QNA_RUNNING)
    start_turn_background(sid, run.user_email, content)


async def send_feedback(db: AsyncSession, run: Run, feedback: str, files: list[UploadFile]) -> None:
    """Start the next stage: the feedback entry, then a feedback round of the workflow.
    Without `feedback` the model gets FILES_ONLY_FEEDBACK; the entry stays empty."""
    sid, user_email = run.session_id, run.user_email
    logger.info(
        "workflow.run.feedback",
        session_id=sid,
        feedback_length=len(feedback),
        feedback_preview=feedback[:120],
        file_count=len(files),
    )
    session = await get_session_or_404(sid, user_email)
    already_done = [name for name, (_, key) in AGENT_OUTPUT_MAP.items() if session.state.get(key)]
    logger.debug("workflow.run.feedback.already_done", session_id=sid, already_done=already_done)
    # Change N is stage N + 1. Its own folder keeps a repeated file name from replacing an earlier file.
    folder = f"{UPLOADS_FOLDER}/change-{run.current_stage_no}"
    # Stored before the run is touched, so a storage error leaves it as it was.
    uploads = await store_uploads(await read_uploads(files), user_email, run.project_id, sid, folder)
    await runs.set_status(db, sid, RunStatus.QNA_RUNNING)

    try:
        stage_no = await runs.next_stage(db, sid)
        await runs.append_message(
            sid, make_feedback_entry(stage_no, feedback, uploads.attachments, uploads.unread_images)
        )
    except Exception as exc:
        await runs.set_failed(sid, FailedStep.QNA, step_error_message(exc, sid, FailedStep.QNA))
        raise

    instruction = feedback or FILES_ONLY_FEEDBACK
    node_input = "\n\n".join(filter(None, [
        "FEEDBACK — revise or extend the previously generated outputs.",
        f"Original Message:\n{run.requirements}" if run.requirements else "",
        f"Already generated: {', '.join(already_done)}" if already_done else "",
        f"User Feedback:\n{instruction}",
        f"UPLOADED DOCUMENT CONTENT:\n{uploads.text}" if uploads.text else "",
    ]))
    start_turn_background(
        sid, user_email, node_input,
        state_delta={
            "_feedback_raw": instruction,
            "_feedback_has_files": bool(files),
            "_feedback_file_keys": uploads.file_keys,
        },
    )
