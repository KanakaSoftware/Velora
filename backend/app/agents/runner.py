import time

from google.adk.agents import BaseAgent
from google.adk.errors.already_exists_error import AlreadyExistsError
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService, DatabaseSessionService
from google.adk.workflow import Workflow

from app.core.constants import APP_NAME
from app.core.instance_config import per_user_mode
from app.core.logging_config import get_logger
from app.db.session import get_engine, pinned_engine

logger = get_logger(__name__)

_session_service: BaseSessionService | None = None


class UserSessionService(BaseSessionService):
    """Stands in for the current step's database: each call goes to the session service of its pinned engine."""

    async def _forward(self, method: str, *args, **kwargs):
        """Call `method` on the pinned engine's session service, counting it as use of that engine."""
        entry = await pinned_engine()
        with entry.in_use():
            return await getattr(entry.session_service, method)(*args, **kwargs)

    async def create_session(self, **kwargs):
        """Forwarded to the pinned database."""
        return await self._forward("create_session", **kwargs)

    async def get_session(self, **kwargs):
        """Forwarded to the pinned database."""
        return await self._forward("get_session", **kwargs)

    async def list_sessions(self, **kwargs):
        """Forwarded to the pinned database."""
        return await self._forward("list_sessions", **kwargs)

    async def delete_session(self, **kwargs):
        """Forwarded to the pinned database."""
        return await self._forward("delete_session", **kwargs)

    async def get_user_state(self, **kwargs):
        """Forwarded to the pinned database."""
        return await self._forward("get_user_state", **kwargs)

    async def append_event(self, session, event):
        """Forwarded to the pinned database."""
        return await self._forward("append_event", session, event)


def get_session_service() -> BaseSessionService:
    """ADK's session service, built on first use: on the shared engine, or forwarding to each
    step's own database in per-user mode. ADK creates its own tables on first use."""
    global _session_service
    if _session_service is None:
        _session_service = UserSessionService() if per_user_mode() else DatabaseSessionService(db_engine=get_engine())
    return _session_service


def build_runner(agent: "BaseAgent | Workflow") -> Runner:
    """Build a Runner for either an LlmAgent or a dynamic Workflow root agent."""
    agent_name = getattr(agent, "name", repr(agent))
    logger.debug("runner.build", agent_name=agent_name, app_name=APP_NAME)
    return Runner(
        agent=agent,
        app_name=APP_NAME,
        session_service=get_session_service(),
    )


async def get_or_create_session(
    runner: Runner,
    session_id: str,
    user_id: str,
    state: dict | None = None,
):
    """Return the session, creating it with `state` if it doesn't exist.
    `state` is ignored for an existing session."""
    t0 = time.perf_counter()
    try:
        session = await runner.session_service.get_session(
            app_name=APP_NAME, user_id=user_id, session_id=session_id
        )
    except Exception as exc:
        logger.error(
            "session.get_failed",
            session_id=session_id,
            user_id=user_id,
            error=str(exc),
            exc_info=True,
        )
        raise

    if session is None:
        try:
            session = await runner.session_service.create_session(
                app_name=APP_NAME, user_id=user_id, session_id=session_id, state=state
            )
        except AlreadyExistsError:
            # A concurrent create won the race; use its session.
            logger.info("session.create_race_lost", session_id=session_id, user_id=user_id)
            session = await runner.session_service.get_session(
                app_name=APP_NAME, user_id=user_id, session_id=session_id
            )
            return session
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
            logger.error(
                "session.create_failed",
                session_id=session_id,
                user_id=user_id,
                elapsed_ms=elapsed_ms,
                error=str(exc),
                exc_info=True,
            )
            raise
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.info(
            "session.created",
            session_id=session_id,
            user_id=user_id,
            elapsed_ms=elapsed_ms,
        )
    else:
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.info(
            "session.resumed",
            session_id=session_id,
            user_id=user_id,
            elapsed_ms=elapsed_ms,
            event_count=len(session.events) if session.events else 0,
            state_keys=list(session.state.keys()) if session.state else [],
        )

    return session
