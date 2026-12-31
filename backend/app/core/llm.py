"""
Central model factory: builds the model every agent uses, from DEFAULT_MODEL or from
the model saved in Settings, checks its settings at startup and says what it can read.

The route depends only on the form of the name, not on the model family:
  provider/model  → LiteLlm (every LiteLLM provider, not only ADK's registry list),
                    e.g. openrouter/google/gemini-3.8-flash, vertex_ai/claude-…
  plain name      → the class ADK's registry builds for it (e.g. gemini-…,
                    claude-…@… on Google Cloud); an unknown name raises

Every model gets RETRY_ATTEMPTS attempts for 408/429/5xx and timeouts; short 429
bursts happen on any provider. Each class takes retries in its own form:
LiteLlm through num_retries (with LiteLLM's own backoff), ADK classes that have a
retry_options field through HttpRetryOptions with the delays below (about 1, 2, 4,
8, 16, 30 s). A class without such a setting keeps its SDK's default.

Retries absorb short spikes only. They cannot fix sustained quota exhaustion.

Without DEFAULT_MODEL, every agent gets one shared SettingsModel. Each step (a runner
turn, a background job) opens model_scope(), which loads the saved model once; the step
uses it from start to end, so a model saved meanwhile applies from the next step.
"""
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, AsyncGenerator

from cryptography.fernet import InvalidToken
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.models.registry import LLMRegistry
from google.genai import types as genai_types

from app.core.config import settings
from app.core.docker_host import host_url
from app.core.secrets import decrypt, secret_scope
from app.db.models import AppSetting
from app.db.session import current_user_email, session_scope

if TYPE_CHECKING:
    from google.adk.models.lite_llm import LiteLlm

RETRY_ATTEMPTS = 7       # including the first request
RETRY_INITIAL_DELAY = 1  # seconds, doubled after each attempt
RETRY_MAX_DELAY = 30     # seconds

# LiteLLM name prefix of each provider in Settings ("other" is typed as provider/model).
PROVIDER_PREFIXES = {
    "gemini": "gemini/",
    "anthropic": "anthropic/",
    "openai": "openai/",
    "openrouter": "openrouter/",
    "openai_compatible": "openai/",
    "ollama": "ollama_chat/",
    "other": "",
}
KEY_REQUIRED_PROVIDERS = {"gemini", "anthropic", "openai", "openrouter"}
# Sent when the user gave no key: without one, LiteLLM would send the server's own key from the environment.
NO_KEY = "none"

# Repository bundle size: plain DEFAULT_MODEL names (Gemini's 1M context), otherwise
# about half the model's context at 4 characters per token, or the fallback when unknown.
REPO_DEFAULT_CHARS = 250_000
REPO_FALLBACK_CHARS = 16_000
REPO_CHARS_PER_CONTEXT_TOKEN = 2

MODEL_NOT_SET_DETAIL = "No AI model is set. Set one in Settings."
MODEL_KEY_UNREADABLE_DETAIL = "The saved API key can't be read. Enter it again in Settings."


class ModelNotConfigured(Exception):
    """No DEFAULT_MODEL and no model saved in Settings."""

    def __init__(self) -> None:
        super().__init__(MODEL_NOT_SET_DETAIL)


class ModelSettingsUnreadable(Exception):
    """The saved model's API key can't be decrypted (the app key changed)."""

    def __init__(self) -> None:
        super().__init__(MODEL_KEY_UNREADABLE_DETAIL)


@dataclass(frozen=True)
class _StepModel:
    model: "LiteLlm"
    secrets: tuple[str, ...]  # masked in the errors the step reports
    data: dict

_step_model: ContextVar[_StepModel | None] = ContextVar("step_model", default=None)


def litellm_args(data: dict, secrets: dict) -> dict:
    """LiteLLM's model, api_key and api_base for a model section of Settings."""
    provider = data["provider"]
    args = {"model": PROVIDER_PREFIXES[provider] + data["model"], "api_key": secrets.get("api_key") or NO_KEY}
    if data.get("api_base"):
        args["api_base"] = host_url(data["api_base"])
    return args


def build_saved_model(data: dict, secrets: dict) -> "LiteLlm":
    """The LiteLlm for a model section; keys go to the model object, never to the environment."""
    from google.adk.models.lite_llm import LiteLlm

    return LiteLlm(
        **litellm_args(data, secrets), num_retries=RETRY_ATTEMPTS - 1, timeout=settings.MODEL_TIMEOUT_SECONDS
    )


async def load_saved_model() -> _StepModel:
    """The step user's model saved in Settings (one query)."""
    async with session_scope() as db:
        row = await db.get(AppSetting, (current_user_email(), "model"))
    if row is None:
        raise ModelNotConfigured()
    try:
        secrets = decrypt(row.secrets) if row.secrets else {}
    except InvalidToken:
        raise ModelSettingsUnreadable() from None
    data = json.loads(row.data)
    return _StepModel(build_saved_model(data, secrets), tuple(secrets.values()), data)


@asynccontextmanager
async def model_scope() -> AsyncIterator[None]:
    """One step: the saved model is loaded once and used by every model call inside."""
    if settings.DEFAULT_MODEL:
        yield
        return
    step = await load_saved_model()
    token = _step_model.set(step)
    try:
        with secret_scope(step.secrets):  # masked in every log of the step, and of an error leaving it
            yield
    finally:
        _step_model.reset(token)


def step_model_data() -> dict | None:
    """The current step's model section (provider, model, api_base); None outside a step or with DEFAULT_MODEL."""
    step = _step_model.get()
    return step.data if step else None


class SettingsModel(BaseLlm):
    """Stands in for the model saved in Settings: each call goes to the step's model."""
    model: str = "settings"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        """Send the request to the step's model (outside a step, to the saved model)."""
        step = _step_model.get() or await load_saved_model()
        llm_request.model = step.model.model  # LiteLlm sends llm_request.model when it is set
        async for response in step.model.generate_content_async(llm_request, stream):
            yield response

    def connect(self, llm_request: LlmRequest):
        """Live mode isn't used."""
        raise NotImplementedError("Live mode isn't supported with a model saved in Settings.")


_settings_model = SettingsModel()


def build_model() -> BaseLlm:
    """The model for an agent: from DEFAULT_MODEL, else the shared SettingsModel."""
    name = settings.DEFAULT_MODEL
    if not name:
        return _settings_model
    if "/" in name:
        from google.adk.models.lite_llm import LiteLlm  # imports litellm, which is slow to load

        return LiteLlm(model=name, num_retries=RETRY_ATTEMPTS - 1, timeout=settings.MODEL_TIMEOUT_SECONDS)
    model = LLMRegistry.new_llm(name)  # ADK's own class; raises ValueError for an unknown name
    if hasattr(model, "retry_options"):  # classes that accept retry settings
        model.retry_options = genai_types.HttpRetryOptions(
            attempts=RETRY_ATTEMPTS,
            initial_delay=RETRY_INITIAL_DELAY,
            exp_base=2,
            max_delay=RETRY_MAX_DELAY,
            # http_status_codes left as default (408, 429, 5xx)
        )
    return model


def check_model_environment() -> None:
    """Fail at startup when DEFAULT_MODEL can't be used.

    provider/model: LiteLLM reports the provider's missing variables. Plain name: the
    model is built, so an unknown name or a missing optional package fails here; missing
    keys are reported by the provider's SDK on the first call.
    """
    name = settings.DEFAULT_MODEL
    if "/" not in name:
        build_model()
        return
    import litellm

    missing = litellm.validate_environment(model=name)["missing_keys"]
    if missing:
        verb = "is" if len(missing) == 1 else "are"
        raise RuntimeError(f"DEFAULT_MODEL is {name} but {' and '.join(missing)} {verb} not set")


def _model_name() -> str | None:
    """DEFAULT_MODEL, else the LiteLLM name of the step's model."""
    if settings.DEFAULT_MODEL:
        return settings.DEFAULT_MODEL
    step = _step_model.get()
    return step.model.model if step else None


def repo_char_limit() -> int:
    """Cap on a repository bundle: REPO_MAX_TOTAL_CHARS, else sized from the model's context."""
    if settings.REPO_MAX_TOTAL_CHARS:
        return settings.REPO_MAX_TOTAL_CHARS
    name = _model_name()
    if name and "/" not in name:
        return REPO_DEFAULT_CHARS
    import litellm

    try:
        tokens = litellm.get_model_info(name)["max_input_tokens"] if name else None
    except Exception:  # LiteLLM raises for a model it doesn't know
        tokens = None
    if not tokens:
        return REPO_FALLBACK_CHARS
    return min(REPO_DEFAULT_CHARS, tokens * REPO_CHARS_PER_CONTEXT_TOKEN)


def supports_pdf() -> bool:
    """Whether the step's model reads PDFs."""
    return _supports("supports_pdf_input")


def supports_images() -> bool:
    """Whether the step's model reads images."""
    return _supports("supports_vision")


def known_without_images() -> bool:
    """LiteLLM lists the step's model as unable to read images. False when it doesn't list the model
    or leaves this blank, which supports_images() can't tell apart from a no."""
    name = _model_name()
    if not name or "/" not in name:  # no model, or one of ADK's own classes
        return False
    import litellm

    listed = litellm.model_cost.get(name) or litellm.model_cost.get(name.split("/", 1)[1]) or {}
    return listed.get("supports_vision") is False


def _supports(check: str) -> bool:
    """Ask LiteLLM for provider/model names (False for a model it doesn't know);
    plain names (ADK's own classes) are assumed capable."""
    name = _model_name()
    if not name:
        return False
    if "/" not in name:
        return True
    from litellm import utils

    try:
        return bool(getattr(utils, check)(model=name))
    except Exception:
        return False


def is_model_error(exc: BaseException | None) -> bool:
    """A failure of the model itself (key, name, connection, quota, timeout) or of its settings."""
    import litellm

    model_errors = (
        ModelNotConfigured, ModelSettingsUnreadable,
        litellm.AuthenticationError, litellm.NotFoundError, litellm.APIConnectionError,
        litellm.RateLimitError, litellm.Timeout, litellm.ServiceUnavailableError,
    )
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        if isinstance(exc, model_errors):
            return True
        seen.add(id(exc))
        exc = getattr(exc, "error", None) or exc.__cause__  # ADK wraps node errors in .error
    return False
