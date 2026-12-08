"""Parsing of raw LLM output into Pydantic schemas."""

from typing import Any, Awaitable, Callable

from pydantic import BaseModel, ValidationError

from app.core.logging_config import get_logger

logger = get_logger(__name__)

_RETRY_NOTE = "\n\nYour previous output was invalid JSON for this schema: {error}"


def parse_agent_output(raw: Any, schema_cls: type[BaseModel]) -> Any:
    """Parse raw LLM output into *schema_cls*, logging details on failure."""
    if isinstance(raw, schema_cls):
        return raw

    raw_preview: str = ""
    try:
        if hasattr(raw, "parts") and raw.parts and raw.parts[0].text:
            text = raw.parts[0].text
            raw_preview = text[:200]
            return schema_cls.model_validate_json(text)
        if isinstance(raw, str):
            raw_preview = raw[:200]
            try:
                return schema_cls.model_validate_json(raw)
            except Exception:
                pass
        if isinstance(raw, dict):
            return schema_cls.model_validate(raw)
        return schema_cls.model_validate(raw)
    except Exception as exc:
        logger.error(
            "parse_agent_output.failed",
            schema=schema_cls.__name__,
            raw_type=type(raw).__name__,
            raw_preview=raw_preview,
            error=str(exc),
            exc_info=True,
        )
        raise


async def run_agent_with_schema_retry(
    run: Callable[[str], Awaitable[Any]], agent_input: str, schema_cls: type[BaseModel]
) -> Any:
    """Run an agent and parse its output into *schema_cls*; on a validation error run it
    once more with the error appended, then raise. `run` sends one input to the agent."""
    try:
        return parse_agent_output(await run(agent_input), schema_cls)
    except Exception as exc:
        error = _validation_error(exc)
        if error is None:
            raise
        logger.warning("schema_retry.invalid_output", schema=schema_cls.__name__, error=str(error))
        return parse_agent_output(await run(agent_input + _RETRY_NOTE.format(error=error)), schema_cls)


def is_invalid_output(exc: BaseException | None) -> bool:
    """Whether a failure comes from model output that didn't fit its schema, even after the retry."""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        if isinstance(exc, ValidationError):
            return True
        seen.add(id(exc))
        exc = getattr(exc, "error", None) or exc.__cause__  # ADK wraps node errors in .error
    return False


def _validation_error(exc: BaseException | None) -> ValidationError | None:
    """The ValidationError behind `exc`; inside a workflow ADK wraps it in DynamicNodeFailError.error."""
    while exc is not None and not isinstance(exc, ValidationError):
        exc = getattr(exc, "error", None)
    return exc
