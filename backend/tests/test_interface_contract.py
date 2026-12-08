"""Interface contract tests: only the LLD defines endpoints, and the judge checks each document against what its agent read."""
import json
import re
from types import SimpleNamespace

import pytest

from app.core.parsing import parse_agent_output
from app.judge.judge import judge_agent
from app.judge.schemas import JudgeVerdict
from app.orchestrator import orchestrator as orch
from app.orchestrator import planner
from app.orchestrator.planner import AGENT_REGISTRY, upstream_agents
from tests.support import DONE, JUDGE_PASS, fake_models, requires_db, requires_gemini
from tests.test_projects_runs_chat import make_run, send, wait_agents
from tests.test_reply_handling import inputs
from tests.test_requirements_builder_context import build, entry
from tests.test_source_fidelity import USER_WORDS, agent_input, answer, judge_fail, run_agent

UPSTREAM = {
    "specification": [],
    "hld": ["specification"],
    "lld": ["specification", "hld"],
    "infra": ["specification", "hld", "lld"],
    "project_management": ["specification", "lld"],
    "ui_design": ["specification", "lld"],
    "design_patterns": ["hld", "lld"],
    "backend_testing": ["specification", "lld"],
    "frontend_testing": ["specification", "lld"],
    "e2e_testing": ["specification", "lld"],
}
READS_LLD = {
    "design_patterns", "backend_testing", "frontend_testing", "e2e_testing", "project_management", "ui_design", "infra",
}
RUNS_AFTER_LLD = ("project_management", "ui_design", "infra")
BASE_PAYLOAD = {"requirements", "project_context", "stage_outputs"} | USER_WORDS
ENDPOINT = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\s+(/[\w/{}:.-]*)")
STATUS_CODE = re.compile(r"\b[1-5]\d\d\b")


def flat(text: str) -> str:
    """Text with every run of whitespace collapsed to one space."""
    return " ".join(text.split())


def judge_payload(models, agent: str) -> dict:
    """The first judge payload for `agent`."""
    return next(p for p in inputs(models["judge"]) if agent in p["stage_outputs"])


def staged(models, *stages: list[str]) -> None:
    """Make the fake requirements builder return these stages."""
    plan = [{"parallel": stage} for stage in stages]
    models["requirements_builder"].replies = [json.dumps({"goal": "g", "execution_plan": plan})]


# ── upstream documents ────────────────────────────────────────────────────────

def test_upstream_agents_follow_the_placeholders():
    assert {name: upstream_agents(name) for name in AGENT_REGISTRY} == UPSTREAM


def test_upstream_agents_ignore_other_placeholders_and_repeats(monkeypatch):
    fake = SimpleNamespace(instruction="{codebase_content?} {_doc_content?} {lld_output?} then {lld_output?}")
    monkeypatch.setitem(planner.AGENT_REGISTRY, "fake", fake)
    assert upstream_agents("fake") == ["lld"]


# ── prompts ───────────────────────────────────────────────────────────────────

def test_which_agents_read_the_lld():
    assert {name for name, agent in AGENT_REGISTRY.items() if "{lld_output?}" in agent.instruction} == READS_LLD


def test_pm_example_names_no_codes():
    assert "201/400/409" not in AGENT_REGISTRY["project_management"].instruction


def test_hld_defines_no_endpoints_and_lld_owns_them():
    hld = flat(AGENT_REGISTRY["hld"].instruction)
    assert "never by its method or path" in hld and "Do not list endpoints" not in hld
    lld = flat(AGENT_REGISTRY["lld"].instruction)
    assert "## 5. API Design This section is the only place in the document set where endpoints are defined" in lld


def test_hld_and_lld_number_their_own_adrs():
    hld, lld = AGENT_REGISTRY["hld"].instruction, AGENT_REGISTRY["lld"].instruction
    assert "### HLD-ADR-[N]" in hld and "Number from HLD-ADR-1" in hld
    assert "### LLD-ADR-[N]" in lld and "Number from LLD-ADR-1" in lld
    assert "### ADR-[N]" not in hld and "### ADR-[N]" not in lld


def test_builder_runs_contract_users_after_the_lld():
    builder = orch._prompt["requirements_builder"]["system_prompt"]
    for name in RUNS_AFTER_LLD:
        line = next(line for line in builder.splitlines() if line.startswith(f"- `{name}` ") and "requires" in line)
        assert line.endswith("; optionally uses `lld_output`"), name
    assert "Never pull an agent in only to provide an optional output." in flat(builder)
    assert "including optional outputs whose agents are in scope, have already been scheduled." in flat(builder)
    assert "requires `hld_output` and `specification_output`\n" in builder


def test_judge_prompt_reads_upstream_documents():
    judge = flat(judge_agent.instruction)
    assert "- `upstream_documents` (may be absent)" in judge
    assert "- a concrete value in `upstream_documents`" in judge
    assert ("Precedence, highest first: `saved_answers`, then `source_request`, then `requirements`, "
            "then `upstream_documents`, then `project_context.assumptions`.") in judge
    assert "When an output contradicts an upstream document, the output is the one that changes" in judge
    assert "disagree with each other on a value, an output that follows either one is not a contradiction." in judge


# ── judge payload ─────────────────────────────────────────────────────────────

@requires_db
async def test_judge_gets_the_upstream_documents_in_state(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE], plan=["specification", "hld", "lld", "infra", "project_management"])
    staged(models, ["specification"], ["hld"], ["lld"], ["infra", "project_management"])
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a library app")
    await wait_agents(sid)

    assert judge_payload(models, "infra")["upstream_documents"] == {
        "specification": "# specification document", "hld": "# hld document", "lld": "# lld document",
    }
    assert judge_payload(models, "project_management")["upstream_documents"] == {
        "specification": "# specification document", "lld": "# lld document",
    }
    assert set(judge_payload(models, "specification")) == BASE_PAYLOAD


@requires_db
async def test_judge_leaves_out_documents_not_in_state(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE], plan=["hld", "lld"])
    staged(models, ["hld"], ["lld"])
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a library app")
    await wait_agents(sid)

    assert set(judge_payload(models, "hld")) == BASE_PAYLOAD
    assert judge_payload(models, "lld")["upstream_documents"] == {"hld": "# hld document"}


@requires_db
async def test_judge_gets_the_rerun_upstream_document(api, monkeypatch, fake_storage):
    models = fake_models(monkeypatch, [DONE], plan=["hld", "lld", "infra"])
    staged(models, ["hld"], ["lld"], ["infra"])
    models["lld"].replies = ["# lld first", "# lld rerun"]
    models["judge"].replies = [JUDGE_PASS, judge_fail("lld", "renew returns 200, spec says 409"), JUDGE_PASS]
    sid = (await make_run(api))["run_id"]
    await send(api, sid, message="Build a library app")
    await wait_agents(sid)

    assert [p["stage_outputs"]["lld"] for p in inputs(models["judge"]) if "lld" in p["stage_outputs"]] == [
        "# lld first", "# lld rerun",
    ]
    assert judge_payload(models, "infra")["upstream_documents"]["lld"] == "# lld rerun"


# ── with Gemini ───────────────────────────────────────────────────────────────

DOMAINS = {
    "library": {
        "request": (
            "Build a library lending app. Members borrow and renew books; librarians see overdue loans. "
            "Members log in with email and password."
        ),
        "spec": (
            "# Technical Specifications: Library Lending\n"
            "## 5. Functional Requirements\n"
            "FR-001: A member borrows a book that is available.\n"
            "FR-002: A member renews a loan once; a second renewal is rejected.\n"
            "FR-003: A librarian lists overdue loans.\n"
            "FR-004: Members log in with email and password.\n"
        ),
        "lld": (
            "# Low-Level Design: Library Lending\n"
            "## 5. API Design\n"
            "### 5.1 API Style & Conventions\nREST, JSON, versioned under `/api/v1`.\n"
            "### 5.2 Endpoint / Operation Definitions\n"
            "#### `POST /api/v1/loans`\n- Purpose: borrow a book.\n- Response: 201 Created.\n"
            "- Errors: 409 when the book is already on loan.\n"
            "#### `POST /api/v1/loans/{id}/renew`\n- Purpose: renew a loan.\n- Response: 200 OK.\n"
            "- Errors: 409 when the loan was already renewed once.\n"
            "#### `GET /api/v1/loans/overdue`\n- Purpose: list overdue loans (librarian only).\n- Response: 200 OK.\n"
            "#### `POST /api/v1/auth/login`\n- Purpose: log in.\n- Response: 200 OK.\n"
            "- Errors: 401 on wrong credentials; 429 after 5 failed attempts in 15 minutes per IP.\n"
        ),
        "wrong_code": (
            "# Implementation Plan\n## WBS\n- T-04: Implement `POST /api/v1/loans/{id}/renew`; a second renewal "
            "returns 200 with the loan unchanged (no-op).\n",
            "409",
        ),
        "wrong_path": (
            "# UI Design\n## UX Flows\n1. The loan page's Renew button calls `POST /loans/{id}/renew` and shows "
            "the new due date.\n"
        ),
    },
    "clinic": {
        "request": (
            "Build a clinic appointment app. Patients book and cancel appointments; receptionists see the "
            "day's list. Patients log in with email and password."
        ),
        "spec": (
            "# Technical Specifications: Clinic Appointments\n"
            "## 5. Functional Requirements\n"
            "FR-001: A patient books a free time slot.\n"
            "FR-002: A patient cancels an appointment up to 24 hours before it starts.\n"
            "FR-003: A receptionist lists the day's appointments.\n"
            "FR-004: Patients log in with email and password.\n"
        ),
        "lld": (
            "# Low-Level Design: Clinic Appointments\n"
            "## 5. API Design\n"
            "### 5.1 API Style & Conventions\nREST, JSON, versioned under `/api/v2`.\n"
            "### 5.2 Endpoint / Operation Definitions\n"
            "#### `POST /api/v2/appointments`\n- Purpose: book a slot.\n- Response: 201 Created.\n"
            "- Errors: 409 when the slot is taken.\n"
            "#### `DELETE /api/v2/appointments/{id}`\n- Purpose: cancel.\n- Response: 204 No Content.\n"
            "- Errors: 422 when less than 24 hours remain.\n"
            "#### `GET /api/v2/appointments/today`\n- Purpose: the day's list (receptionist only).\n"
            "- Response: 200 OK.\n"
            "#### `POST /api/v2/auth/login`\n- Purpose: log in.\n- Response: 200 OK.\n"
            "- Errors: 401 on wrong credentials; 429 after 5 failed attempts in 15 minutes per IP.\n"
        ),
        "wrong_code": (
            "# Implementation Plan\n## WBS\n- T-07: Implement `DELETE /api/v2/appointments/{id}`; cancelling with "
            "less than 24 hours left returns 400 Bad Request.\n",
            "422",
        ),
        "wrong_path": (
            "# UI Design\n## UX Flows\n1. The Cancel button on an appointment calls "
            "`DELETE /appointments/{id}` and removes it from the list.\n"
        ),
    },
}
LIBRARY = DOMAINS["library"]
INFRA_WRONG_WINDOW = (
    "# Infrastructure\n## Security Controls\n- Login rate limit: Cloud Armor blocks an IP after 5 failed "
    "`POST /api/v1/auth/login` attempts in 60 minutes.\n"
)
INFRA_FOLLOWS_LLD = (
    "# Infrastructure\n## Security Controls\n- Login rate limit: Cloud Armor blocks an IP after 5 failed "
    "`POST /api/v1/auth/login` attempts in 15 minutes.\n"
)
HLD_OTHER_WINDOW = (
    "# High-Level Design: Library Lending\n## 6.4 Security\n- Login rate limiting at the API gateway: "
    "5 failed attempts per IP in 30 minutes.\n"
)


async def judge_status(
    agent: str, output: str, upstream: dict, case: dict = LIBRARY, constraints: str = "", answers: list | None = None,
) -> tuple[str, str]:
    """One real judge call on `output` with `upstream` documents; returns the agent's status and reason."""
    payload = {
        "requirements": {"goal": "Build the product in the request.", "constraints": constraints, "context": "",
                         "execution_plan": []},
        "project_context": {"assumptions": []},
        "stage_outputs": {agent: output},
        "upstream_documents": upstream,
        **agent_input(case["request"], answers or []),
    }
    for key in ("goal", "constraints", "context", "execution_plan"):
        payload.pop(key)
    verdict = parse_agent_output(await run_agent(judge_agent, payload), JudgeVerdict)
    result = next(r for r in verdict.results if r.agent == agent)
    return result.status, result.reason or ""


def stage_of(plan, name: str) -> int:
    return next(i for i, stage in enumerate(plan) if name in stage.parallel)


@requires_gemini
async def test_builder_puts_contract_users_after_the_lld():
    req = await build(LIBRARY["request"], [entry("scope", "Which documents should I generate?", "all")])
    lld = stage_of(req.execution_plan, "lld")
    for name in RUNS_AFTER_LLD:
        assert stage_of(req.execution_plan, name) > lld, name


@requires_gemini
async def test_builder_does_not_add_the_lld_for_a_project_plan():
    req = await build(LIBRARY["request"], [entry("scope", "Which documents should I generate?", "just the project plan")])
    agents = {a for stage in req.execution_plan for a in stage.parallel}
    assert "project_management" in agents and "lld" not in agents


@requires_gemini
@pytest.mark.parametrize("domain", DOMAINS)
async def test_hld_defines_no_endpoints(domain):
    case = DOMAINS[domain]
    hld = await run_agent(AGENT_REGISTRY["hld"], agent_input(case["request"], []), {"specification_output": case["spec"]})
    assert not ENDPOINT.findall(hld)
    assert "rest" in hld.lower() and "version" in hld.lower()


@requires_gemini
@pytest.mark.parametrize("domain", DOMAINS)
async def test_judge_fails_a_different_error_code(domain):
    case = DOMAINS[domain]
    output, code = case["wrong_code"]
    status, reason = await judge_status("project_management", output, {"lld": case["lld"]}, case)
    assert status == "fail"
    assert "lld" in reason.lower() and code in reason


@requires_gemini
@pytest.mark.parametrize("domain", DOMAINS)
async def test_judge_fails_a_different_path(domain):
    case = DOMAINS[domain]
    status, _ = await judge_status("ui_design", case["wrong_path"], {"lld": case["lld"]}, case)
    assert status == "fail"


@requires_gemini
async def test_judge_fails_a_different_rate_limit_window():
    status, _ = await judge_status("infra", INFRA_WRONG_WINDOW, {"lld": LIBRARY["lld"]})
    assert status == "fail"


@requires_gemini
async def test_judge_passes_an_output_that_follows_a_saved_answer():
    answers = [answer("renewal", "A second renewal is a no-op that returns 200.",
                      question_text="What happens when a member renews a loan twice?")]
    status, _ = await judge_status("project_management", LIBRARY["wrong_code"][0], {"lld": LIBRARY["lld"]},
                                   answers=answers)
    assert status == "pass"


@requires_gemini
async def test_judge_passes_an_output_that_leaves_endpoints_out():
    output = "# Implementation Plan\n## WBS\n- T-01: Implement `POST /api/v1/loans` returning 201 Created.\n"
    status, _ = await judge_status("project_management", output, {"lld": LIBRARY["lld"]})
    assert status == "pass"


@requires_gemini
async def test_judge_passes_an_output_that_follows_requirements_over_the_lld():
    status, _ = await judge_status("project_management", LIBRARY["wrong_code"][0], {"lld": LIBRARY["lld"]},
                                   constraints="Renewing a loan a second time is a no-op that returns 200.")
    assert status == "pass"


@requires_gemini
async def test_judge_passes_infra_following_the_lld_when_the_hld_differs():
    status, _ = await judge_status("infra", INFRA_FOLLOWS_LLD, {"hld": HLD_OTHER_WINDOW, "lld": LIBRARY["lld"]})
    assert status == "pass"


@requires_gemini
async def test_pm_takes_endpoints_and_codes_from_the_lld():
    lld = LIBRARY["lld"]
    pm = await run_agent(
        AGENT_REGISTRY["project_management"],
        agent_input(LIBRARY["request"], []),
        {"specification_output": LIBRARY["spec"], "lld_output": lld},
    )
    lld_codes = set(STATUS_CODE.findall(lld))
    for line in pm.splitlines():
        if "assumption" in line.lower():
            continue
        for method, path in ENDPOINT.findall(line):
            assert f"{method} {path.rstrip('.')}" in lld, line
            assert set(STATUS_CODE.findall(line)) <= lld_codes, line


@requires_gemini
async def test_generated_adr_headings_carry_their_document_prefix():
    from tests.test_diagram_rules import DOMAINS as DIAGRAM_DOMAINS, generated

    domain = next(iter(DIAGRAM_DOMAINS))
    for agent, prefix in (("hld", "HLD"), ("lld", "LLD")):
        headings = re.findall(r"^###\s+\S*ADR-.*$", await generated(agent, domain), re.M)
        assert headings, agent
        assert all(re.match(rf"^### {prefix}-ADR-\d+:", h) for h in headings), headings
