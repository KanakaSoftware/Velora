from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUserEmailDep, RunSettingsDep
from app.core.logging_config import get_logger
from app.schemas.agent import AgentRunRequest, AgentRunResponse
from app.services.agent_service import AgentService

logger = get_logger(__name__)

router = APIRouter()
_service = AgentService()


@router.post("/run", response_model=AgentRunResponse, dependencies=[RunSettingsDep])
async def run_agent(body: AgentRunRequest, user_email: CurrentUserEmailDep):
    logger.info(
        "agents.run.received",
        agent=body.agent_name,
        session_id=body.session_id,
        message_preview=body.message[:120] if body.message else "",
    )
    try:
        result = await _service.run(
            agent_name=body.agent_name,
            message=body.message,
            session_id=body.session_id,
            user_id=user_email,
        )
        logger.info(
            "agents.run.success",
            agent=body.agent_name,
            session_id=result.session_id,
            reply_chars=len(result.reply or ""),
        )
        return result
    except ValueError as exc:
        logger.warning(
            "agents.run.bad_request",
            agent=body.agent_name,
            error=str(exc),
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
