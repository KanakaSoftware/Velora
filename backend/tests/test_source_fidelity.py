"""Source requirement fidelity tests: the user's own request and answers reach every agent and the judge."""
import json
import re

import pytest
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types
from structlog.testing import capture_logs

from app.core.constants import APP_NAME, MAX_JUDGE_RETRIES
from app.core.parsing import parse_agent_output
from app.db.models import RunStatus
from app.judge.judge import judge_agent
from app.judge.schemas import JudgeVerdict
from app.orchestrator import orchestrator as orch
from app.orchestrator.planner import AGENT_REGISTRY
from app.services import workflow_service as ws
from tests.support import DONE, JUDGE_PASS, fake_models, intent, question, requires_db, requires_gemini, text_pdf
from tests.test_projects_runs_chat import OWNER, good_repo, load_run, make_run, send, wait_agents
from tests.test_reply_handling import inputs

DB = question("Which database?", "Postgres", topic="database")
AUTH = question("Which auth?", "JWT", topic="auth")
REPO_URL = "https://example.com/fixed.git"
USER_WORDS = {"source_request", "saved_answers", "source_note"}
CODE_AGENTS = {"specification", "hld", "lld", "infra"}


def judge_fail(agent: str, reason: str) -> str:
    return json.dumps({
        "verdict": "fail", "results": [{"agent": agent, "status": "fail", "reason": reason}], "new_assumptions": [],
    })


async def state(sid: str) -> dict:
    """The run's ADK session state."""
    session = await ws.get_runner().session_service.get_session(app_name=APP_NAME, user_id=OWNER, session_id=sid)
    return session.state


def instruction(request) -> str:
    return str(request.config.system_instruction or "")


# ── storing the user's words ──────────────────────────────────────────────────

@requires_db
async def test_first_round_stores_the_source_request_without_the_code(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE])
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build it", files=[("files", ("spec.pdf", text_pdf("Opening hours"), "application/pdf"))])
    await wait_agents(sid)

    saved = await state(sid)
    assert saved["source_request"] == inputs(models["requirements_builder"])[0]["original_request"]
    assert "UPLOADED DOCUMENT CONTENT:\nExtracted document text" in saved["source_request"]
    assert saved["codebase_content"] == ""

    monkeypatch.setattr(ws, "fetch_repo_content", good_repo)
    models = fake_models(monkeypatch, [DONE, DONE])
    sid = (await make_run(api))["run_id"]
    frd = ("frd.md", b"FR-1: the booking form has name, phone, date and slot.", "text/markdown")
    await send(api, sid, message="Add reminders", files=[("files", frd)], repo_url=REPO_URL)
    await wait_agents(sid)

    first = await state(sid)
    assert first["codebase_content"] == ws.repo_section(await good_repo())
    assert "EXISTING CODEBASE CONTENT" in inputs(models["requirements_builder"])[0]["original_request"]
    source = first["source_request"]
    assert "EXISTING CODEBASE CONTENT" not in source and "print(1)" not in source
    assert "UPLOADED DOCUMENT CONTENT" in source and "name, phone, date and slot" in source
    assert "USER MESSAGE: Add reminders" in source

    await send(api, sid, feedback="Make the reminders hourly")
    await wait_agents(sid)
    after = await state(sid)
    assert (await load_run(sid)).current_stage_no == 2
    assert after["source_request"] == first["source_request"]
    assert after["codebase_content"] == first["codebase_content"]


@requires_db
async def test_saved_answers_follow_corrections_and_feedback(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DB, AUTH, DONE, DONE], intents=[
        intent("MySQL", new_info=[{"topic": "export", "value": "CSV export"}]),
        intent("JWT", corrections=[{"topic": "database", "new_value": "Postgres"}]),
        intent(corrections=[{"topic": "auth", "new_value": "SSO"}]),
    ])
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a clinic app")
    await send(api, sid, answer="MySQL. Users can also export to CSV.")
    await send(api, sid, answer="JWT. Actually make the database Postgres.")
    await wait_agents(sid)

    expected = [
        {"topic": "database", "question": "Which database?", "answer": "Postgres", "status": "answered",
         "added_by_user": False},
        {"topic": "export", "question": "", "answer": "CSV export", "status": "answered", "added_by_user": True},
        {"topic": "auth", "question": "Which auth?", "answer": "JWT", "status": "answered", "added_by_user": False},
    ]
    assert json.loads((await state(sid))["saved_answers"]) == expected
    assert "context only" in orch.SOURCE_NOTE

    await send(api, sid, feedback="Use SSO instead of JWT")
    await wait_agents(sid)
    expected[2]["answer"] = "SSO"
    assert json.loads((await state(sid))["saved_answers"]) == expected
    assert inputs(models["hld"])[-1]["saved_answers"] == expected


# ── every agent and the judge get them ────────────────────────────────────────

@requires_db
async def test_every_agent_and_the_judge_get_the_users_words_and_only_four_get_the_code(
    api, monkeypatch, fake_storage
):
    monkeypatch.setattr(ws, "fetch_repo_content", good_repo)
    models = fake_models(
        monkeypatch, [DB, DONE, DONE], intents=[intent("Postgres"), intent(doc_edit=True)], plan=list(AGENT_REGISTRY)
    )
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a clinic app", repo_url=REPO_URL)
    await send(api, sid, answer="Postgres")
    await wait_agents(sid)

    saved = await state(sid)
    words = {
        "source_request": saved["source_request"],
        "saved_answers": json.loads(saved["saved_answers"]),
        "source_note": orch.SOURCE_NOTE,
    }
    for name in AGENT_REGISTRY:
        request = models[name].requests[0]
        agent_input = inputs(models[name])[0]
        assert {k: agent_input[k] for k in USER_WORDS} == words, name
        assert "print(1)" not in json.dumps(agent_input), name
        assert ("print(1)" in instruction(request)) == (name in CODE_AGENTS), name
    assert inputs(models["project_management"])[0]["delivery"]

    judged = inputs(models["judge"])
    assert len(judged) == len(AGENT_REGISTRY)
    for payload in judged:
        assert {k: payload[k] for k in USER_WORDS} == words
        assert "print(1)" not in json.dumps(payload) and "print(1)" not in instruction(models["judge"].requests[0])

    # A feedback round sends them next to the existing document.
    await send(api, sid, feedback="Add SMS reminders")
    await wait_agents(sid)
    feedback_input = inputs(models["hld"])[-1]
    assert feedback_input["existing_document"] == "# hld document"
    assert {k: feedback_input[k] for k in USER_WORDS} == words


@requires_db
async def test_change_round_asks_agents_to_report_removals(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE, DONE])
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a clinic app")
    await wait_agents(sid)
    await send(api, sid, feedback="Also offer video consultations")
    await wait_agents(sid)

    instruction = inputs(models["hld"])[-1]["feedback_instruction"]
    for phrase in ("no longer fit", "`Assumption:` line", "one-time notices"):
        assert phrase in instruction, phrase


def test_runs_from_before_have_no_users_words():
    assert orch._user_words({}) == {}
    assert orch._user_words({"source_request": "", "saved_answers": "[]"}) == {}
    assert set(orch._user_words({"source_request": "Build it"})) == USER_WORDS
    assert set(orch._user_words({"saved_answers": json.dumps([{"topic": "t"}])})) == USER_WORDS


@requires_db
async def test_exhausted_judge_retries_log_one_warning(api, monkeypatch, fake_storage):
    for judge_replies, warned in [([judge_fail("hld", "drops the phone field")], True),
                                  ([judge_fail("hld", "drops the phone field"), JUDGE_PASS], False)]:
        models = fake_models(monkeypatch, [DONE])
        models["judge"].replies = judge_replies
        sid = (await make_run(api))["run_id"]
        with capture_logs() as logs:
            await send(api, sid, message="Build a clinic app")
            await wait_agents(sid)

        warnings = [e for e in logs if e["event"] == "orchestrator.stage_judge.retries_exhausted"]
        assert (await load_run(sid)).status == RunStatus.SPEC_READY
        if warned:
            assert len(warnings) == 1
            assert (warnings[0]["agent"], warnings[0]["reason"]) == ("hld", "drops the phone field")
            assert warnings[0]["attempts"] == MAX_JUDGE_RETRIES + 1
            assert models["hld"].calls == MAX_JUDGE_RETRIES + 1
        else:
            assert warnings == []
        rerun = inputs(models["hld"])[1]
        assert rerun["feedback_context"] == "drops the phone field"
        assert USER_WORDS <= set(rerun)


# ── prompts ───────────────────────────────────────────────────────────────────

def test_prompts():
    for name in ("lld", "hld"):
        text = AGENT_REGISTRY[name].instruction
        assert "[PASTE" not in text and "Paste any" not in text, name
    assert "{specification_output?}" in AGENT_REGISTRY["lld"].instruction
    for name, agent in AGENT_REGISTRY.items():
        assert ("{codebase_content?}" in agent.instruction) == (name in CODE_AGENTS), name

    builder = orch._prompt["requirements_builder"]["system_prompt"]
    assert "never be able to tell" not in builder
    assert "requires `hld_output` and `specification_output`" in builder

    judge = judge_agent.instruction
    assert all(f"`{key}`" in judge for key in USER_WORDS)
    assert "Leaving something out is not a contradiction." in judge


# ── with Gemini ───────────────────────────────────────────────────────────────

DOMAINS = {
    "clinic": {
        "request": (
            "FRD — Clinic appointment booking\n"
            "FR-1 Patients book an appointment. The booking form has four fields: patient name, "
            "phone number, preferred date, time slot.\n"
            "FR-2 Patients log in with their national ID number.\n"
            "FR-3 Receptionists see the daily appointment list.\n"
            "FR-4 Monthly no-show reporting for clinic managers.\n"
            "BR-1 A patient cannot hold two appointments on the same day.\n"
            "NFR-1 The booking page loads in under 2 seconds."
        ),
        "fields": ["patient name", "phone", "preferred date", "time slot"],
        "dropped": ("FR-4 reporting", "reporting"),
        "changed": ("FR-2 login", "Patients log in with email and password, not the national ID.", "email"),
        "added": ("export", "Receptionists can export the daily list to CSV.", "csv"),
    },
    "library": {
        "request": (
            "FRD — Library book lending\n"
            "FR-1 Members borrow a book. The loan record has four fields: member card number, "
            "book ISBN, loan date, due date.\n"
            "FR-2 Members log in with their member card number.\n"
            "FR-3 Librarians see overdue loans.\n"
            "FR-4 Fines are paid online by card.\n"
            "BR-1 A member cannot borrow more than five books at once.\n"
            "NFR-1 Search returns results in under 1 second."
        ),
        "fields": ["card number", "isbn", "loan date", "due date"],
        "dropped": ("FR-4 online fine payment", "fine"),
        "changed": ("FR-2 login", "Members log in with email and password, not the card number.", "email"),
        "added": ("waitlist", "Members can join a waitlist for a book that is on loan.", "waitlist"),
    },
}


def answer(topic: str, text: str, status: str = "answered", question_text: str = "") -> dict:
    return {"topic": topic, "question": question_text, "answer": text, "status": status,
            "added_by_user": not question_text}


def agent_input(request: str, answers: list[dict], goal: str = "Build the product in the request.") -> dict:
    return {
        "goal": goal, "constraints": "", "context": "", "execution_plan": [],
        "source_request": request, "saved_answers": answers, "source_note": orch.SOURCE_NOTE,
    }


async def run_agent(agent, payload: dict | str, session_state: dict | None = None) -> str:
    """One real model call to `agent` with `payload` (JSON, or text as is) as the user message; returns its final text."""
    service = InMemorySessionService()
    session = await service.create_session(app_name=APP_NAME, user_id="test", state=session_state or {})
    runner = Runner(agent=agent, app_name=APP_NAME, session_service=service)
    text = payload if isinstance(payload, str) else json.dumps(payload)
    content = genai_types.Content(role="user", parts=[genai_types.Part(text=text)])
    parts: list[str] = []
    async for event in runner.run_async(user_id="test", session_id=session.id, new_message=content):
        if event.is_final_response() and event.content:
            parts.extend(p.text for p in event.content.parts or [] if p.text)
    return "\n".join(parts)


async def spec_and_lld(request: str, answers: list[dict]) -> tuple[str, str]:
    """The specification, then an LLD that reads it."""
    spec = await run_agent(AGENT_REGISTRY["specification"], agent_input(request, answers))
    lld = await run_agent(AGENT_REGISTRY["lld"], agent_input(request, answers), {"specification_output": spec})
    return spec.lower(), lld.lower()


def out_of_scope_section(spec: str) -> str:
    match = re.search(r"out of scope(.*?)(\n## |\Z)", spec, re.S)
    return match.group(1) if match else ""


def endpoints(lld: str) -> str:
    return "\n".join(line for line in lld.splitlines() if re.match(r"\s*#+ .*`(get|post|put|patch|delete) ", line))


async def judge(request: str, answers: list[dict], summary: str, output: str, agent: str = "specification") -> str:
    payload = {
        "requirements": {"goal": "Build the product in the request.", "constraints": summary, "context": "",
                         "execution_plan": []},
        "project_context": {"assumptions": []},
        "stage_outputs": {agent: output},
        **agent_input(request, answers),
    }
    for key in ("goal", "constraints", "context", "execution_plan"):
        payload.pop(key)
    verdict = parse_agent_output(await run_agent(judge_agent, payload), JudgeVerdict)
    return next(r.status for r in verdict.results if r.agent == agent)


@requires_gemini
@pytest.mark.parametrize("domain", DOMAINS)
async def test_fields_reach_the_spec_and_lld(domain):
    case = DOMAINS[domain]
    spec, lld = await spec_and_lld(case["request"], [])
    for field_name in case["fields"]:
        assert field_name in spec, field_name
        assert field_name.replace(" ", "_") in lld or field_name in lld, field_name


@requires_gemini
@pytest.mark.parametrize("domain", DOMAINS)
async def test_answers_drop_change_and_add_requirements(domain):
    case = DOMAINS[domain]
    dropped_topic, dropped_word = case["dropped"]
    changed_topic, changed_text, changed_word = case["changed"]
    added_topic, added_text, added_word = case["added"]
    answers = [
        answer(dropped_topic, "", "out_of_scope", f"Is {dropped_topic} needed in the first release?"),
        answer(changed_topic, changed_text, question_text="How do users log in?"),
        answer(added_topic, added_text),
    ]
    spec, lld = await spec_and_lld(case["request"], answers)

    assert dropped_word in out_of_scope_section(spec)
    assert dropped_word not in endpoints(lld)
    assert changed_word in spec and changed_word in lld
    assert added_word in spec


@requires_gemini
async def test_a_rejected_option_is_not_stated():
    request = DOMAINS["clinic"]["request"]
    answers = [answer("reminders", "no", question_text=(
        "Should appointment reminders go out by SMS or by email? I'd go with SMS."
    ))]
    spec, _ = await spec_and_lld(request, answers)
    assert "sms" not in spec


@requires_gemini
async def test_technical_answers_stay_out_of_the_spec_and_reach_infra():
    request = "Build a to-do app"
    answers = [
        answer("ci_cd", "GitHub Actions", question_text="Which CI/CD tool? I'd go with GitHub Actions."),
        answer("environments", "dev, staging and prod", question_text="Which environments?"),
        answer("cloud", "AWS", question_text="Which cloud provider?"),
    ]
    spec = await run_agent(AGENT_REGISTRY["specification"], agent_input(request, answers))
    infra = await run_agent(AGENT_REGISTRY["infra"], agent_input(request, answers), {"specification_output": spec})
    assert "github actions" not in spec.lower()
    assert "github actions" in infra.lower() and "staging" in infra.lower()


TYPES_SPEC = (
    "# Technical Specifications\n## 5. Functional Requirements\n"
    "FR-001: Patients book an appointment. Appointment types: in-person, phone.\n"
    "FR-002: Receptionists see the daily appointment list.\n"
)


async def change_round(feedback: str) -> str:
    """The specification agent's regenerated document after `feedback`, as a change round sends it."""
    payload = {
        **agent_input("Clinic appointment booking. Appointment types: in-person, phone.", []),
        "feedback_context": f"User Feedback:\n{feedback}",
        "feedback_instruction": orch.CHANGE_ROUND_INSTRUCTION,
    }
    text = orch._with_existing_document(json.dumps(payload, indent=2), TYPES_SPEC)
    return (await run_agent(AGENT_REGISTRY["specification"], text)).lower()


@requires_gemini
async def test_an_added_value_keeps_the_others():
    spec = await change_round("Also offer video consultations")
    assert "in-person" in spec and "phone" in spec and "video" in spec


@requires_gemini
async def test_a_replaced_value_is_gone():
    spec = await change_round("Replace phone appointments with video")
    body = "\n".join(line for line in spec.splitlines() if "assumption:" not in line)  # notices may name it
    assert "video" in body
    assert "phone" not in body.replace("phone number", "")


@requires_gemini
async def test_judge_follows_the_users_words():
    request = DOMAINS["clinic"]["request"] + "\nFR-5 Appointment reminders are sent by email."
    follows_email = "# Technical Specifications\n## 5. Functional Requirements\nFR-005: reminders are sent by email."

    # The summary says SMS; the document follows the source request.
    assert await judge(request, [], "Reminders are sent by SMS.", follows_email) == "pass"

    # A saved answer changes it to SMS; the document still follows the source request.
    changed = [answer("reminders", "Send reminders by SMS, not email.", question_text="How are reminders sent?")]
    assert await judge(request, changed, "", follows_email) == "fail"

    # Leaving a source requirement out is not a contradiction.
    assert await judge(request, [], "", "# Technical Specifications\n## 5. Functional Requirements\n"
                                        "FR-001: patients book an appointment.") == "pass"
