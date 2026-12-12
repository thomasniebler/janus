"""Builds the configured LangChain ``Embeddings`` provider (JAN-241).

Embeddings are off until an admin sets ``Settings.embedding_provider``. The
provider reuses the stored, Fernet-encrypted API key and base URL of the chat
provider with the same name, so there is no second credential to manage.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from langchain_core.embeddings import Embeddings
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_ollama import OllamaEmbeddings
from langchain_openai import OpenAIEmbeddings

from janus import llm_service, models, security

#: Providers that can embed, and the model suggested when none is set.
DEFAULT_EMBEDDING_MODELS = {
    models.LLMProvider.OLLAMA.value: "nomic-embed-text",
    models.LLMProvider.OPENAI.value: "text-embedding-3-small",
    models.LLMProvider.GEMINI.value: "gemini-embedding-001",
}

#: Hard deadline for one embedding call, in seconds. Enforced by
#: ``DeadlineEmbeddings`` because not every provider SDK honours a timeout option.
EMBEDDING_TIMEOUT_SECONDS = 30

#: Most embedding calls that may be running at once, process-wide. A call
#: abandoned after its deadline keeps its thread until the provider answers, so
#: without this cap a persistent outage would pile up threads and connections.
MAX_OUTSTANDING_EMBEDDING_CALLS = 8
_outstanding_calls = threading.BoundedSemaphore(MAX_OUTSTANDING_EMBEDDING_CALLS)

#: Texts are truncated to this many characters before embedding; facts and
#: topics are short, so this only guards against pathological input.
MAX_EMBEDDING_INPUT_CHARS = 8000


class EmbeddingConfigError(ValueError):
    """Raised when the configured embedding provider cannot be built."""


@dataclass(frozen=True)
class EmbeddingChoice:
    """The configured embedding provider and model."""

    provider: str
    model: str

    @property
    def key(self) -> str:
        """The ``provider/model`` string stored on every vector row."""
        return f"{self.provider}/{self.model}"


def normalize_embedding_choice(provider: str | None, model: str | None) -> EmbeddingChoice | None:
    """Validates a provider/model pair; ``None``/empty provider disables embeddings.

    A provider without a model gets that provider's suggested model. Raises
    ``EmbeddingConfigError`` for a provider that cannot embed.
    """
    cleaned_provider = (provider or "").strip().lower()
    if not cleaned_provider:
        return None
    if cleaned_provider not in DEFAULT_EMBEDDING_MODELS:
        supported = ", ".join(sorted(DEFAULT_EMBEDDING_MODELS))
        raise EmbeddingConfigError(f"embedding_provider must be one of: {supported} (or empty to disable)")
    cleaned_model = (model or "").strip() or DEFAULT_EMBEDDING_MODELS[cleaned_provider]
    return EmbeddingChoice(provider=cleaned_provider, model=cleaned_model)


def configured_choice(settings: models.Settings | None) -> EmbeddingChoice | None:
    """Returns the stored embedding choice, or ``None`` when embeddings are off or invalid."""
    if settings is None:
        return None
    try:
        return normalize_embedding_choice(settings.embedding_provider, settings.embedding_model)
    except EmbeddingConfigError:
        return None


def _decrypt(value: str | None) -> str | None:
    return security.security_service.decrypt(value) if value else None


class EmbeddingTimeoutError(TimeoutError):
    """Raised when an embedding call exceeds its deadline."""


def _call_with_deadline[T](func: Callable[[], T], timeout: float) -> T:
    """Runs ``func`` on a daemon thread and gives up after ``timeout`` seconds.

    The abandoned call keeps running until the provider answers or the process
    exits, but the caller gets an ``EmbeddingTimeoutError`` instead of hanging.
    Once ``MAX_OUTSTANDING_EMBEDDING_CALLS`` calls are running (abandoned ones
    included), further calls fail at once instead of starting another thread.
    """
    if not _outstanding_calls.acquire(blocking=False):
        raise EmbeddingTimeoutError("too many embedding calls are still outstanding; the provider looks unresponsive")
    outcome: dict[str, object] = {}

    def run() -> None:
        try:
            outcome["value"] = func()
        except BaseException as exc:  # re-raised in the caller below
            outcome["error"] = exc
        finally:
            _outstanding_calls.release()

    worker = threading.Thread(target=run, name="embedding-call", daemon=True)
    try:
        worker.start()
    except BaseException:
        _outstanding_calls.release()
        raise
    worker.join(timeout)
    if worker.is_alive():
        raise EmbeddingTimeoutError(f"embedding call timed out after {timeout:g}s")
    error = outcome.get("error")
    if isinstance(error, BaseException):
        raise error
    return outcome["value"]  # type: ignore[return-value]


class DeadlineEmbeddings(Embeddings):
    """Wraps an ``Embeddings`` client so every call fails after a fixed deadline."""

    def __init__(self, inner: Embeddings, timeout: float = EMBEDDING_TIMEOUT_SECONDS) -> None:
        """Wraps ``inner``; every call is abandoned after ``timeout`` seconds."""
        self._inner = inner
        self._timeout = timeout

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embeds ``texts`` or raises ``EmbeddingTimeoutError``."""
        return _call_with_deadline(lambda: self._inner.embed_documents(texts), self._timeout)

    def embed_query(self, text: str) -> list[float]:
        """Embeds ``text`` or raises ``EmbeddingTimeoutError``."""
        return _call_with_deadline(lambda: self._inner.embed_query(text), self._timeout)


def build_embeddings(settings: models.Settings, choice: EmbeddingChoice) -> Embeddings:
    """Builds the LangChain ``Embeddings`` client for ``choice`` from stored credentials.

    Every call on the returned client is bounded by ``EMBEDDING_TIMEOUT_SECONDS``.
    """
    return DeadlineEmbeddings(_build_provider_embeddings(settings, choice))


def _build_provider_embeddings(settings: models.Settings, choice: EmbeddingChoice) -> Embeddings:
    if choice.provider == models.LLMProvider.OPENAI.value:
        api_key = _decrypt(settings.openai_api_key)
        if not api_key:
            raise EmbeddingConfigError("OpenAI embeddings need an OpenAI API key in the LLM settings.")
        return OpenAIEmbeddings(
            model=choice.model,
            api_key=api_key,
            base_url=settings.openai_base_url or None,
            request_timeout=EMBEDDING_TIMEOUT_SECONDS,
            max_retries=1,
            # Skips tiktoken's token-length pre-check, which downloads its
            # encoding files on first use and breaks offline installs.
            check_embedding_ctx_length=False,
        )
    if choice.provider == models.LLMProvider.GEMINI.value:
        api_key = _decrypt(settings.gemini_api_key)
        if not api_key:
            raise EmbeddingConfigError("Google embeddings need a Gemini API key in the LLM settings.")
        model_name = choice.model if choice.model.startswith("models/") else f"models/{choice.model}"
        return GoogleGenerativeAIEmbeddings(
            model=model_name,
            google_api_key=api_key,
        )
    if choice.provider == models.LLMProvider.OLLAMA.value:
        client_kwargs = {
            **llm_service._ollama_client_kwargs(_decrypt(settings.ollama_api_key)),
            "timeout": EMBEDDING_TIMEOUT_SECONDS,
        }
        return OllamaEmbeddings(
            model=choice.model,
            base_url=llm_service._normalize_ollama_base_url(settings.ollama_base_url or "http://localhost:11434"),
            client_kwargs=client_kwargs,
        )
    raise EmbeddingConfigError(f"unsupported embedding provider: {choice.provider}")


def prepare_text(text: str) -> str:
    """Truncates one text to the embedding input limit."""
    return text[:MAX_EMBEDDING_INPUT_CHARS]
