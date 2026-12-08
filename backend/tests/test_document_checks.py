"""Regenerated documents keep valid syntax: raw existing document in agent input, and the pre-save check."""
import json

from structlog.testing import capture_logs

from app.core.constants import AGENTS_STARTING_SENTINEL, APP_NAME
from app.db.models import RunStatus
from app.orchestrator.planner import AGENT_REGISTRY
from app.services import workflow_service as ws
from app.services.document_checks import syntax_problems
from app.orchestrator import orchestrator as orch
from tests.support import DONE, FakeLlm, fake_models, requires_db, requires_gemini
from tests.test_projects_runs_chat import OWNER, load_run, make_run, send, wait_agents
from tests.test_reply_handling import inputs
from tests.test_source_fidelity import agent_input, judge_fail, run_agent

MERMAID_ESCAPED = "# HLD\n```mermaid\nerDiagram\\n  PATIENT ||--o{ APPOINTMENT : books\n```\n"
TABLE_ESCAPED = "# HLD\n| Field | Type |\n|---|---|\\\n| name | text |\n"
CLEAN = "# HLD\n```mermaid\nflowchart TD\n  A[Book<br/>slot] --> B\n```\n| Field | Type |\n|---|---|\n| name | text |\n"
PREVIOUS = (
    '# HLD\nPatients say "book now"; files live under C:\\clinic\\data.\nLine two.\n'
    "```mermaid\nflowchart TD\n  A --> B\n```\n| Field | Type |\n|---|---|\n| name | text |\n"
)
JSON_PART_END = "\n\nexisting_document (the current version"


def raw_input(request) -> str:
    """The text a fake model received."""
    return "".join(p.text or "" for p in request.contents[-1].parts or [])


def saved_hld(storage) -> list[str]:
    """The saved HLD versions, oldest first."""
    return [data.decode() for key, (data, _) in sorted(storage.files.items()) if key.endswith("/hld.md")]


def test_syntax_problems():
    assert syntax_problems(MERMAID_ESCAPED)
    assert syntax_problems(TABLE_ESCAPED)
    assert syntax_problems(CLEAN) == []
    assert syntax_problems("```python\nprint('a\\nb')\n```\n| a | b |\n") == []


def assert_raw_document(text: str) -> None:
    """The JSON part has no existing_document; the text between the markers is PREVIOUS unchanged."""
    payload, marker, rest = text.partition(JSON_PART_END)
    assert marker and "existing_document" not in json.loads(payload)
    assert rest.split("<<<EXISTING_DOCUMENT\n", 1)[1] == PREVIOUS + "\nEXISTING_DOCUMENT>>>"


@requires_db
async def test_change_round_sends_the_document_as_raw_text(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE, DONE])
    models["hld"].replies = [PREVIOUS]
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a clinic app")
    await wait_agents(sid)
    await send(api, sid, feedback="Add a cancellation reason field")
    await wait_agents(sid)

    assert_raw_document(raw_input(models["hld"].requests[-1]))
    assert inputs(models["hld"])[-1]["existing_document"] == PREVIOUS


@requires_db
async def test_judge_rerun_sends_the_document_as_raw_text(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE])
    models["hld"].replies = [PREVIOUS]
    models["judge"].replies = [judge_fail("hld", "drops the phone field"), models["judge"].replies[0]]
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a clinic app")
    await wait_agents(sid)

    assert models["hld"].calls == 2
    assert_raw_document(raw_input(models["hld"].requests[1]))


@requires_db
async def test_escaped_output_is_rerun_once_before_saving(api, monkeypatch, fake_storage):
    for replies, saved, warnings in [([MERMAID_ESCAPED, CLEAN], CLEAN, 1), ([TABLE_ESCAPED, TABLE_ESCAPED], TABLE_ESCAPED, 2)]:
        fake_storage.files.clear()
        models = fake_models(monkeypatch, [DONE])
        models["hld"].replies = replies
        sid = (await make_run(api))["run_id"]
        with capture_logs() as logs:
            await send(api, sid, message="Build a clinic app")
            await wait_agents(sid)

        assert saved_hld(fake_storage) == [saved]
        assert models["hld"].calls == 2
        failed = [e for e in logs if e["event"] == "orchestrator.agent.syntax_check_failed"]
        assert [e["attempt"] for e in failed] == [1, 2][:warnings]


class CrashingRerunLlm(FakeLlm):
    """An agent whose second call (the rerun) dies once, as if the server stopped mid-call."""

    async def generate_content_async(self, llm_request, stream=False):
        if self.calls == 1:
            self.calls += 1
            raise RuntimeError("server stopped")
        async for response in super().generate_content_async(llm_request, stream):
            yield response


@requires_db
async def test_resume_during_the_rerun_saves_one_version(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE], plan=["hld", "ui_design"])
    hld = CrashingRerunLlm(model="fake", replies=[MERMAID_ESCAPED, CLEAN, CLEAN])
    monkeypatch.setattr(AGENT_REGISTRY["hld"], "model", hld)
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a clinic app")
    await wait_agents(sid)
    assert hld.calls == 2 and saved_hld(fake_storage) == []

    # Resume past the sentinel again: the workflow replays what it recorded before the crash.
    session = await ws.get_runner().session_service.get_session(app_name=APP_NAME, user_id=OWNER, session_id=sid)
    sentinel_id = next(
        p.function_call.id for e in session.events for p in (e.content.parts if e.content else []) or []
        if p.function_call and AGENTS_STARTING_SENTINEL in str(p.function_call.args)
    )
    ws.ensure_agents_background(sid, OWNER, sentinel_id)
    await wait_agents(sid)
    assert (await load_run(sid)).status == RunStatus.SPEC_READY

    assert saved_hld(fake_storage) == [CLEAN]
    assert hld.calls == 3  # the recorded first output is replayed; only the rerun runs again
    assert models["ui_design"].calls == 1


CLINIC_LLD = (
    "# Low-Level Design\n## Data Design\n"
    "```mermaid\nerDiagram\n  PATIENT ||--o{ APPOINTMENT : books\n"
    "  APPOINTMENT {\n    uuid id PK\n    date slot_date\n    string status\n  }\n```\n\n"
    "| Field | Type | Notes |\n|---|---|---|\n| id | uuid | primary key |\n"
    "| slot_date | date | the booked day |\n| status | string | booked, cancelled |\n"
)


@requires_gemini
async def test_regenerated_lld_keeps_valid_syntax():
    payload = {
        **agent_input("Clinic appointment booking: patients book and cancel appointments.", []),
        "feedback_context": "User Feedback:\nAdd a cancellation reason field",
        "feedback_instruction": orch.CHANGE_ROUND_INSTRUCTION,
    }
    text = orch._with_existing_document(json.dumps(payload, indent=2), CLINIC_LLD)
    lld = await run_agent(AGENT_REGISTRY["lld"], text, {"specification_output": "", "hld_output": ""})
    assert syntax_problems(lld) == []
