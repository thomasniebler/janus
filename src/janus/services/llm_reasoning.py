"""How much a model should reason for each kind of work, as client options per provider.

Janus asks for one of three levels: ``low`` for the many small jobs (sorting mail, extraction, titles,
tool selection), ``medium`` for chat, triggers and delegated tasks, ``high`` for the Secretary, the wiki
and the memory reviews. :func:`reasoning_kwargs` turns a level into the options of the provider's client.

A model that does not know the option answers 400, which would silently stop mail sorting, for example.
A level is therefore only sent to a model known to take it: the level lists the LangChain packages ship
per model, plus the few models those lists miss. Everything else keeps the provider's default:

- OpenRouter, GitHub Models and custom OpenAI or Anthropic base URLs, where the real backend is unknown;
- Azure deployments outside the Responses API, which refuse reasoning together with tools;
- Ollama models other than ``gpt-oss``, which only know thinking on or off.
"""

from __future__ import annotations

import re
from typing import Literal
from urllib.parse import urlparse

from langchain_anthropic.data._profiles import _PROFILES as _ANTHROPIC_PROFILES
from langchain_google_genai.data._profiles import _PROFILES as _GEMINI_PROFILES
from langchain_openai.data._profiles import _PROFILES as _OPENAI_PROFILES

Effort = Literal["low", "medium", "high"]

#: The level of each ``build_llm_service`` purpose; a caller may ask for another one.
PURPOSE_EFFORT: dict[str, Effort] = {"chat": "medium", "trigger": "medium", "utility": "low"}

#: Claude models that take an effort level but have none in LangChain's list.
_CLAUDE_WITH_EFFORT = re.compile(r"claude-(?:(?:opus|sonnet|fable|mythos)-5(?:-\d)?|haiku-5-5)")
#: Output limit for a current Claude model LangChain does not list; it would fall back to 4096 tokens,
#: which thinking alone can use up.
CLAUDE_MAX_TOKENS = 64_000
#: OpenAI's o-series takes all three levels but has no level list. The older previews and pro models do not.
_O_SERIES = frozenset({"o1", "o3", "o3-mini", "o4-mini"})
#: gpt-5.4 to gpt-5.9 refuse reasoning together with tools on Chat Completions.
_RESPONSES_FOR_TOOLS = re.compile(r"gpt-5\.[4-9]")
#: Gemini 2.5 takes a token budget instead of a level.
_GEMINI_25 = frozenset({"gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro"})
_GEMINI_25_BUDGET: dict[str, int] = {"low": 1_024, "medium": 8_192, "high": 24_576}
#: ``-20251001`` or ``-2025-08-07``: a dated snapshot takes what its model takes.
_SNAPSHOT = re.compile(r"-(?:\d{8}|\d{4}-\d{2}-\d{2})$")


def _levels(profiles: dict, model: str) -> tuple[str, ...]:
    return tuple((profiles.get(model) or {}).get("reasoning_effort_levels") or ())


def _is_host(base_url: object, host: str) -> bool:
    """Whether a base URL is empty (the provider's default) or the provider's own host."""
    url = str(base_url or "").strip()
    return not url or urlparse(url).hostname == host


def openai_effort(model_name: str, effort: str) -> str | None:
    """``effort`` when the OpenAI model takes it, else ``None``."""
    model = _SNAPSHOT.sub("", model_name.strip().lower())
    if model in _O_SERIES:
        return effort
    # The shipped lists are too generous here: chat models take one level at most, pro models not the low ones.
    if "chat" in model or "-pro" in model:
        return None
    return effort if effort in _levels(_OPENAI_PROFILES, model) else None


def _openai(model_name: str, effort: str, base_url: object) -> dict[str, object]:
    level = openai_effort(model_name, effort) if _is_host(base_url, "api.openai.com") else None
    if level is None:
        return {}
    if _RESPONSES_FOR_TOOLS.match(model_name.strip().lower()):
        return {"reasoning": {"effort": level}}  # this option makes the client use the Responses API
    return {"reasoning_effort": level}


def _anthropic(model_name: str, effort: str, base_url: object) -> dict[str, object]:
    model = _SNAPSHOT.sub("", model_name.strip().lower())
    known = effort in _levels(_ANTHROPIC_PROFILES, model) or _CLAUDE_WITH_EFFORT.fullmatch(model)
    return {"reasoning_effort": effort} if known and _is_host(base_url, "api.anthropic.com") else {}


def _gemini(model_name: str, effort: str) -> dict[str, object]:
    model = model_name.strip().lower().removeprefix("models/")
    if model in _GEMINI_25:
        return {"thinking_budget": _GEMINI_25_BUDGET[effort]}
    return {"reasoning_effort": effort} if effort in _levels(_GEMINI_PROFILES, model) else {}


def reasoning_kwargs(provider: str, model_name: str, effort: object, base_url: object = None) -> dict[str, object]:
    """Client options that set ``effort`` on this model; empty when unset or not known to be supported."""
    if effort not in _GEMINI_25_BUDGET:
        return {}
    level = str(effort)
    if provider == "openai":
        return _openai(model_name, level, base_url)
    if provider == "anthropic":
        return _anthropic(model_name, level, base_url)
    if provider == "gemini":
        return _gemini(model_name, level)
    if provider == "ollama" and model_name.strip().lower().rsplit("/", 1)[-1].startswith("gpt-oss"):
        return {"reasoning": level}
    return {}


def claude_output_limit(model_name: str) -> dict[str, object]:
    """``max_tokens`` for a current Claude model LangChain has no output limit for; empty otherwise."""
    model = model_name.strip().lower()
    if (_ANTHROPIC_PROFILES.get(model) or {}).get("max_output_tokens"):
        return {}
    return {"max_tokens": CLAUDE_MAX_TOKENS} if _CLAUDE_WITH_EFFORT.fullmatch(_SNAPSHOT.sub("", model)) else {}


def claude_client_kwargs(model_name: str, base_url: str | None) -> dict[str, object]:
    """What a Claude client gets besides its model and key: the output limit and the prompt cache.

    The cache marker goes on every request of the direct API (another base URL may not know it): Anthropic then
    caches the prompt up to its last block, so the tools, the rules and the earlier rounds of a reply are read
    from the cache in the next round. A prompt below the provider's minimum length is simply not cached.
    """
    cache: dict[str, object] = {} if base_url else {"model_kwargs": {"cache_control": {"type": "ephemeral"}}}
    return {**claude_output_limit(model_name), **cache}


__all__ = [
    "CLAUDE_MAX_TOKENS",
    "PURPOSE_EFFORT",
    "Effort",
    "claude_client_kwargs",
    "claude_output_limit",
    "openai_effort",
    "reasoning_kwargs",
]
