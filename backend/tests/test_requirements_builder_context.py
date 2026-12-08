"""Requirements builder tests: an answer's question is context, only the answer is the user's decision."""
import re

from app.core.parsing import parse_agent_output
from app.orchestrator import orchestrator as orch
from app.orchestrator.planner import AGENT_REGISTRY
from app.orchestrator.schemas import Requirements
from tests.support import requires_gemini
from tests.test_source_fidelity import agent_input, run_agent

PROMPT = orch.requirements_builder_agent.instruction
FILLING_GAPS = [
    "- The interview may have stopped before every topic was covered. Never treat that as blocking.",
    "- For any decision the answers do not cover, infer it yourself: read `original_request` closely, then apply "
    "current industry best practices for this kind of project and scale. Pick one concrete choice, never a list "
    "of options.",
    "- Write every inferred decision into `constraints` or `context`, starting with `Assumption:`. These are not "
    "user requirements.",
    "- Do not add features, workflows or permissions that neither `original_request` nor `answers` mention. "
    "Infer only how to build what was asked.",
    '- NEVER write placeholder values such as "TBD", "unknown", "to be decided", or "not specified" anywhere in '
    "the output.",
]
SOURCE_NOTE_PHRASES = [
    "start with 'Assumption:' were inferred, not stated by the user",
    "present them as assumptions, not as user requirements",
    "status 'assumption_confirmed' is a value the user approved",
]
POSTGRES = re.compile(r"\bpostgres", re.I)
NEW_RULE_START = "- For `answered` and `assumption_confirmed` entries"
UNCHANGED = [
    '- `question` = "": a requirement the user added; use it as stated.',
    '- Search answers for a scope answer: a question containing "all guideline documents" or "which documents" '
    'or "specific ones", whose answer names specific documents or says "all".',
    "- `status` = `out_of_scope`: the user left this topic out for now. Do **not** infer anything for it.",
]
REJECTS = re.compile(r"\b(no|not|without|only|none|never)\b", re.I)
LIST_MARKER = re.compile(r"^[\s\-*•\d)]+")
TESTING_AGENTS = {"backend_testing", "frontend_testing", "e2e_testing"}

RECIPES = "Build a recipe sharing app where home cooks post recipes and others save them."
LENDING = "Build a tool-lending app for a neighbourhood: members request tools and return them."
GARDEN = "Build an app for a community garden: members book plots and log what they plant."
COMBINED_QUESTION = "Should we include audit logging, data export and bulk import?"


def entry(topic: str, question: str, answer: str, status: str = "answered") -> dict:
    """One saved answer as the builder receives it."""
    return {"topic": topic, "question": question, "answer": answer, "status": status}


async def build(request: str, answers: list[dict]) -> Requirements:
    """One real requirements_builder call."""
    text = await run_agent(orch.requirements_builder_agent, {"original_request": request, "answers": answers})
    return parse_agent_output(text, Requirements)


def sentences(req: Requirements) -> list[str]:
    """goal, constraints and context split on full stops and line breaks, list markers stripped."""
    text = "\n".join([req.goal, req.constraints, req.context])
    parts = (LIST_MARKER.sub("", s).strip() for s in re.split(r"[.\n]", text))
    return [s for s in parts if s]


def mentioning(req: Requirements, term: str) -> list[str]:
    """Sentences that contain `term` as whole words (plural and verb endings allowed)."""
    pattern = re.compile(rf"\b{re.escape(term)}(s|ed|ing)?\b", re.I)
    return [s for s in sentences(req) if pattern.search(s)]


def rejects(sentence: str) -> bool:
    """Whether the sentence negates or limits what it mentions, or lists it as out of scope."""
    return bool(REJECTS.search(sentence)) or sentence.lower().startswith("out of scope")


def is_assumption(sentence: str) -> bool:
    """Whether the sentence is labelled as the builder's own inference."""
    return sentence.lower().startswith("assumption:")


def plan_agents(req: Requirements) -> set[str]:
    """Every agent in the execution plan."""
    return {agent for stage in req.execution_plan for agent in stage.parallel}


def labelled_lines(doc: str, pattern: re.Pattern) -> list[str]:
    """Lines matching `pattern` that contain "assum" or sit under a heading that does."""
    heading, found = "", []
    for line in doc.splitlines():
        if line.lstrip().startswith("#"):
            heading = line
        if pattern.search(line) and ("assum" in line.lower() or "assum" in heading.lower()):
            found.append(line)
    return found


# ── the prompt ────────────────────────────────────────────────────────────────

def test_prompt_has_the_new_rule_on_one_line():
    lines = [line.strip() for line in PROMPT.splitlines() if line.strip().startswith(NEW_RULE_START)]
    assert len(lines) == 1
    for phrase in ("gives context only", "not requirements", "`original_request` states it", "`Assumption:`"):
        assert phrase in lines[0], phrase


def test_scope_out_of_scope_and_user_added_rules_are_unchanged():
    for text in UNCHANGED:
        assert text in PROMPT, text


def test_gap_filling_section_is_trimmed():
    assert "## Filling Gaps" in PROMPT
    assert "Handling an Early-Ended Interview" not in PROMPT
    assert "Downstream agents list these under Key Assumptions" not in PROMPT
    lines = {line.strip() for line in PROMPT.splitlines()}
    for bullet in FILLING_GAPS:
        assert bullet in lines, bullet


def test_out_of_scope_rule_still_points_to_the_gap_rules():
    assert 'the one exception to "infer it yourself" and to "never write TBD" below' in PROMPT
    assert "infer it yourself" in PROMPT.split("## Filling Gaps", 1)[1]
    assert "NEVER write placeholder values" in PROMPT


def test_source_note_explains_assumption_lines():
    for phrase in SOURCE_NOTE_PHRASES:
        assert phrase in orch.SOURCE_NOTE, phrase


# ── the builder (real model) ──────────────────────────────────────────────────

@requires_gemini
async def test_an_option_the_answer_did_not_choose_is_not_a_requirement():
    req = await build(RECIPES, [entry(
        "platforms", "Should the app run on web and mobile? I'd recommend both.", "web only",
    )])
    assert mentioning(req, "web")
    assert all(rejects(s) for s in mentioning(req, "mobile"))


@requires_gemini
async def test_a_skipped_item_is_only_an_assumption():
    req = await build(GARDEN, [entry("admin_features", COMBINED_QUESTION, "audit logging and data export")])
    assert all(is_assumption(s) or rejects(s) for s in mentioning(req, "bulk import"))


@requires_gemini
async def test_a_skipped_item_the_request_requires_is_stated():
    request = GARDEN + " Bulk import from CSV is required."
    req = await build(request, [entry("admin_features", COMBINED_QUESTION, "audit logging and data export")])
    found = mentioning(req, "bulk import")
    assert found
    assert not any(is_assumption(s) for s in found)


@requires_gemini
async def test_a_short_answer_is_read_with_its_question():
    req = await build(LENDING, [entry("overdue", "Should overdue items block new requests?", "no")])
    assert all(rejects(s) for s in mentioning(req, "block"))


@requires_gemini
async def test_an_accepted_recommendation_is_a_decision():
    req = await build(GARDEN, [entry(
        "file_storage", "Where should uploaded photos be stored? I'd recommend object storage.",
        "Store files in object storage.",
    )])
    found = mentioning(req, "object storage")
    assert found
    assert not any(is_assumption(s) for s in found)


@requires_gemini
async def test_an_out_of_scope_topic_is_not_turned_into_assumptions():
    req = await build(LENDING, [entry(
        "notifications", "Do you need SMS and email notifications?", "", "out_of_scope",
    )])
    constraints = req.constraints.lower()
    assert "out of scope (for now)" in constraints
    assert "notification" in constraints.split("out of scope (for now)", 1)[1]
    for term in ("sms", "email notification"):
        assert all(rejects(s) or not is_assumption(s) for s in mentioning(req, term)), term


@requires_gemini
async def test_scope_resolution_still_works():
    req = await build(RECIPES, [entry("scope", "Which documents should I generate?", "only the architecture docs")])
    agents = plan_agents(req)
    assert {"specification", "hld", "lld"} <= agents
    assert not agents & TESTING_AGENTS


@requires_gemini
async def test_a_user_added_requirement_is_stated():
    req = await build(RECIPES, [entry("export", "", "Users can export to CSV")])
    found = mentioning(req, "csv")
    assert found
    assert not any(is_assumption(s) for s in found)


@requires_gemini
async def test_an_assumption_stays_labelled_in_the_lld():
    payload = agent_input(RECIPES, [])
    payload["constraints"] = "Assumption: PostgreSQL is the database."
    lld = await run_agent(AGENT_REGISTRY["lld"], payload)
    assert POSTGRES.search(lld)
    assert labelled_lines(lld, POSTGRES)


@requires_gemini
async def test_a_confirmed_proposal_is_a_decision():
    req = await build(GARDEN, [entry(
        "file_storage", "Where should uploaded photos be stored?", "Use object storage for files.",
        "assumption_confirmed",
    )])
    found = mentioning(req, "object storage")
    assert found
    assert not any(is_assumption(s) for s in found)
