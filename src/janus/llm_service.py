"""Building the configured chat model: provider clients, the model chosen for a purpose, and its errors."""

import logging
from dataclasses import dataclass
from urllib.parse import urlparse, urlunparse

from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from sqlalchemy.orm import Session

from janus import database, event_logger, llm_usage, models, security
from janus.services import llm_provider_clients
from janus.services.chat_replies import ChatReplies
from janus.services.llm_provider_clients import is_native_openai, responses_only_model
from janus.services.llm_provider_clients import resolved_value as _resolved_value
from janus.services.llm_reasoning import PURPOSE_EFFORT, Effort, claude_client_kwargs, reasoning_kwargs
from janus.services.mail_analysis import MailAnalysis
from janus.triggers import TerminalTriggerError

logger = logging.getLogger(__name__)
_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_ANTHROPIC_MODEL = "claude-opus-5"


def get_active_model_name(settings: models.Settings, provider: models.LLMProvider | None = None) -> str:
    """Returns the effective model name for the selected provider."""
    selected_provider = provider or settings.llm_provider
    if selected_provider == models.LLMProvider.OPENAI:
        return settings.openai_model or settings.llm_model or "gpt-4o-mini"
    if selected_provider == models.LLMProvider.OPENROUTER:
        return settings.openrouter_model or settings.llm_model or "openrouter/auto"
    if selected_provider == models.LLMProvider.GEMINI:
        return settings.gemini_model or settings.llm_model or "gemini-2.5-flash"
    if selected_provider == models.LLMProvider.ANTHROPIC:
        return settings.anthropic_model or settings.llm_model or DEFAULT_ANTHROPIC_MODEL
    if selected_provider == models.LLMProvider.GITHUB_MODELS:
        return settings.github_models_model or llm_provider_clients.DEFAULT_GITHUB_MODELS_MODEL
    if selected_provider == models.LLMProvider.AZURE_OPENAI:
        # The deployment name has no sensible default; an empty one fails with a clear error.
        return settings.azure_openai_deployment or ""
    return settings.ollama_model or settings.llm_model or "llama3:latest"


def _model_name(
    override: dict[str, object] | None, key: str, settings: models.Settings, provider: models.LLMProvider
) -> str:
    """The model to build: a per-surface ``model_override``, else the draft ``key`` value, else the stored one."""
    if override and override.get("model_override"):
        return str(override["model_override"])
    return _resolved_value(override, key, get_active_model_name(settings, provider))


def _required_api_key(
    settings: models.Settings, override: dict[str, object] | None, provider: models.LLMProvider
) -> str:
    """The provider's draft key when sent, else its stored one; raises (and logs) when there is none."""
    column = f"{provider.value}_api_key"
    stored = getattr(settings, column)
    api_key = _resolved_value(override, column, security.security_service.decrypt(stored) if stored else None)
    if not api_key:
        message = f"{llm_provider_clients.PROVIDER_LABELS[provider]} API key not found in settings."
        event_logger.log(models.EventType.ERROR, "LLMService", message, {"llm_provider": provider.value})
        raise ValueError(message)
    return api_key


def _ollama_client_kwargs(api_key: object) -> dict[str, dict[str, str]]:
    """Builds optional Ollama client kwargs for authenticated endpoints."""
    if not isinstance(api_key, str) or not api_key.strip():
        return {}
    return {"headers": {"Authorization": f"Bearer {api_key.strip()}"}}


def _normalize_ollama_base_url(base_url: object) -> object:
    """Strips the cloud-only `/api` prefix before handing a host to ChatOllama."""
    if not isinstance(base_url, str):
        return base_url

    parsed = urlparse(base_url.strip())
    hostname = (parsed.hostname or "").lower()
    is_ollama_cloud_host = hostname == "ollama.com" or hostname.endswith(".ollama.com")
    if not is_ollama_cloud_host or parsed.path.rstrip("/") != "/api":
        return base_url.strip()

    return urlunparse(parsed._replace(path="", params="", query=parsed.query, fragment=parsed.fragment))


@dataclass(frozen=True)
class ModelChoice:
    """An optional provider/model override for one surface (JAN-233).

    Both empty means "the default model from Settings -> AI & Models". A model
    without a provider uses the default provider with that model. ``effort`` is
    the reasoning level of the surface (``services/llm_reasoning.py``), not a user choice.
    """

    provider: str | None = None
    model: str | None = None
    effort: Effort | None = None

    @property
    def is_default(self) -> bool:
        """Return whether no override is set."""
        return not self.provider and not self.model


class ModelUnavailableError(TerminalTriggerError, RuntimeError):
    """An explicitly chosen model cannot be used; Janus never falls back to the default instead.

    A :class:`~janus.triggers.TerminalTriggerError`: retrying a trigger run
    would fail identically until the model setting or its credentials change.
    """

    def __init__(self, message: str, *, public_message: str | None = None):
        """Keep the full message for logs and run errors, and a detail-free one for chat users."""
        super().__init__(message)
        self.public_message = public_message or message


def model_choice_from_settings(db: Session, purpose: str) -> ModelChoice:
    """Return the configured ``chat`` or ``utility`` model choice (empty = default)."""
    settings = db.query(models.Settings).first()
    if settings is None:
        return ModelChoice()
    return ModelChoice(
        provider=getattr(settings, f"{purpose}_llm_provider", None) or None,
        model=getattr(settings, f"{purpose}_llm_model", None) or None,
    )


def describe_model(db: Session, choice: ModelChoice | None) -> str:
    """Return ``provider/model`` for a choice without initializing a client."""
    settings = db.query(models.Settings).first() or models.Settings()
    default_provider = settings.llm_provider or models.LLMProvider.OLLAMA
    provider = models.LLMProvider(choice.provider) if choice and choice.provider else default_provider
    model = (choice.model if choice and choice.model else None) or get_active_model_name(settings, provider)
    suffix = " (default)" if choice is None or choice.is_default else ""
    return f"{provider.value}/{model}{suffix}"


def build_llm_service(
    db: Session | None, choice: ModelChoice | None, *, purpose: str, effort: Effort | None = None
) -> "LLMService":
    """Build the LLM service for one surface, failing loudly when an explicit choice is unusable.

    The reasoning level is ``effort``, else the choice's own, else the one of ``purpose``.
    """
    level = effort or (choice.effort if choice else None) or PURPOSE_EFFORT.get(purpose)
    override: dict[str, object] = {"reasoning_effort": level} if level else {}
    if choice is None or choice.is_default:
        return LLMService(settings_override=override, db=db)
    if choice.provider:
        override["llm_provider"] = choice.provider
    if choice.model:
        override["model_override"] = choice.model
    try:
        return LLMService(settings_override=override, db=db)
    except Exception as error:
        label = f"{choice.provider or 'default provider'}/{choice.model or 'default model'}"
        remedy = (
            "Janus does not fall back to the default model; fix the model setting or add the provider's "
            "credentials under Settings -> AI & Models."
        )
        raise ModelUnavailableError(
            f"The {purpose} model {label} is not usable: {error}. {remedy}",
            public_message=f"The {purpose} model {label} is not usable. {remedy}",
        ) from error


def small_job_service(db: Session | None = None) -> "LLMService":
    """The default model at a low reasoning level, for the many small per-item jobs such as sorting mail."""
    return LLMService(settings_override={"reasoning_effort": "low"}, db=db)


class LLMService(MailAnalysis, ChatReplies):
    """One configured chat model, with the mail and conversation prompts that run on it."""

    def __init__(self, settings_override: dict[str, object] | None = None, db: Session | None = None):
        """Initializes the LLM service with a local Ollama model or OpenAI.

        Raises:
            ValueError: If OpenAI provider is selected but API key is missing.
        """
        owns_session = db is None
        session = db or database.SessionLocal()
        try:
            settings = session.query(models.Settings).first()
            if not settings:
                settings = models.Settings()
                session.add(settings)
                session.commit()
                session.refresh(settings)

            provider = _resolved_value(settings_override, "llm_provider", settings.llm_provider)
            # A hard per-request bound with no retries, for the tool selector (JAN-300).
            timeout = (settings_override or {}).get("request_timeout")
            bounded = {"timeout": timeout, "max_retries": 0} if timeout else {}
            if isinstance(provider, str):
                provider = models.LLMProvider(provider)
            effort = (settings_override or {}).get("reasoning_effort")

            if provider in llm_provider_clients.BUILDERS:
                model_key = llm_provider_clients.MODEL_COLUMNS[provider]
                model_name = _model_name(settings_override, model_key, settings, provider)
                self.llm = llm_provider_clients.BUILDERS[provider](settings, settings_override, model_name, bounded)
                label = llm_provider_clients.PROVIDER_LABELS[provider]
                event_logger.log(models.EventType.INFO, "LLMService", f"Initialized with {label} model: {model_name}")
            elif provider == models.LLMProvider.OPENAI:
                api_key = _required_api_key(settings, settings_override, provider)
                model_name = _model_name(settings_override, "openai_model", settings, provider)
                base_url = _resolved_value(settings_override, "openai_base_url", settings.openai_base_url)
                # No `temperature` for the OpenAI-family providers (JAN-352): reasoning models (o-series,
                # gpt-5+) reject non-default values with a 400, so sampling runs at the provider default.
                # OpenAI itself serves the Responses API; a proxy gets Chat Completions unless the model only
                # works with Responses, in which case the proxy's own error shows (JAN-354).
                chat_only = not is_native_openai(base_url) and not responses_only_model(model_name)
                routing = {"use_responses_api": False} if chat_only else {}
                reasoning = reasoning_kwargs(provider.value, model_name, effort, base_url)
                self.llm = ChatOpenAI(
                    model=model_name, api_key=api_key, base_url=base_url or None, **routing, **reasoning, **bounded
                )
                event_logger.log(models.EventType.INFO, "LLMService", f"Initialized with OpenAI model: {model_name}")
            elif provider == models.LLMProvider.OPENROUTER:
                api_key = _required_api_key(settings, settings_override, provider)
                model_name = _model_name(settings_override, "openrouter_model", settings, provider)
                base_url = _resolved_value(settings_override, "openrouter_base_url", settings.openrouter_base_url)
                self.llm = ChatOpenAI(
                    model=model_name,
                    api_key=api_key,
                    base_url=base_url or _OPENROUTER_BASE_URL,
                    **bounded,
                )
                event_logger.log(
                    models.EventType.INFO, "LLMService", f"Initialized with OpenRouter model: {model_name}"
                )
            elif provider == models.LLMProvider.GEMINI:
                api_key = _required_api_key(settings, settings_override, provider)
                model_name = _model_name(settings_override, "gemini_model", settings, provider)
                reasoning = reasoning_kwargs(provider.value, model_name, effort)
                self.llm = ChatGoogleGenerativeAI(
                    model=model_name, temperature=0, google_api_key=api_key, **reasoning, **bounded
                )
                event_logger.log(models.EventType.INFO, "LLMService", f"Initialized with Gemini model: {model_name}")
            elif provider == models.LLMProvider.ANTHROPIC:
                api_key = _required_api_key(settings, settings_override, provider)
                model_name = _model_name(settings_override, "anthropic_model", settings, provider)
                base_url = _resolved_value(settings_override, "anthropic_base_url", settings.anthropic_base_url)
                # ChatAnthropic field names (aliases: model_name/api_key/base_url); a None URL
                # falls back to https://api.anthropic.com inside langchain-anthropic.
                # No `temperature`: current Claude models (Sonnet 5, Opus 4.7+, Opus 5.x, Fable)
                # reject non-default sampling parameters with a 400, unlike the other providers.
                self.llm = ChatAnthropic(
                    model=model_name,
                    anthropic_api_key=api_key,
                    anthropic_api_url=base_url or None,
                    **claude_client_kwargs(model_name, base_url),
                    **reasoning_kwargs(provider.value, model_name, effort, base_url),
                    **({"default_request_timeout": timeout, "max_retries": 0} if timeout else {}),
                )
                event_logger.log(models.EventType.INFO, "LLMService", f"Initialized with Anthropic model: {model_name}")
            else:
                model_name = _model_name(settings_override, "ollama_model", settings, provider)
                base_url = _resolved_value(settings_override, "ollama_base_url", settings.ollama_base_url)
                api_key = _resolved_value(
                    settings_override,
                    "ollama_api_key",
                    security.security_service.decrypt(settings.ollama_api_key) if settings.ollama_api_key else None,
                )
                self.llm = ChatOllama(
                    model=model_name,
                    temperature=0,
                    base_url=_normalize_ollama_base_url(base_url),
                    **reasoning_kwargs(provider.value, model_name, effort),
                    client_kwargs={**_ollama_client_kwargs(api_key), **({"timeout": timeout} if timeout else {})},
                )
                event_logger.log(models.EventType.INFO, "LLMService", f"Initialized with Ollama model: {model_name}")
            #: ``provider/model`` actually used, recorded in trigger results (JAN-233).
            self.model_label = f"{provider.value}/{model_name}"
            llm_usage.attach(self.llm, self.model_label)  # count every call's tokens (JAN-408)
        except Exception as e:
            event_logger.log(models.EventType.ERROR, "LLMService", f"Failed to initialize LLMService: {e}")
            raise
        finally:
            if owns_session:
                session.close()

    def test_connection(self) -> tuple[bool, str]:
        """Tests the connection to the LLM provider.

        Returns:
            tuple[bool, str]: A tuple containing a success boolean and a message.
        """
        try:
            # Simple test prompt
            self.llm.invoke("ping")
            return True, "Successfully connected to LLM provider."
        except Exception as e:
            return False, f"LLM connection failed: {e}"


def user_facing_llm_error(error: Exception | str) -> str:
    """Return a safe, actionable message for an unavailable LLM provider."""
    if isinstance(error, ModelUnavailableError):
        # Name the unusable explicit choice instead of a generic retry hint (JAN-233).
        return error.public_message
    detail = str(error).lower()
    if "401" in detail or "unauthorized" in detail or "authentication" in detail:
        return (
            "Janus could not authenticate with the configured LLM provider. An administrator must update its API key."
        )
    if "connection refused" in detail or "connecterror" in detail or "timed out" in detail:
        return "Janus cannot reach the configured LLM provider. Check the provider URL and service availability."
    return "Janus could not complete this response because its LLM provider failed. Please try again shortly."
