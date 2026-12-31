"""Tests for document versions, uploads, background failure and cancellation."""
import asyncio
import io
import struct
import zlib

import docx
import pytest

from app.core.user_errors import STEP_FALLBACK
from app.db.models import RunStatus
from app.db.session import session_scope
from app.orchestrator.orchestrator import _save_document_version
from app.repositories import run_documents, runs
from app.services import workflow_service as ws
from tests.support import FAR_END_DATE, auth, create_project, create_run, question_event, requires_db, text_pdf

pytestmark = requires_db

OWNER = "owner@example.com"


# ── helpers ───────────────────────────────────────────────────────────────────

def fake_runner(monkeypatch, *events, raises: Exception | None = None, on_call=None):
    """Replace the shared runner's run_async; records each call's arguments."""
    calls: list = []

    async def run_async(*, user_id, session_id, new_message, state_delta=None, **_):
        calls.append({"user_id": user_id, "session_id": session_id, "new_message": new_message, "state_delta": state_delta})
        if on_call:
            await on_call(session_id)
        if raises:
            raise raises
        for event in events:
            yield event

    monkeypatch.setattr(ws.get_runner(), "run_async", run_async)
    return calls


async def make_run(api, status: RunStatus | None = None, email: str = OWNER) -> dict:
    project_id = await create_project(api, email)
    run = await create_run(api, email, project_id)
    if status:
        async with session_scope() as db:
            await runs.set_status(db, run["run_id"], status)
    return run


async def load_run(run_id: str):
    async with session_scope() as db:
        return await runs.get(db, run_id)


def png_bytes() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b"")


def docx_with_image() -> bytes:
    document = docx.Document()
    document.add_paragraph("Requirements with a diagram")
    document.add_picture(io.BytesIO(png_bytes()))
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


# ── 4. versioned documents ────────────────────────────────────────────────────

async def test_two_dispatches_create_two_versions(api, fake_storage):
    run = await make_run(api, RunStatus.GENERATING_SPEC)
    sid, project_id = run["run_id"], run["project_id"]

    key1 = await _save_document_version(OWNER, sid, "hld", "hld_output", "# HLD v1")
    key2 = await _save_document_version(OWNER, sid, "hld", "hld_output", "# HLD v2")

    assert key1 == f"{OWNER}/{project_id}/{sid}/documents/v1/hld.md"
    assert key2 == f"{OWNER}/{project_id}/{sid}/documents/v2/hld.md"
    assert fake_storage.files[key1][0] == b"# HLD v1"
    assert fake_storage.files[key2][0] == b"# HLD v2"
    async with session_scope() as db:
        latest = await run_documents.get_version(db, sid, "hld_output", None)
        assert await run_documents.next_version(db, sid, "hld_output") == 3
    assert latest.version == 2
    assert latest.storage_key == key2
    assert not latest.storage_key.startswith("gs://")


# ── 5. uploads go to storage, not session state ───────────────────────────────

async def test_uploads_are_stored_and_listed_in_session_state(api, monkeypatch, fake_storage):
    calls = fake_runner(monkeypatch, question_event())
    run = await make_run(api)
    sid, project_id = run["run_id"], run["project_id"]
    pdf = text_pdf("Opening hours")
    files = [
        ("files", ("spec.pdf", pdf, "application/pdf")),
        ("files", ("brd.docx", docx_with_image(), "application/octet-stream")),
    ]
    resp = await api.post(f"/v1/runs/{sid}/messages", data={"message": "Build it", "target_end_date": FAR_END_DATE}, files=files, headers=auth(OWNER))
    assert resp.status_code == 200, resp.text
    await ws._turn_tasks[sid]

    prefix = f"{OWNER}/{project_id}/{sid}/uploads"
    assert fake_storage.files[f"{prefix}/spec.pdf"] == (pdf, "application/pdf")
    assert f"{prefix}/brd.docx" in fake_storage.files
    assert fake_storage.files[f"{prefix}/brd.docx-images/image-1.png"][1] == "image/png"

    # The file list goes to the session through state_delta, not as binary message parts.
    assert calls[0]["state_delta"] == {"_uploaded_file_keys": [
        {"key": f"{prefix}/spec.pdf", "mime_type": "application/pdf", "name": "spec.pdf", "standalone": True},
        {"text": "[Images from Word document 'brd.docx']", "standalone": False},
        {"key": f"{prefix}/brd.docx-images/image-1.png", "mime_type": "image/png", "name": "brd.docx", "standalone": False},
    ], "codebase_content": ""}
    message = calls[0]["new_message"]
    assert all(part.inline_data is None for part in message.parts)
    assert "Requirements with a diagram" in message.parts[0].text


# ── 6. background failure ─────────────────────────────────────────────────────

async def test_background_exception_marks_run_failed(api, monkeypatch):
    run = await make_run(api, RunStatus.GENERATING_SPEC)
    sid = run["run_id"]
    fake_runner(monkeypatch, raises=RuntimeError("model exploded"))

    await ws._run_agents_background(sid, OWNER, "sentinel-1")

    row = await load_run(sid)
    fallback = STEP_FALLBACK.format(ref=sid[:8])
    assert (row.status, row.failed_step, row.error) == (RunStatus.FAILED, "spec", fallback)
    assert row.messages[-1]["error_code"] == "spec_failed"
    body = (await api.get(f"/v1/runs/{sid}/status", headers=auth(OWNER))).json()
    assert body["status"] == "failed"
    assert body["error"] == fallback


# ── 12. cancellation ──────────────────────────────────────────────────────────

async def test_cancelled_background_task_fails_run_as_interrupted(api, monkeypatch):
    run = await make_run(api, RunStatus.GENERATING_SPEC)
    sid = run["run_id"]
    started = asyncio.Event()

    async def hang(_session_id):
        started.set()
        await asyncio.sleep(3600)

    fake_runner(monkeypatch, on_call=hang)
    ws.ensure_agents_background(sid, OWNER, "sentinel-1")
    task = ws._agent_tasks[sid]
    await asyncio.wait_for(started.wait(), timeout=5)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    row = await load_run(sid)
    assert (row.status, row.error) == (RunStatus.FAILED, ws.CANCELLED_ERROR)
    assert row.messages[-1]["error_code"] == "interrupted"
