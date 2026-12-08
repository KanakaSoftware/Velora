"""
Tests for judge agent failure detection and rerun flow.

Test 1: Judge fails when agent output conflicts with project_context assumptions.
Test 2: Judge fails on half/incomplete output → agent reruns → judge passes.
"""

import sys
import io
import json
from pathlib import Path

# Force UTF-8 output on Windows so Unicode chars in print() don't crash
if hasattr(sys.stdout, "reconfigure"):  # a new TextIOWrapper would close pytest's capture file
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pytest
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from app.agents.design_patterns.agent import design_patterns_agent
from app.judge.judge import judge_agent
from app.judge.schemas import JudgeVerdict
from app.core.parsing import parse_agent_output
from app.orchestrator import orchestrator as orch
from app.orchestrator.router import failed_agents
from app.core.constants import APP_NAME
from tests.support import requires_gemini

pytestmark = requires_gemini

TEST_SAMPLES = Path(__file__).parent / "test_samples"
if not TEST_SAMPLES.is_dir():
    pytest.skip("tests/test_samples/ (HLD/LLD sample documents) is missing", allow_module_level=True)
HLD_CONTENT = (TEST_SAMPLES / "High_Level_Design.md").read_text(encoding="utf-8")
LLD_CONTENT = (TEST_SAMPLES / "Low_Level_Design.md").read_text(encoding="utf-8")

REQUIREMENTS = {
    "goal": "Build a multi-tenant Construction Management Platform with microservices.",
    "constraints": "Must use PostgreSQL. Must use Apache Kafka. Must document at least 4 design patterns.",
    "context": "Microservices architecture with FastAPI, PostgreSQL, Kafka, Redis, GCS, GKE.",
    "execution_plan": [{"parallel": ["design_patterns"]}],
}

# project_context carries assumptions already established by earlier agents
PROJECT_CONTEXT = {
    "assumptions": [
        {"key": "database", "value": "PostgreSQL for all persistence", "source_agent": "hld"},
        {"key": "messaging", "value": "Apache Kafka for async events", "source_agent": "hld"},
    ]
}

# Output that contradicts project_context — says MongoDB instead of PostgreSQL
CONFLICTING_OUTPUT = """\
## Document Info
**Document Date:** 2026-06-17

## Pattern Summary Table

| Pattern Name | Category      | Intent                                        |
| :----------- | :------------ | :-------------------------------------------- |
| Repository   | Architectural | Abstract data persistence via MongoDB.        |

## Pattern Details

### Repository
- **Category:** Architectural
- **Intent:** Abstract data persistence.
- **Applicability:** All services will use MongoDB as the primary data store.
- **Participants:** MongoRepository, UserService, TaskService
- **Consequences:** Flexible schema but no ACID transactions.

## Anti-Patterns to Avoid
- Avoid using relational databases like PostgreSQL for this system.

## Pattern Interaction Map
All services → MongoDB
"""

# Output that is genuinely incomplete — stops mid-document (simulates token exhaustion)
HALF_OUTPUT = """\
## Document Info
**Document Date:** 2026-06-17

## Pattern Summary Table

| Pattern Name | Category      | Intent                                        |
| :----------- | :------------ | :-------------------------------------------- |
| Repository   | Architectural | Abstract data persistence behind an interface.|
"""


async def _call_judge(session_service: InMemorySessionService, session_id: str, agent_outputs: dict) -> JudgeVerdict:
    runner = Runner(agent=judge_agent, app_name=APP_NAME, session_service=session_service)
    await session_service.create_session(app_name=APP_NAME, user_id="test", session_id=session_id)

    payload = json.dumps({
        "requirements": REQUIREMENTS,
        "project_context": PROJECT_CONTEXT,
        "agent_outputs": agent_outputs,
    })
    content = genai_types.Content(role="user", parts=[genai_types.Part(text=payload)])

    parts: list[str] = []
    async for event in runner.run_async(user_id="test", session_id=session_id, new_message=content):
        if event.is_final_response() and event.content:
            for p in event.content.parts:
                if p.text:
                    parts.append(p.text)

    return parse_agent_output("\n".join(parts), JudgeVerdict)


async def _run_design_patterns(
    session_service: InMemorySessionService,
    session_id: str,
    existing_document: str = "",
    feedback_reason: str = "",
) -> str:
    runner = Runner(agent=design_patterns_agent, app_name=APP_NAME, session_service=session_service)
    await session_service.create_session(
        app_name=APP_NAME,
        user_id="test",
        session_id=session_id,
        state={"hld_output": HLD_CONTENT, "lld_output": LLD_CONTENT},
    )

    payload = dict(REQUIREMENTS)
    text = json.dumps(payload)
    if existing_document and feedback_reason:
        payload["feedback_context"] = feedback_reason
        payload["feedback_instruction"] = (
            "The review judge found a conflict in your previous output described in "
            "feedback_context. existing_document is given after the JSON, between the markers. Revise ONLY "
            "what is needed to resolve "
            "this conflict; preserve everything else."
        )
        text = orch._with_existing_document(json.dumps(payload, indent=2), existing_document)

    content = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=text)],
    )
    parts: list[str] = []
    async for event in runner.run_async(user_id="test", session_id=session_id, new_message=content):
        if event.is_final_response() and event.content:
            for p in event.content.parts:
                if p.text:
                    parts.append(p.text)
    return "\n".join(parts)


def _print_verdict(verdict: JudgeVerdict, label: str) -> None:
    print(f"\n{'-' * 60}")
    print(f"  {label}")
    print(f"  Overall verdict: {verdict.verdict.upper()}")
    print(f"{'-' * 60}")
    for r in verdict.results:
        icon = "+" if r.status == "pass" else "x"
        print(f"  {icon} [{r.status.upper()}] {r.agent}")
        if r.status == "fail":
            print(f"      Reason: {r.reason or '(no reason provided)'}")
    if verdict.new_assumptions:
        print(f"\n  New assumptions extracted:")
        for a in verdict.new_assumptions:
            print(f"    - {a.key}: {a.value}  (from {a.source_agent})")
    print(f"{'-' * 60}\n")


@pytest.mark.asyncio
async def test_judge_fails_on_project_context_conflict():
    """
    Judge must fail when design_patterns output contradicts project_context assumptions.
    The output says MongoDB but project_context already established PostgreSQL.
    Agent then reruns with the judge's reason → judge must pass.
    """
    session_service = InMemorySessionService()

    # Round 1: conflicting output → judge must fail
    verdict1 = await _call_judge(
        session_service,
        "judge-conflict-001",
        {"design_patterns": CONFLICTING_OUTPUT},
    )
    _print_verdict(verdict1, "Round 1 — conflicting output")

    assert verdict1.verdict == "fail"
    failed = [r for r in verdict1.results if r.status == "fail"]
    assert failed, f"Judge should mark design_patterns as failed. Results: {verdict1.results}"

    # Extract the reason from the judge verdict
    reason = next((r.reason for r in verdict1.results if r.status == "fail"), "")
    print(f"\n  Rerunning agent with reason: {reason}\n")
    # Round 2: rerun agent with existing bad output + judge's reason → judge must pass
    new_output = await _run_design_patterns(
        session_service,
        "dp-conflict-rerun-001",
        existing_document=CONFLICTING_OUTPUT,
        feedback_reason=reason,
    )
    print(f"  New output length: {len(new_output):,} chars")

    verdict2 = await _call_judge(
        session_service,
        "judge-conflict-002",
        {"design_patterns": new_output},
    )
    _print_verdict(verdict2, "Round 2 — after rerun with reason")

    assert verdict2.verdict == "pass", f"Expected pass after rerun, got: {verdict2.verdict}"


@pytest.mark.asyncio
async def test_judge_fails_on_half_output_then_passes_after_rerun():
    """
    Full rerun flow:
      Round 1 — half/incomplete output → judge returns fail
      Round 2 — agent reruns (real LLM call) → judge returns pass
    """
    session_service = InMemorySessionService()

    # Round 1: half output → judge must fail
    verdict1 = await _call_judge(
        session_service,
        "judge-half-round1",
        {"design_patterns": HALF_OUTPUT},
    )
    _print_verdict(verdict1, "Round 1 — half output")

    assert verdict1.verdict == "fail", f"Expected fail on half output, got: {verdict1.verdict}"

    to_rerun = failed_agents(verdict1, ["design_patterns"])
    print(f"  Agents queued for rerun: {to_rerun}\n")
    assert "design_patterns" in to_rerun, "design_patterns must be queued for rerun"

    # Round 2: rerun agent with real LLM call → judge must pass
    print("  Rerunning design_patterns agent (real LLM call)...")
    new_output = await _run_design_patterns(session_service, "dp-rerun-001")
    print(f"  New output length: {len(new_output):,} chars")

    verdict2 = await _call_judge(
        session_service,
        "judge-half-round2",
        {"design_patterns": new_output},
    )
    _print_verdict(verdict2, "Round 2 — after rerun")

    assert verdict2.verdict == "pass", f"Expected pass after rerun, got: {verdict2.verdict}"
