"""Run workflow plumbing: uploads, repo reading, runner turns, background agents and per-run locks."""

import asyncio
import inspect
import io
import mimetypes
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any, Callable

import docx
from fastapi import HTTPException, UploadFile, status
from google.adk.workflow.utils._workflow_hitl_utils import create_request_input_response
from google.genai import types as genai_types
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.runner import build_runner
from app.core.constants import (
    APP_NAME,
    AGENTS_STARTING_SENTINEL,
    REQUEST_INPUT_FUNCTION_CALL_NAME,
    MAX_FILE_BYTES,
)
from app.core.llm import ModelNotConfigured, ModelSettingsUnreadable, is_model_error, model_scope
from app.core.logging_config import get_logger
from app.core.parsing import is_invalid_output
from app.core.user_errors import step_error_message
from app.db.models import FailedStep, Run, RunStatus
from app.db.session import pinned_database, session_scope, use_database
from app.orchestrator.orchestrator import root_agent
from app.orchestrator.planner import AGENT_OUTPUT_MAP
from app.repositories import runs
from app.schemas.messages import make_feedback_entry, make_request_entry
from app.services.git_reader import GitReadError, RepoContent, fetch_repo_content
from app.services.storage import build_storage_key, get_storage
from app.services.task_generation import generate_tasks_job
from app.services.xlsx_text import extract_xlsx_images, extract_xlsx_text

logger = get_logger(__name__)


# ── Constants ─────────────────────────────────────────────────────────────────

# File types: which uploads are decoded as text, and which Gemini reads natively.
_TEXT_MIME_PREFIXES = ("text/",)
_TEXT_MIME_EXACT = {
    "application/json", "application/javascript", "application/xml",
    "application/yaml", "application/x-yaml",
}
_TEXT_EXTENSIONS = {
    ".txt", ".md", ".yaml", ".yml", ".json", ".toml", ".py", ".ts", ".tsx",
    ".js", ".jsx", ".html", ".css", ".csv", ".sh", ".sql", ".xml", ".ini",
    ".env",
}
_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_GEMINI_NATIVE_BINARY = {
    "application/pdf", "image/png", "image/jpeg",
    "image/gif", "image/webp", "image/bmp",
}

# Images embedded in a .docx or .xlsx that are passed to the model (PDF isn't an image).
_MAX_EMBEDDED_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB per image
_EMBEDDED_IMAGE_MIMES = _GEMINI_NATIVE_BINARY - {"application/pdf"}

# runs.error of a run whose background task was cancelled.
CANCELLED_ERROR = "Cancelled"

# 409 detail when a second request arrives while one is working on the run.
RUN_BUSY_DETAIL = "Another action on this run is in progress."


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

# ── File-type helpers ─────────────────────────────────────────────────────────

def _is_text_file(filename: str, mime_type: str | None) -> bool:
    ext = Path(filename).suffix.lower()
    if ext in _TEXT_EXTENSIONS:
        return True
    if mime_type and (
        any(mime_type.startswith(p) for p in _TEXT_MIME_PREFIXES)
        or mime_type in _TEXT_MIME_EXACT
    ):
        return True
    return False


def _is_docx(filename: str, mime_type: str | None) -> bool:
    return Path(filename).suffix.lower() == ".docx" or mime_type == _DOCX_MIME


def _is_xlsx(filename: str, mime_type: str | None) -> bool:
    return Path(filename).suffix.lower() == ".xlsx" or mime_type == _XLSX_MIME


async def _xlsx_text_or_note(raw: bytes, filename: str) -> str:
    """The workbook's text, or a note for the model when it can't be read."""
    try:
        return await asyncio.to_thread(extract_xlsx_text, raw)
    except Exception as exc:
        logger.error("file.xlsx_extraction_failed", filename=filename, error=str(exc), exc_info=True)
        return f"[Could not extract text from '{filename}': {exc}]"


def _extract_docx_text(raw: bytes, filename: str) -> str:
    """Extract paragraphs and tables from a .docx in body reading order."""
    try: # python-docx

        _W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

        def _qn(tag: str) -> str:
            return f"{{{_W}}}{tag}"

        def _cell_text(tc_el) -> str:
            return "".join(t.text or "" for t in tc_el.iter(_qn("t"))).strip().replace("\n", " ")

        def _table_rows(tbl_el) -> list[str]:
            rows = []
            for tr_el in tbl_el:
                if tr_el.tag != _qn("tr"):
                    continue
                cells = [_cell_text(tc) for tc in tr_el if tc.tag == _qn("tc")]
                if cells:
                    rows.append(" | ".join(cells))
            return rows

        doc = docx.Document(io.BytesIO(raw))
        parts: list[str] = []

        for element in doc.element.body:
            tag = element.tag
            if tag == _qn("p"):
                text = "".join(t.text or "" for t in element.iter(_qn("t"))).strip()
                if text:
                    parts.append(text)
            elif tag == _qn("tbl"):
                rows = _table_rows(element)
                if rows:
                    parts.extend(rows)
                    parts.append("")  # blank line after each table

        text = "\n".join(parts)
        logger.debug(
            "file.docx_extracted",
            filename=filename,
            body_elements=len(list(doc.element.body)),
            chars=len(text),
        )
        return text
    except Exception as exc:
        logger.error(
            "file.docx_extraction_failed",
            filename=filename,
            error=str(exc),
            exc_info=True,
        )
        return f"[Could not extract text from '{filename}': {exc}]"


def _safe_filename(filename: str, taken: set[str]) -> str:
    """Strip path separators and make the name unique within the upload batch
    (brd.docx, brd-2.docx, brd-3.docx…)."""
    name = filename.replace("\\", "/").split("/")[-1].strip()
    if name in ("", ".", ".."):
        name = "unnamed"
    stem, suffix = Path(name).stem, Path(name).suffix
    candidate, n = name, 1
    while candidate in taken:
        n += 1
        candidate = f"{stem}-{n}{suffix}"
    taken.add(candidate)
    return candidate


def _extract_docx_images(raw: bytes, filename: str) -> list[tuple[bytes, str]]:
    """Return (bytes, mime_type) for each image embedded in a .docx that Gemini
    can read natively (diagrams, charts, screenshots…). Images over 4 MB are skipped."""
    images: list[tuple[bytes, str]] = []
    try:
        doc = docx.Document(io.BytesIO(raw))
        for rel in doc.part.rels.values():
            if "image" not in rel.reltype.lower():
                continue
            try:
                img_part = rel.target_part
                img_bytes = img_part.blob
                img_mime = img_part.content_type
                if img_mime not in _EMBEDDED_IMAGE_MIMES:
                    continue
                if len(img_bytes) > _MAX_EMBEDDED_IMAGE_BYTES:
                    logger.debug(
                        "file.docx_image_skipped_too_large",
                        filename=filename,
                        mime_type=img_mime,
                        size_bytes=len(img_bytes),
                    )
                    continue
                images.append((img_bytes, img_mime))
            except Exception:
                pass
        if images:
            logger.debug(
                "file.docx_images_extracted",
                filename=filename,
                image_count=len(images),
            )
    except Exception as exc:
        logger.warning(
            "file.docx_image_extraction_failed",
            filename=filename,
            error=str(exc),
            exc_info=True,
        )
    return images


def _xlsx_images_or_none(raw: bytes, filename: str) -> list[tuple[bytes, str]]:
    """The workbook's model-readable images; none when it can't be read (its text extraction leaves a note)."""
    try:
        return extract_xlsx_images(raw, _EMBEDDED_IMAGE_MIMES, _MAX_EMBEDDED_IMAGE_BYTES)
    except Exception as exc:
        logger.warning("file.xlsx_image_extraction_failed", filename=filename, error=str(exc), exc_info=True)
        return []


async def save_uploads(
    files: list[UploadFile], user_email: str, project_id: str, session_id: str
) -> tuple[list[dict], list[genai_types.Part], list[dict]]:
    """
    Save every uploaded file within MAX_FILE_BYTES to storage under uploads/.

    Returns:
      - file_keys: the files Gemini reads natively, in upload order — PDFs and images
        as {"key", "mime_type"}, and for each .docx or .xlsx with embedded images a
        {"text": label} entry followed by one {"key", "mime_type"} per image.
        A first request records this list in session state as _uploaded_file_keys,
        where the orchestrator's doc_reader picks it up.
      - notice_parts: text notices for files the model can't read (too large,
        unsupported type), added to the runner message.
      - attachments: {name, storage_key} of every stored file, for the chat entry.

    Text files, .docx and .xlsx text are extracted separately by extract_text_from_files.
    """
    storage = await get_storage()
    taken: set[str] = set()
    file_keys: list[dict] = []
    attachments: list[dict] = []
    notice_parts: list[genai_types.Part] = []

    async def _store(key: str, data: bytes, content_type: str) -> None:
        if storage is None:
            raise RuntimeError("Document storage is not configured.")
        await storage.write(key, data, content_type)

    async def _store_images(images: list[tuple[bytes, str]], label: str, images_dir: str) -> None:
        """Store a document's images and list them in file_keys after their label."""
        if not images:
            return
        file_keys.append({"text": label})
        for n, (img_bytes, img_mime) in enumerate(images, start=1):
            ext = img_mime.split("/")[-1].replace("jpeg", "jpg")
            img_key = build_storage_key(user_email, project_id, session_id, "uploads", images_dir, f"image-{n}.{ext}")
            await _store(img_key, img_bytes, img_mime)
            file_keys.append({"key": img_key, "mime_type": img_mime})

    for upload in files:
        filename = upload.filename or "unnamed"
        try:
            await upload.seek(0)
            raw = await upload.read()
        except Exception as exc:
            logger.error(
                "file.read_failed",
                filename=filename,
                error=str(exc),
                exc_info=True,
            )
            continue

        size_bytes = len(raw)
        mime_type, _ = mimetypes.guess_type(filename)

        if size_bytes > MAX_FILE_BYTES:
            size_mb = size_bytes // (1024 * 1024)
            logger.warning(
                "file.skipped_too_large",
                filename=filename,
                size_mb=size_mb,
                limit_mb=MAX_FILE_BYTES // (1024 * 1024),
                mime_type=mime_type,
            )
            notice_parts.append(genai_types.Part(
                text=f"[File '{filename}' skipped — {size_mb} MB exceeds the {MAX_FILE_BYTES // (1024*1024)} MB limit.]"
            ))
            continue

        safe_name = _safe_filename(filename, taken)
        key = build_storage_key(user_email, project_id, session_id, "uploads", safe_name)
        await _store(key, raw, mime_type or upload.content_type or "application/octet-stream")
        attachments.append({"name": filename, "storage_key": key})

        if _is_docx(filename, mime_type):
            logger.debug(
                "file.handling",
                filename=filename,
                size_bytes=size_bytes,
                mime_type=mime_type,
                handling="docx_text_and_image_extraction",
            )
            images = _extract_docx_images(raw, filename)
            await _store_images(images, f"[Images from Word document '{filename}']", f"{Path(safe_name).stem}-images")
        elif _is_xlsx(filename, mime_type):
            logger.debug(
                "file.handling",
                filename=filename,
                size_bytes=size_bytes,
                mime_type=mime_type,
                handling="xlsx_text_and_image_extraction",
            )
            images = await asyncio.to_thread(_xlsx_images_or_none, raw, filename)
            # The full name keeps brd.xlsx's images apart from brd.docx's.
            await _store_images(images, f"[Images from Excel workbook '{filename}']", f"{safe_name}-images")
        elif mime_type and mime_type in _GEMINI_NATIVE_BINARY:
            logger.debug(
                "file.handling",
                filename=filename,
                size_bytes=size_bytes,
                mime_type=mime_type,
                handling="native_binary",
            )
            file_keys.append({"key": key, "mime_type": mime_type})
        elif mime_type and _is_text_file(filename, mime_type):
            logger.debug(
                "file.handling",
                filename=filename,
                size_bytes=size_bytes,
                mime_type=mime_type,
                handling="text_extracted",
            )
        elif mime_type:
            logger.warning(
                "file.handling",
                filename=filename,
                size_bytes=size_bytes,
                mime_type=mime_type,
                handling="unsupported_type_skipped",
            )
            notice_parts.append(genai_types.Part(
                text=f"[File '{filename}' (type: {mime_type}) — not natively readable by the model.]"
            ))
        else:
            logger.warning(
                "file.handling",
                filename=filename,
                size_bytes=size_bytes,
                mime_type=None,
                handling="unknown_type_skipped",
            )
            notice_parts.append(genai_types.Part(
                text=f"[File '{filename}' — unrecognised type, content not provided.]"
            ))

    if files:
        logger.info(
            "file.uploads_saved",
            session_id=session_id,
            file_count=len(files),
            model_readable=sum(1 for e in file_keys if "key" in e),
        )
    return file_keys, notice_parts, attachments


async def extract_text_from_files(files: list[UploadFile]) -> str:
    """
    Extract text from files that can be decoded without an LLM:
      - Text files (txt, md, yaml, json, …): decoded as UTF-8
      - Word documents (.docx): parsed with python-docx
      - Excel workbooks (.xlsx): parsed with openpyxl

    Rewinds each stream before reading so this can run after save_uploads.
    PDFs and images are skipped here — the orchestrator's doc_reader_agent
    handles them via Gemini's native binary reading.
    """
    texts: list[str] = []
    for upload in files:
        filename = upload.filename or "unnamed"
        try:
            await upload.seek(0)
            raw = await upload.read()
        except Exception as exc:
            logger.error(
                "file.seek_read_failed",
                filename=filename,
                error=str(exc),
                exc_info=True,
            )
            continue

        mime_type, _ = mimetypes.guess_type(filename)

        if len(raw) > MAX_FILE_BYTES:
            continue

        if _is_docx(filename, mime_type):
            text = _extract_docx_text(raw, filename)
            texts.append(f"=== {filename} ===\n{text}\n=== end {filename} ===")
        elif _is_xlsx(filename, mime_type):
            text = await _xlsx_text_or_note(raw, filename)
            texts.append(f"=== {filename} ===\n{text}\n=== end {filename} ===")
        elif _is_text_file(filename, mime_type):
            try:
                decoded = raw.decode("utf-8", errors="replace")
                texts.append(f"=== {filename} ===\n{decoded}\n=== end {filename} ===")
                logger.debug(
                    "file.text_decoded",
                    filename=filename,
                    size_bytes=len(raw),
                    chars=len(decoded),
                )
            except Exception as exc:
                logger.error(
                    "file.text_decode_failed",
                    filename=filename,
                    error=str(exc),
                    exc_info=True,
                )

    combined = "\n\n".join(texts)
    if combined:
        logger.info(
            "file.text_extraction_done",
            file_count=len(files),
            extracted_files=len(texts),
            total_chars=len(combined),
        )
    return combined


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
    the same role extract_text_from_files plays for uploaded documents."""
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
    file_parts: list[genai_types.Part] | None = None,
    state_delta: dict | None = None,
    event_callback: Callable[[dict], Any] | None = None,
) -> None:
    """
    Run one workflow turn and record its outcome in runs.status: a question →
    qna_waiting, the sentinel → generating_spec (agents start in the background),
    the end of the workflow → status_after_spec_round. Any exception fails the run
    at `step` before re-raising.
    """
    try:
        await _run_turn(session_id, user_email, message, file_parts, state_delta, event_callback)
    except Exception as exc:
        message, error_code = _failure(exc, session_id, step)
        await runs.set_failed(session_id, step, message, error_code=error_code)
        raise


async def _run_turn(
    session_id: str,
    user_email: str,
    message: str | genai_types.Content,
    file_parts: list[genai_types.Part] | None,
    state_delta: dict | None,
    event_callback: Callable[[dict], Any] | None,
) -> None:
    """Call runner.run_async with the message and read its whole event stream,
    noting the first HITL pause (a question or the agents sentinel)."""
    logger.debug(
        "workflow.runner.enter",
        session_id=session_id,
        message_type=type(message).__name__,
        file_parts_count=len(file_parts) if file_parts else 0,
    )

    if isinstance(message, genai_types.Content):
        if file_parts:
            content = genai_types.Content(
                role=message.role,
                parts=list(message.parts or []) + file_parts,
            )
        else:
            content = message
    else:
        parts = [genai_types.Part(text=message)]
        if file_parts:
            parts.extend(file_parts)
        content = genai_types.Content(role="user", parts=parts)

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
    file_parts: list[genai_types.Part] | None = None,
    state_delta: dict | None = None,
) -> None:
    """run_until_pause_or_done outside a request: a failure is recorded on the run, not raised
    (error "Cancelled" if cancelled)."""
    logger.info("background_task.started", session_id=session_id, step=step)
    t0 = time.perf_counter()
    try:
        async with model_scope():
            await run_until_pause_or_done(session_id, user_email, message, step, file_parts, state_delta)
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
    file_parts: list[genai_types.Part] | None,
    state_delta: dict | None,
    url: str | None,
    kind: str | None,
) -> None:
    """Run one Pick my Brain turn on the database pinned when it was started (`url`)."""
    with use_database(user_email, url, kind):
        await _run_background_turn(session_id, user_email, message, FailedStep.QNA, file_parts, state_delta)


def start_turn_background(
    session_id: str,
    user_email: str,
    message: str | genai_types.Content,
    file_parts: list[genai_types.Part] | None = None,
    state_delta: dict | None = None,
) -> None:
    """Start a Pick my Brain turn on the request's pinned database. The run must already be qna_running,
    which is what rejects another message meanwhile."""
    logger.info("workflow.turn.scheduling", session_id=session_id)
    url, kind = pinned_database()
    _turn_tasks[session_id] = asyncio.create_task(
        _run_turn_background(session_id, user_email, message, file_parts, state_delta, url, kind)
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
        file_keys, notice_parts, attachments = await save_uploads(files, user_email, run.project_id, sid)
        text_content = await extract_text_from_files(files) if files else ""
        effective_message = compose_effective_message(
            message or "", text_content, repo_section(repo_result)
        )
        logger.info(
            "workflow.run.effective_message_built",
            session_id=sid,
            original_len=len(message) if message else 0,
            effective_len=len(effective_message),
            has_repo=repo_result is not None,
            has_doc=bool(text_content),
        )
        await runs.set_setup(db, sid, *setup)
        await runs.set_requirements(db, sid, effective_message)
        stage_no = await runs.next_stage(db, sid)
        await runs.append_message(sid, make_request_entry(
            stage_no,
            message or "",
            attachments,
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
        file_parts=notice_parts or None,
        state_delta={
            "_uploaded_file_keys": file_keys,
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
    """Start the next stage: the feedback entry, then a feedback round of the workflow."""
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
    await runs.set_status(db, sid, RunStatus.QNA_RUNNING)

    try:
        # Feedback files are stored and their text is passed on; PDFs and images
        # in feedback are stored but not read by the model (known gap).
        _, notice_parts, attachments = await save_uploads(files, user_email, run.project_id, sid)
        doc_text = await extract_text_from_files(files) if files else ""
        stage_no = await runs.next_stage(db, sid)
        await runs.append_message(sid, make_feedback_entry(stage_no, feedback, attachments))
    except Exception as exc:
        await runs.set_failed(sid, FailedStep.QNA, step_error_message(exc, sid, FailedStep.QNA))
        raise

    node_input = "\n\n".join(filter(None, [
        "FEEDBACK — revise or extend the previously generated outputs.",
        f"Original Message:\n{run.requirements}" if run.requirements else "",
        f"Already generated: {', '.join(already_done)}" if already_done else "",
        f"User Feedback:\n{feedback}",
        f"UPLOADED DOCUMENT CONTENT:\n{doc_text}" if doc_text else "",
    ]))
    start_turn_background(
        sid, user_email, node_input, file_parts=notice_parts or None,
        state_delta={"_feedback_raw": feedback, "_feedback_has_files": bool(files)},
    )
