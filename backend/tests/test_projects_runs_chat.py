"""Tests for projects, runs, stages, chat history, status, documents and locks."""
import asyncio
from datetime import date

import pytest
from structlog.testing import capture_logs

from app.db.models import FailedStep, Run, RunStatus
from app.db.session import session_scope
from app.orchestrator import orchestrator as orch
from app.orchestrator.orchestrator import _save_document_version
from app.repositories import runs
from app.schemas.messages import make_request_entry
from app.services import run_summary
from app.services import workflow_service as ws
from app.services.git_reader import GitReadError, RepoContent
from tests.support import (
    DONE,
    auth,
    create_project,
    create_run,
    fake_models,
    first_request_dates,
    intent,
    question,
    question_event,
    requires_db,
    text_pdf,
)

pytestmark = requires_db

OWNER = "chat-owner@example.com"
OTHER = "chat-other@example.com"


# ── helpers ───────────────────────────────────────────────────────────────────

def fake_runner(monkeypatch, *events, on_call=None):
    """Replace the shared runner's run_async (no orchestrator); records each call."""
    calls: list = []

    async def run_async(*, user_id, session_id, new_message, **_):
        calls.append(session_id)
        if on_call:
            await on_call(session_id)
        for event in events:
            yield event

    monkeypatch.setattr(ws.get_runner(), "run_async", run_async)
    return calls


async def make_run(api, email: str = OWNER, status: RunStatus | None = None, project_id: str | None = None) -> dict:
    project_id = project_id or await create_project(api, email)
    run = await create_run(api, email, project_id)
    if status:
        async with session_scope() as db:
            await runs.set_status(db, run["run_id"], status)
    return run


async def load_run(run_id: str) -> Run:
    async with session_scope() as db:
        return await runs.get(db, run_id)


async def send(api, run_id: str, email: str = OWNER, files=None, confirm: bool = True, **data):
    """Post a chat message, wait for its turn and return the run's status. When that is the final check
    and `confirm` is set, answer it with Yes. A rejected message returns its own response."""
    resp = await api.post(f"/v1/runs/{run_id}/messages", data=first_request_dates(data), files=files, headers=auth(email))
    if resp.is_success:
        assert resp.json()["status"] == RunStatus.QNA_RUNNING
        await ws._turn_tasks[run_id]
        resp = await api.get(f"/v1/runs/{run_id}/status", headers=auth(email))
    question = resp.json().get("question") if resp.is_success else None
    if confirm and question and question.get("is_final_check"):
        return await send(api, run_id, email, answer="Yes")
    return resp


async def wait_agents(run_id: str) -> None:
    await ws._agent_tasks[run_id]


def kinds(run: Run) -> list[str]:
    return [m["kind"] for m in run.messages]


# ── 1. project CRUD and ownership ─────────────────────────────────────────────

async def test_project_crud_ownership_and_soft_delete(api):
    created = await api.post("/v1/projects", json={"name": "  Clinic  ", "description": "Dental"}, headers=auth(OWNER))
    assert created.status_code == 201
    project = created.json()
    assert (project["name"], project["status"], project["run_count"], project["latest_run"]) == ("Clinic", "draft", 0, None)
    pid = project["id"]

    patched = await api.patch(f"/v1/projects/{pid}", json={"name": "Clinic booking", "description": None}, headers=auth(OWNER))
    assert (patched.json()["name"], patched.json()["description"]) == ("Clinic booking", None)
    assert (await api.get(f"/v1/projects/{pid}", headers=auth(OWNER))).json()["name"] == "Clinic booking"
    run = await create_run(api, OWNER, pid)

    for method, url in [("GET", f"/v1/projects/{pid}"), ("PATCH", f"/v1/projects/{pid}"),
                        ("DELETE", f"/v1/projects/{pid}"), ("GET", f"/v1/runs/{run['run_id']}")]:
        resp = await api.request(method, url, json={"name": "x"} if method == "PATCH" else None, headers=auth(OTHER))
        assert resp.status_code == 404 and resp.json() == {"detail": "Not found."}

    assert (await api.delete(f"/v1/projects/{pid}", headers=auth(OWNER))).status_code == 204
    assert (await api.get(f"/v1/projects/{pid}", headers=auth(OWNER))).status_code == 404
    assert (await api.get(f"/v1/runs/{run['run_id']}", headers=auth(OWNER))).status_code == 404
    listed = (await api.get("/v1/projects", headers=auth(OWNER))).json()["projects"]
    assert pid not in [p["id"] for p in listed]


# ── 2. run numbers ────────────────────────────────────────────────────────────

async def test_run_numbers_are_never_reused(api):
    pid = await create_project(api, OWNER)
    numbers = [(await create_run(api, OWNER, pid))["run_number"] for _ in range(3)]
    assert numbers == [1, 2, 3]
    second = (await api.get(f"/v1/projects/{pid}/runs", headers=auth(OWNER))).json()["runs"][1]
    assert (await api.delete(f"/v1/runs/{second['run_id']}", headers=auth(OWNER))).status_code == 204

    assert (await create_run(api, OWNER, pid))["run_number"] == 4
    listed = (await api.get(f"/v1/projects/{pid}/runs", headers=auth(OWNER))).json()["runs"]
    assert [r["run_number"] for r in listed] == [4, 3, 1]


# ── 3. date validation ────────────────────────────────────────────────────────

async def test_first_message_date_errors_are_422(api):
    sid = (await make_run(api))["run_id"]

    async def first(**data):
        return await api.post(f"/v1/runs/{sid}/messages", data={"message": "Build it", **data}, headers=auth(OWNER))

    assert (await first()).status_code == 422
    assert (await first(start_date="2026-10-20", target_end_date="2026-10-19")).status_code == 422
    assert (await first(target_end_date="2000-01-01")).status_code == 422  # before today

    row = await load_run(sid)
    assert row.status == RunStatus.CREATED
    assert (row.start_date, row.target_end_date, row.note, row.messages) == (None, None, None, [])


# ── 4. first message ──────────────────────────────────────────────────────────

async def test_first_message_writes_request_and_returns_question(api, monkeypatch, fake_storage):
    fake_models(monkeypatch, [question("Which database?", "PostgreSQL", message="Thanks, clear brief.")])
    run = await make_run(api)
    sid = run["run_id"]

    resp = await send(
        api, sid, message="Build a clinic app", target_end_date="2099-12-31", note="  Adds SMS reminders ",
        files=[("files", ("notes.txt", b"Opening hours 9-5", "text/plain"))],
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["status"], body["stage_no"]) == ("qna_waiting", 1)
    assert body["question"]["content"] == "Thanks, clear brief.\n\nWhich database?"
    assert body["question"]["recommendation"] == "PostgreSQL"
    assert body["question"]["is_final_check"] is False

    row = await load_run(sid)
    assert (row.start_date, row.target_end_date) == (run_summary.today_utc(), date(2099, 12, 31))
    assert row.note == "Adds SMS reminders"
    assert row.current_stage_no == 1
    request = row.messages[0]
    assert (request["kind"], request["content"], request["seq"]) == ("request", "Build a clinic app", 1)
    assert request["attachments"] == [
        {"name": "notes.txt", "storage_key": f"{OWNER}/{run['project_id']}/{sid}/uploads/notes.txt"}
    ]


# ── 5. answer intents ─────────────────────────────────────────────────────────

async def test_ok_and_just_generate_answers(api, monkeypatch, fake_storage):
    fake_models(
        monkeypatch,
        [question("Which database?", "PostgreSQL", topic="database"), question("SMS reminders?", "Yes, Twilio", topic="sms")],
        intents=[intent(accepts_recommendation=True), intent(stop_interview=True)],
    )
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a clinic app")

    await send(api, sid, answer="ok")
    resp = await send(api, sid, answer="just generate")
    assert resp.json()["status"] == "generating_spec"
    await wait_agents(sid)

    answers = [m for m in (await load_run(sid)).messages if m["kind"] == "answer"]
    assert answers[0]["content"] == "ok"
    assert answers[0]["status"] == "saved"
    assert answers[0]["saved"] == [{"topic": "database", "value": "PostgreSQL", "status": "answered"}]
    assert "stopped_questions" not in answers[0]
    assert answers[1]["stopped_questions"] is True
    assert answers[1]["saved"] == [{"topic": "sms", "value": "", "status": "out_of_scope"}]


# ── 6. replay does not duplicate entries ──────────────────────────────────────

async def test_replay_writes_each_entry_once(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [question("Q0?"), question("Q1?", final=True), DONE])
    sid = (await make_run(api))["run_id"]

    await send(api, sid, message="Build a clinic app")
    await send(api, sid, answer="A0")
    await send(api, sid, answer="A1")
    await wait_agents(sid)

    row = await load_run(sid)
    assert row.status == RunStatus.SPEC_READY
    assert kinds(row) == ["request", "question", "answer", "question", "answer", "output"]
    assert [m["seq"] for m in row.messages] == [1, 2, 3, 4, 5, 6]
    assert row.messages[3]["is_final_check"] is True
    assert row.messages[5]["documents"] == [{"doc": "hld", "version": 1}]
    # Replays are served from ADK's recorded events; the final check's reply ends the
    # interview without another call.
    assert models["pick_my_brain"].calls == 2


# ── 7. feedback starts stage 2 ────────────────────────────────────────────────

async def test_feedback_creates_stage_two_documents(api, monkeypatch, fake_storage):
    fake_models(monkeypatch, [question("Q0?"), DONE, DONE])
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a clinic app")
    await send(api, sid, answer="A0")
    await wait_agents(sid)

    resp = await send(api, sid, feedback="Use PostgreSQL instead of MySQL")
    assert resp.json()["status"] == "generating_spec"
    assert resp.json()["stage_no"] == 2
    await wait_agents(sid)

    row = await load_run(sid)
    assert row.status == RunStatus.SPEC_READY and row.current_stage_no == 2
    assert [(m["kind"], m["stage_no"]) for m in row.messages][-4:] == [
        ("feedback", 2), ("question", 2), ("answer", 2), ("output", 2),
    ]
    assert row.messages[-1]["documents"] == [{"doc": "hld", "version": 2}]

    docs = (await api.get(f"/v1/runs/{sid}/documents", headers=auth(OWNER))).json()["documents"]
    assert [(v["version"], v["stage_no"]) for v in docs[0]["versions"]] == [(2, 2), (1, 1)]
    v1 = await api.get(f"/v1/runs/{sid}/documents/hld?version=1", headers=auth(OWNER))
    assert v1.status_code == 200 and v1.text == "# hld document"


# ── 8. wrong state → 409 ──────────────────────────────────────────────────────

async def test_messages_in_wrong_state_get_409(api, monkeypatch):
    calls = fake_runner(monkeypatch, question_event())
    ready = (await make_run(api, status=RunStatus.SPEC_READY))["run_id"]
    generating = (await make_run(api, status=RunStatus.GENERATING_SPEC))["run_id"]

    answer_to_ready = await send(api, ready, answer="yes")
    feedback_to_generating = await send(api, generating, feedback="more")
    answer_to_generating = await send(api, generating, answer="yes")

    assert answer_to_ready.status_code == 409
    assert answer_to_ready.json()["detail"] == "Send feedback to change the documents."
    for resp in (feedback_to_generating, answer_to_generating):
        assert resp.status_code == 409
        assert resp.json()["detail"] == "Documents are being generated. Try again when they are ready."
    assert calls == []


# ── 9. concurrent appends ─────────────────────────────────────────────────────

async def test_concurrent_appends_keep_both_entries(api):
    sid = (await make_run(api))["run_id"]

    await asyncio.gather(
        runs.append_message(sid, make_request_entry(1, "first")),
        runs.append_message(sid, make_request_entry(1, "second")),
    )

    row = await load_run(sid)
    assert sorted(m["seq"] for m in row.messages) == [1, 2]
    assert {m["content"] for m in row.messages} == {"first", "second"}
    assert row.messages_version == 2


# ── 10. project status and needs attention ────────────────────────────────────

async def test_project_status_and_needs_attention(api):
    email = "overview@example.com"

    async def project_with(*statuses: RunStatus) -> tuple[str, list[str]]:
        pid = await create_project(api, email)
        return pid, [(await make_run(api, email, status, pid))["run_id"] for status in statuses]

    clarifying, _ = await project_with(RunStatus.CREATED, RunStatus.QNA_WAITING)
    in_progress, _ = await project_with(RunStatus.GENERATING_SPEC)
    draft, _ = await project_with(RunStatus.CREATED)
    failed_project, (failed_run, _) = await project_with(RunStatus.CREATED, RunStatus.SPEC_READY)
    await runs.set_failed(failed_run, FailedStep.QNA, "boom")
    _, waiting = await project_with(*[RunStatus.QNA_WAITING] * 6)

    body = (await api.get("/v1/projects", headers=auth(email))).json()
    status_by_id = {p["id"]: p["status"] for p in body["projects"]}
    assert status_by_id[clarifying] == "clarifying"
    assert status_by_id[in_progress] == "in_progress"
    assert status_by_id[draft] == "draft"
    assert status_by_id[failed_project] == "in_progress"  # failed runs are ignored
    assert body["projects"][0]["latest_run"]["run_number"] == 6  # newest activity first

    cards = body["needs_attention"]
    assert len(cards) == 6
    assert [c["run_id"] for c in cards] == list(reversed(waiting))  # newest first; older cards cut
    assert all(c["reason"] == "waiting_for_answer" for c in cards)

    await runs.set_failed(failed_run, FailedStep.QNA, "boom again")
    first = (await api.get("/v1/projects", headers=auth(email))).json()["needs_attention"][0]
    assert (first["reason"], first["text"]) == ("failed", "Run 1 failed while asking questions")


# ── 11. steps ─────────────────────────────────────────────────────────────────

def _run(**fields) -> Run:
    defaults = dict(
        session_id="r", project_id="p", run_number=1, start_date=date(2026, 10, 13),
        target_end_date=date(2026, 10, 28), status=RunStatus.CREATED, current_stage_no=0,
        messages=[], failed_step=None,
    )
    return Run(**{**defaults, **fields})


def _step(steps: list[dict], key: str) -> tuple[str, str]:
    step = next(s for s in steps if s["key"] == key)
    return step["state"], step["progress"]


def test_steps_progress_texts():
    today = date(2026, 10, 13)
    created = run_summary.compute_steps(_run(), None, today)
    assert [s["key"] for s in created] == ["setup", "qna", "specs", "tasks"]
    assert _step(created, "setup") == ("current", "Day 1 of 16")
    assert _step(created, "tasks") == ("not_started", "")

    future = run_summary.compute_steps(_run(start_date=date(2026, 10, 20)), None, today)
    assert _step(future, "setup") == ("current", "Starts 10-20")
    overdue = run_summary.compute_steps(_run(), None, date(2026, 10, 29))
    assert _step(overdue, "setup") == ("current", "Overdue since 10-28")

    request = {"kind": "request", "content": "Build it", "repo_url": "https://git/x", "attachments": [{}, {}]}
    answers = [{"kind": "answer", "content": "a"}] * 2
    generating = run_summary.compute_steps(
        _run(status=RunStatus.GENERATING_SPEC, current_stage_no=1, messages=[request, *answers]), None, today
    )
    assert _step(generating, "setup") == ("done", "Day 1 of 16 · 1 repo · 2 docs · text")
    assert _step(generating, "qna") == ("done", "2 answered")
    assert _step(generating, "specs") == ("current", "Generating…")

    ready = run_summary.compute_steps(
        _run(status=RunStatus.SPEC_READY, current_stage_no=2, messages=[request, {"kind": "output", "content": ""}]), 3, today
    )
    assert _step(ready, "specs") == ("current", "v3 · stage 2")

    failed = run_summary.compute_steps(
        _run(status=RunStatus.FAILED, failed_step=FailedStep.QNA, current_stage_no=1, messages=[request]), None, today
    )
    assert _step(failed, "qna") == ("current", "Failed")


# ── 12. document stream ───────────────────────────────────────────────────────

async def test_document_stream(api, fake_storage):
    run = await make_run(api, status=RunStatus.GENERATING_SPEC)
    sid = run["run_id"]
    await _save_document_version(OWNER, sid, "hld", "hld_output", "# HLD v1")
    await _save_document_version(OWNER, sid, "hld", "hld_output", "# HLD v2")

    latest = await api.get(f"/v1/runs/{sid}/documents/hld", headers=auth(OWNER))
    first = await api.get(f"/v1/runs/{sid}/documents/hld?version=1", headers=auth(OWNER))

    assert latest.status_code == 200 and latest.text == "# HLD v2"
    assert latest.headers["content-type"] == "text/markdown; charset=utf-8"
    assert latest.headers["content-disposition"] == 'inline; filename="hld-v2.md"'
    assert first.text == "# HLD v1"
    assert all(OWNER not in value and "documents/" not in value for value in latest.headers.values())
    assert (await api.get(f"/v1/runs/{sid}/documents/nope", headers=auth(OWNER))).status_code == 404
    assert (await api.get(f"/v1/runs/{sid}/documents/hld?version=9", headers=auth(OWNER))).status_code == 404
    assert (await api.get(f"/v1/runs/{sid}/documents/lld", headers=auth(OWNER))).status_code == 404


# ── 13. uploaded PDF is in session state before the orchestrator runs ─────────

async def test_pdf_key_in_state_before_orchestrator(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [question("Which database?")])
    seen: list = []
    original = orch._restore_file_parts

    async def spy(entries):
        seen.append(entries)
        return await original(entries)

    monkeypatch.setattr(orch, "_restore_file_parts", spy)
    run = await make_run(api)
    sid = run["run_id"]

    resp = await send(api, sid, message="Build it", files=[("files", ("spec.pdf", text_pdf("Opening hours"), "application/pdf"))])

    assert resp.status_code == 200, resp.text
    pdf_key = f"{OWNER}/{run['project_id']}/{sid}/uploads/spec.pdf"
    assert seen[0] == [{"key": pdf_key, "mime_type": "application/pdf", "name": "spec.pdf", "standalone": True}]
    assert models["doc_reader"].calls == 1


# ── 14. one request at a time per run ─────────────────────────────────────────

async def test_concurrent_answers_one_processed_and_runs_independent(api, monkeypatch, fake_storage):
    fake_models(monkeypatch, [question("Q0?"), question("Q1?")])
    entered, release = asyncio.Event(), asyncio.Event()
    arrivals: list[str] = []
    original = ws.send_answer

    async def gated(db, run, answer):
        arrivals.append(run.session_id)
        entered.set()
        await release.wait()
        return await original(db, run, answer)

    monkeypatch.setattr(ws, "send_answer", gated)
    first = (await make_run(api))["run_id"]
    second = (await make_run(api))["run_id"]
    await send(api, first, message="Build it")
    await send(api, second, message="Build it")

    # Same run: the second request is rejected while the first holds the lock.
    held = asyncio.create_task(send(api, first, answer="A"))
    await asyncio.wait_for(entered.wait(), timeout=5)
    rejected = await send(api, first, answer="A again")
    assert rejected.status_code == 409
    assert rejected.json()["detail"] == "Another action on this run is in progress."

    # A different run is not blocked by it.
    other = asyncio.create_task(send(api, second, answer="B"))
    for _ in range(100):
        if len(arrivals) == 2:
            break
        await asyncio.sleep(0.05)
    assert arrivals == [first, second]
    release.set()
    assert (await held).status_code == 200
    assert (await other).status_code == 200

    assert kinds(await load_run(first)).count("answer") == 1
    assert kinds(await load_run(second)).count("answer") == 1


async def test_message_returns_before_the_model_answers(api, monkeypatch):
    release = asyncio.Event()

    async def hold(_session_id):
        await release.wait()

    fake_runner(monkeypatch, question_event(), on_call=hold)
    sid = (await make_run(api))["run_id"]
    data = first_request_dates({"message": "Build it"})

    resp = await api.post(f"/v1/runs/{sid}/messages", data=data, headers=auth(OWNER))
    assert (resp.status_code, resp.json()["status"], resp.json()["question"]) == (200, "qna_running", None)

    rejected = await send(api, sid, answer="Too early")
    assert (rejected.status_code, rejected.json()["detail"]) == (
        409, "Pick my Brain is still working. Try again in a moment."
    )

    release.set()
    await ws._turn_tasks[sid]
    assert (await load_run(sid)).status == RunStatus.QNA_WAITING


# ── 15. stage-2 document storage path ─────────────────────────────────────────

async def test_stage_two_document_key_and_stage(api, fake_storage):
    run = await make_run(api, status=RunStatus.GENERATING_SPEC)
    sid = run["run_id"]
    async with session_scope() as db:
        await runs.next_stage(db, sid)
        await runs.next_stage(db, sid)

    key = await _save_document_version(OWNER, sid, "hld", "hld_output", "# HLD")

    assert key == f"{OWNER}/{run['project_id']}/{sid}/documents/v1/hld.md"
    docs = (await api.get(f"/v1/runs/{sid}/documents", headers=auth(OWNER))).json()["documents"]
    assert docs[0]["versions"][0]["stage_no"] == 2


# ── 16. attachments without storage keys ──────────────────────────────────────

async def test_messages_return_attachment_names_only(api, monkeypatch, fake_storage):
    fake_runner(monkeypatch, question_event())
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build it", files=[("files", ("brd.txt", b"Bookings", "text/plain"))])

    body = (await api.get(f"/v1/runs/{sid}/messages", headers=auth(OWNER))).json()

    assert body["current_stage_no"] == 1
    assert body["messages"][0]["attachments"] == [{"name": "brd.txt"}]
    assert "storage_key" in (await load_run(sid)).messages[0]["attachments"][0]


# ── 17. qna_running while Pick my Brain works; repo errors leave `created` ────

async def test_status_is_qna_running_while_pick_my_brain_works(api, monkeypatch, fake_storage):
    run = await make_run(api)
    sid, pid = run["run_id"], run["project_id"]
    seen: dict = {}

    async def check_while_running(_session_id):
        seen["status"] = (await api.get(f"/v1/runs/{sid}/status", headers=auth(OWNER))).json()
        seen["project"] = (await api.get(f"/v1/projects/{pid}", headers=auth(OWNER))).json()

    fake_runner(monkeypatch, question_event(), on_call=check_while_running)
    assert (await send(api, sid, message="Build it")).json()["status"] == "qna_waiting"
    assert (seen["status"]["status"], seen["status"]["question"]) == ("qna_running", None)
    assert seen["project"]["status"] == "clarifying"

    seen.clear()
    assert (await send(api, sid, answer="Postgres")).json()["status"] == "qna_waiting"
    assert seen["status"]["status"] == "qna_running"

    async def bad_repo(*_args, **_kwargs):
        raise GitReadError("Repository not found.")

    monkeypatch.setattr(ws, "fetch_repo_content", bad_repo)
    repo_run = (await make_run(api))["run_id"]
    resp = await send(api, repo_run, repo_url="https://example.com/missing.git")
    assert resp.status_code == 422
    assert (await load_run(repo_run)).status == RunStatus.CREATED

    monkeypatch.setattr(ws, "fetch_repo_content", good_repo)
    resp = await send(api, repo_run, repo_url="https://example.com/fixed.git")
    assert resp.json()["status"] == "qna_waiting"


async def good_repo(*_args, **_kwargs) -> RepoContent:
    return RepoContent(
        tree="main.py", content="=== main.py ===\nprint(1)", file_count=1,
        truncated=False, branch="default", source_url="https://example.com/fixed.git",
    )


async def test_unexpected_repo_error_puts_run_back_to_created(api, monkeypatch, fake_storage):
    fake_runner(monkeypatch, question_event())

    async def broken_repo(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(ws, "fetch_repo_content", broken_repo)
    sid = (await make_run(api))["run_id"]
    assert (await send(api, sid, repo_url="https://example.com/repo.git")).status_code == 500
    assert (await load_run(sid)).status == RunStatus.CREATED

    monkeypatch.setattr(ws, "fetch_repo_content", good_repo)
    resp = await send(api, sid, repo_url="https://example.com/repo.git")
    assert resp.status_code != 409
    assert resp.json()["status"] == "qna_waiting"


async def test_cancelled_repo_read_puts_run_back_to_created(api, monkeypatch):
    async def cancelled_repo(*_args, **_kwargs):
        raise asyncio.CancelledError

    monkeypatch.setattr(ws, "fetch_repo_content", cancelled_repo)
    sid = (await make_run(api))["run_id"]
    run = await load_run(sid)
    setup = (date(2026, 12, 1), date(2027, 1, 1), None, None)

    async with session_scope() as db:
        with pytest.raises(asyncio.CancelledError):
            await ws.start_first_request(db, run, setup, "Build it", [], "https://example.com/repo.git", None, None)

    assert (await load_run(sid)).status == RunStatus.CREATED


async def test_failed_status_reset_keeps_the_original_repo_error(api, monkeypatch):
    """If putting the run back to created fails, the user still gets the clone error, and the failure is logged."""
    async def bad_repo(*_args, **_kwargs):
        raise GitReadError("Repository not found.")

    real_set_status = runs.set_status

    async def set_status(db, session_id, status, error=None):
        if status == RunStatus.CREATED:
            raise RuntimeError("database unavailable")
        await real_set_status(db, session_id, status, error)

    monkeypatch.setattr(ws, "fetch_repo_content", bad_repo)
    monkeypatch.setattr(runs, "set_status", set_status)
    sid = (await make_run(api))["run_id"]

    with capture_logs() as logs:
        resp = await send(api, sid, repo_url="https://example.com/missing.git")

    assert resp.status_code == 422
    assert resp.json()["detail"] == "Repository not found."
    assert any(log["event"] == "workflow.run.reset_status_failed" for log in logs)

# ── 18. restart recovery ──────────────────────────────────────────────────────

async def test_restart_recovery_fails_interrupted_runs(api):
    generating = (await make_run(api, status=RunStatus.GENERATING_SPEC))["run_id"]
    qna_running = (await make_run(api, status=RunStatus.QNA_RUNNING))["run_id"]
    qna_waiting = (await make_run(api, status=RunStatus.QNA_WAITING))["run_id"]

    async with session_scope() as db:
        assert await runs.mark_interrupted(db) >= 2

    for run_id, step in [(generating, "spec"), (qna_running, "qna")]:
        row = await load_run(run_id)
        assert (row.status, row.failed_step) == (RunStatus.FAILED, step)
        assert row.messages[-1]["error_code"] == "interrupted"
    assert (await load_run(qna_waiting)).status == RunStatus.QNA_WAITING



# ── 19. an empty run before the first message ─────────────────────────────────

async def test_new_run_is_empty_until_first_message(api):
    pid = await create_project(api, OWNER)
    resp = await api.post(f"/v1/projects/{pid}/runs", headers=auth(OWNER))
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "created"
    assert (body["start_date"], body["target_end_date"], body["note"]) == (None, None, None)
    setup = next(s for s in body["steps"] if s["key"] == "setup")
    assert (setup["state"], setup["progress"]) == ("current", "")

    project = (await api.get(f"/v1/projects/{pid}", headers=auth(OWNER))).json()
    assert project["latest_run"]["date_line"] == "not started"
