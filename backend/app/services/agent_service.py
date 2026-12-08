import time
import uuid

from google.adk.runners import Runner
from google.genai import types as genai_types

from app.agents.infra.agent import infra_agent
from app.agents.project_management.agent import project_management_agent
from app.agents.ui_design.agent import ui_design_agent
from app.agents.runner import build_runner, get_or_create_session
from app.core.llm import model_scope
from app.core.logging_config import get_logger
from app.schemas.agent import AgentRunResponse

logger = get_logger(__name__)

# Note: "design" and "testing" group runners removed -- leaf agents (hld, lld,
# design_patterns, backend_testing, frontend_testing) are dispatched directly
# by the orchestrator via planner.py. This registry is for dev/test use only.
# Built on first use: the runners need the database.
_REGISTRY: dict[str, Runner] = {}


def _registry() -> dict[str, Runner]:
    """The agent runners, built on first call."""
    if not _REGISTRY:
        _REGISTRY.update({
            "project_management": build_runner(project_management_agent),
            "infra": build_runner(infra_agent),
            "ui_design": build_runner(ui_design_agent),
        })
    return _REGISTRY


class AgentService:
    async def run(
        self,
        agent_name: str,
        message: str,
        user_id: str,
        session_id: str | None = None,
    ) -> AgentRunResponse:
        registry = _registry()
        runner = registry.get(agent_name)
        if not runner:
            logger.warning(
                "agent_service.unknown_agent",
                agent_name=agent_name,
                available=list(registry),
            )
            raise ValueError(f"Unknown agent: {agent_name!r}. Available: {list(registry)}")

        sid = session_id or str(uuid.uuid4())
        logger.info(
            "agent_service.run.start",
            agent=agent_name,
            session_id=sid,
            new_session=session_id is None,
            message_length=len(message),
            message_preview=message[:120],
        )

        await get_or_create_session(runner, session_id=sid, user_id=user_id)

        content = genai_types.Content(
            role="user", parts=[genai_types.Part(text=message)]
        )
        reply_parts: list[str] = []
        event_count = 0
        t0 = time.perf_counter()

        try:
            async with model_scope():
                async for event in runner.run_async(
                    user_id=user_id, session_id=sid, new_message=content
                ):
                    event_count += 1
                    if event.is_final_response() and event.content:
                        for part in event.content.parts:
                            if part.text:
                                reply_parts.append(part.text)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
            logger.error(
                "agent_service.run.stream_failed",
                agent=agent_name,
                session_id=sid,
                elapsed_ms=elapsed_ms,
                events_seen=event_count,
                error=str(exc),
                exc_info=True,
            )
            raise

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        reply = "\n".join(reply_parts)

        if not reply:
            logger.warning(
                "agent_service.run.empty_reply",
                agent=agent_name,
                session_id=sid,
                elapsed_ms=elapsed_ms,
                events_seen=event_count,
            )
        else:
            logger.info(
                "agent_service.run.done",
                agent=agent_name,
                session_id=sid,
                elapsed_ms=elapsed_ms,
                events_seen=event_count,
                reply_chars=len(reply),
            )

        return AgentRunResponse(
            session_id=sid,
            agent_name=agent_name,
            reply=reply,
        )
