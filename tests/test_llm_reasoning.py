"""Tests for the reasoning level each surface asks for and what each provider's client sends."""

import pytest

from janus import builtin_triggers, llm_service, models, security
from janus.services import llm_provider_clients
from janus.services.llm_reasoning import CLAUDE_MAX_TOKENS, claude_output_limit, reasoning_kwargs


@pytest.mark.parametrize(
    ("provider", "model", "effort", "expected"),
    [
        ("anthropic", "claude-opus-5", "high", {"reasoning_effort": "high"}),
        ("anthropic", "claude-opus-5-6", "low", {"reasoning_effort": "low"}),
        ("anthropic", "claude-haiku-5-5", "medium", {"reasoning_effort": "medium"}),
        ("anthropic", "claude-haiku-4-5-20251001", "low", {}),
        ("anthropic", "claude-sonnet-4-5", "low", {}),
        ("openai", "gpt-4o-mini", "low", {}),
        ("openai", "gpt-5.1", "low", {"reasoning_effort": "low"}),
        ("openai", "gpt-5.1-2025-11-13", "low", {"reasoning_effort": "low"}),
        ("openai", "gpt-5.4", "medium", {"reasoning": {"effort": "medium"}}),
        ("openai", "gpt-5-chat-latest", "low", {}),
        ("openai", "gpt-5-pro", "low", {}),
        ("openai", "o3", "high", {"reasoning_effort": "high"}),
        ("openai", "o1-mini", "high", {}),
        ("gemini", "gemini-2.5-flash", "low", {"thinking_budget": 1_024}),
        ("gemini", "models/gemini-2.5-pro", "high", {"thinking_budget": 24_576}),
        ("gemini", "gemini-3-pro-preview", "medium", {}),
        ("gemini", "gemini-3-pro-preview", "high", {"reasoning_effort": "high"}),
        ("ollama", "gpt-oss:20b", "low", {"reasoning": "low"}),
        ("ollama", "llama3:latest", "low", {}),
        ("openrouter", "anthropic/claude-opus-5", "high", {}),
        ("github_models", "openai/gpt-5", "high", {}),
        ("anthropic", "claude-opus-5", None, {}),
    ],
)
def test_a_level_is_only_sent_to_models_that_take_it(provider, model, effort, expected):
    """Unknown models keep the provider's default instead of failing every request with a 400."""
    assert reasoning_kwargs(provider, model, effort) == expected


@pytest.mark.parametrize(
    ("provider", "model"),
    [("openai", "gpt-5.1"), ("anthropic", "claude-opus-5")],
)
def test_a_custom_base_url_gets_no_level(provider, model):
    """What a proxy forwards to is unknown."""
    assert reasoning_kwargs(provider, model, "high", "https://proxy.example/v1") == {}
    assert reasoning_kwargs(provider, model, "high", f"https://api.{provider}.com") != {}


def _settings(db, **values) -> None:
    db.add(models.Settings(**values))
    db.commit()


def _secret(value: str = "key") -> str:
    return security.security_service.encrypt(value)


def test_the_request_to_claude_carries_the_level_and_room_to_answer(db):
    """LangChain does not know Opus 5.6 yet and would cut its answers off after 4096 tokens."""
    _settings(
        db,
        llm_provider=models.LLMProvider.ANTHROPIC,
        anthropic_model="claude-opus-5-6",
        anthropic_api_key=_secret(),
    )
    service = llm_service.build_llm_service(db, None, purpose="utility")
    payload = service.llm._get_request_payload("hi")
    assert payload["output_config"] == {"effort": "low"}
    assert payload["max_tokens"] == CLAUDE_MAX_TOKENS
    assert "thinking" not in payload or payload["thinking"]["type"] == "adaptive"


def test_known_claude_models_keep_their_listed_output_limit(db):
    """Only a model without a listed limit gets ours."""
    assert claude_output_limit("claude-opus-5") == {}
    assert claude_output_limit("claude-haiku-4-5") == {}
    assert claude_output_limit("claude-3-opus-20240229") == {}


def test_openai_uses_the_responses_api_only_where_tools_need_it(db):
    """gpt-5.4 refuses reasoning with tools on Chat Completions; gpt-5.1 does not."""
    _settings(db, llm_provider=models.LLMProvider.OPENAI, openai_model="gpt-5.1", openai_api_key=_secret())
    tool = {"type": "function", "function": {"name": "f", "parameters": {"type": "object", "properties": {}}}}
    payload = llm_service.build_llm_service(db, None, purpose="chat").llm._get_request_payload("hi", tools=[tool])
    assert payload["reasoning_effort"] == "medium"
    assert "messages" in payload

    choice = llm_service.ModelChoice(model="gpt-5.4")
    payload = llm_service.build_llm_service(db, choice, purpose="chat").llm._get_request_payload("hi", tools=[tool])
    assert payload["reasoning"] == {"effort": "medium"}
    assert "input" in payload


def test_azure_gets_a_level_only_on_the_responses_route(db, monkeypatch):
    """Azure refuses function tools together with reasoning on Chat Completions."""
    monkeypatch.setattr(
        "janus.services.azure_deployment_models.deployment_model", lambda endpoint, deployment, key: deployment
    )
    settings = models.Settings(
        azure_openai_endpoint="https://unit.openai.azure.com",
        azure_openai_auth_mode="api_key",
        azure_openai_api_key=_secret(),
    )

    def client(model: str):
        return llm_provider_clients.build_azure_openai(settings, {"reasoning_effort": "high"}, model, {})

    assert client("gpt-6-luna").reasoning_effort == "high"
    assert client("gpt-5").reasoning_effort is None


def test_each_surface_asks_for_its_level(db, monkeypatch):
    """Small jobs think little, chat and triggers a medium amount; a caller or the choice can raise it."""
    levels = []
    monkeypatch.setattr(
        llm_service, "LLMService", lambda settings_override, db: levels.append(settings_override["reasoning_effort"])
    )
    build = llm_service.build_llm_service
    for purpose in ("utility", "chat", "trigger"):
        build(db, None, purpose=purpose)
    build(db, llm_service.ModelChoice(effort="high"), purpose="trigger")
    build(db, llm_service.ModelChoice("openai", "gpt-5"), purpose="utility", effort="high")
    assert levels == ["low", "medium", "medium", "high", "high"]


def test_only_the_secretary_raises_the_level_of_its_runs():
    """The other built-ins that run the agent loop keep the trigger level."""
    raised = {spec.key: spec.effort for spec in builtin_triggers.BUILTINS.values() if spec.effort}
    assert raised == {builtin_triggers.BUILTIN_SECRETARY: "high"}


def test_requests_to_the_anthropic_api_ask_for_the_prompt_cache(db):
    """The marker makes Anthropic cache tools, rules and the earlier rounds of a reply."""
    _settings(
        db,
        llm_provider=models.LLMProvider.ANTHROPIC,
        anthropic_model="claude-sonnet-5",
        anthropic_api_key=_secret(),
    )
    service = llm_service.build_llm_service(db, None, purpose="chat")

    assert service.llm._get_request_payload("hi")["cache_control"] == {"type": "ephemeral"}


def test_another_endpoint_that_speaks_the_anthropic_api_gets_no_cache_marker(db):
    """A proxy or compatible server may refuse a field it does not know."""
    _settings(
        db,
        llm_provider=models.LLMProvider.ANTHROPIC,
        anthropic_model="claude-sonnet-5",
        anthropic_api_key=_secret(),
        anthropic_base_url="https://claude.example.test",
    )
    service = llm_service.build_llm_service(db, None, purpose="chat")

    assert "cache_control" not in service.llm._get_request_payload("hi")
