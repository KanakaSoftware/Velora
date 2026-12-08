"""Tests for the ADK version pin and resume after a restart."""
import os
from datetime import date

import google.adk
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.adk.workflow.utils._workflow_hitl_utils import (
    REQUEST_INPUT_FUNCTION_CALL_NAME,
    create_request_input_response,
)
from google.genai import types as genai_types
from sqlalchemy.ext.asyncio import create_async_engine

from app.services.workflow_service import extract_hitl_question, find_active_interrupt_id
from app.core.constants import AGENTS_STARTING_SENTINEL, APP_NAME
from app.db.session import session_scope
from app.orchestrator.orchestrator import root_agent
from app.repositories import projects, runs
from tests.support import requires_db, requires_gemini


def test_adk_version_and_private_hitl_helper():
    assert google.adk.__version__ == "2.11.0"
    assert REQUEST_INPUT_FUNCTION_CALL_NAME == "adk_request_input"
    part = create_request_input_response(interrupt_id="interrupt-1", response={"result": "yes"})
    assert part.function_response.name == "adk_request_input"
    assert part.function_response.id == "interrupt-1"


async def _run_until_input(runner: Runner, user_id: str, session_id: str, message) -> str | None:
    """Run the workflow until it asks for input; return the question (or the sentinel)."""
    try:
        async for event in runner.run_async(user_id=user_id, session_id=session_id, new_message=message):
            question = extract_hitl_question(event)
            if question is not None:
                return question
    except ValueError as exc:
        # ADK OTel context detach error on early break — safe to ignore (as in workflow.py).
        if "created in a different Context" not in str(exc):
            raise
    return None


def _runner_with_new_engine() -> tuple[Runner, object]:
    """A fresh engine, session service and runner, as after a process restart."""
    engine = create_async_engine(os.environ["TEST_DATABASE_URL"])
    runner = Runner(agent=root_agent, app_name=APP_NAME, session_service=DatabaseSessionService(db_engine=engine))
    return runner, engine


@requires_db
@requires_gemini
async def test_paused_run_resumes_after_restart(db_schema):
    user_id = "restart@example.com"
    async with session_scope() as db:  # the orchestrator writes chat entries to the run
        project = await projects.create(db, user_id, "Restart", None)
        run = await runs.create_in_project(db, project.id, user_id, date.today(), date.today(), None)
        await runs.next_stage(db, run.session_id)
    session_id = run.session_id

    runner, engine = _runner_with_new_engine()
    await runner.session_service.create_session(
        app_name=APP_NAME, user_id=user_id, session_id=session_id, state={"_uploaded_file_keys": []}
    )
    first = await _run_until_input(
        runner, user_id, session_id,
        genai_types.Content(role="user", parts=[genai_types.Part(text="USER MESSAGE: Small to-do list web app for one user, HLD only.")]),
    )
    assert first and AGENTS_STARTING_SENTINEL not in first, f"expected a question, got {first!r}"
    await engine.dispose()

    # "Restart": nothing survives but the database.
    runner, engine = _runner_with_new_engine()
    try:
        session = await runner.session_service.get_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
        interrupt_id = find_active_interrupt_id(session)
        assert interrupt_id

        answer = create_request_input_response(
            interrupt_id=interrupt_id, response={"result": "Use your recommendation."}
        )
        after = await _run_until_input(
            runner, user_id, session_id, genai_types.Content(role="user", parts=[answer])
        )
        # The answer was accepted and the workflow continued to a new pause (the
        # next question or the agents sentinel). The wording may repeat the first
        # question, so compare interrupt IDs, not text.
        assert after
        session = await runner.session_service.get_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
        next_interrupt_id = find_active_interrupt_id(session)
        assert next_interrupt_id and next_interrupt_id != interrupt_id
    finally:
        await engine.dispose()
