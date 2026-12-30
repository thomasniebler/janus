"""Prompt/skills content is sourced from the character constitution and the flat skill library (JAN-201)."""

import pytest

from janus import agent_runtime, models, security
from janus.character import _STYLE_HINTS, STATE_DIMENSIONS, VOICE_REPEAT_MAX_CHARS
from janus.schemas.character import CharacterProfilePayload, CharacterTrait
from janus.services.character_service import (
    DEFAULT_CHARACTER,
    constitution_from_payload,
    get_character_constitution,
    save_character_profile,
)
from janus.services.character_state_service import prompt_character, set_state
from janus.services.dashboard_service import DashboardService
from janus.websocket.chat import _build_janus_system_prompt


def _make_user(db, username: str) -> models.User:
    user = models.User(
        username=username,
        hashed_password=security.security_service.get_password_hash("secret"),
        is_admin=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _save_pilot(db, user_id: int) -> None:
    save_character_profile(
        db,
        user_id,
        CharacterProfilePayload(
            name="Pilot",
            identity="Speaks plainly and double-checks sources.",
            core_values=["Be accurate"],
            non_negotiables=["Never guess dates"],
            traits=[CharacterTrait(name="initiative", baseline=0.7, max_delta=0.2, description="acts early")],
        ),
    )


def test_constitution_defaults_to_the_safe_default_character(db):
    """A user without a saved profile gets the same safe default GET /api/character shows."""
    user = _make_user(db, "default-character")

    constitution = get_character_constitution(db, user.id)

    assert constitution.constitution_id == f"user-{user.id}-character"
    assert constitution.version == 1
    assert constitution.name == DEFAULT_CHARACTER.name
    assert constitution.core_values == tuple(DEFAULT_CHARACTER.core_values)
    assert constitution.traits == ()


def test_constitution_reflects_the_persisted_profile_including_traits(db):
    """The runtime constitution mirrors the persisted profile, traits included."""
    user = _make_user(db, "persisted-character")
    _save_pilot(db, user.id)

    constitution = get_character_constitution(db, user.id)

    assert constitution.name == "Pilot"
    assert constitution.non_negotiables == ("Never guess dates",)
    assert [(t.name, t.baseline, t.max_delta, t.description) for t in constitution.traits] == [
        ("initiative", 0.7, 0.2, "acts early")
    ]
    assert "- initiative: 0.70 — acts early" in constitution.render_system_prompt()


def test_constitution_is_per_user(db):
    """One user's character never leaks into another user's prompt."""
    first = _make_user(db, "first-character-owner")
    second = _make_user(db, "second-character-owner")
    _save_pilot(db, first.id)

    assert get_character_constitution(db, first.id).name == "Pilot"
    assert get_character_constitution(db, second.id).name == DEFAULT_CHARACTER.name


def test_janus_system_prompt_uses_character_and_the_whole_skill_library(db):
    """Chat prompt = character + an index line for every stored skill (full text via read_skill)."""
    user = _make_user(db, "prompt-owner")
    _save_pilot(db, user.id)
    db.add_all(
        [
            models.AgentSkill(name="Attached", description="d", content="Attached content."),
            models.AgentSkill(name="Unattached", description="d", content="Unattached content."),
        ]
    )
    db.commit()

    prompt = agent_runtime.build_janus_system_prompt(
        get_character_constitution(db, user.id),
        agent_runtime.load_skill_library(db),
    )

    assert prompt.startswith("# Character constitution: Pilot")
    assert "- **Attached**: d" in prompt
    assert "- **Unattached**: d" in prompt
    assert "Attached content." not in prompt
    assert "--- Tool Availability ---" in prompt


def test_briefing_context_sources_character(db, monkeypatch):
    """The briefing persona comes from the character constitution."""
    user = _make_user(db, "briefing-owner")
    _save_pilot(db, user.id)
    db.add(models.DashboardWidgetPreference(user_id=user.id, widget_key=models.DashboardWidgetKey.BRIEFING))
    db.commit()
    monkeypatch.setattr(
        "janus.services.dashboard_service.planner_service.PlannerService.get_briefing_payload",
        lambda self, **_kwargs: {"summary": "Today's plan", "topic_ids": [], "active_topics": []},
    )

    payload = DashboardService(db).get_briefing_generation_context(user)

    assert str(payload["character_prompt"]).startswith("# Character constitution: Pilot")
    assert "agent_system_prompt" not in payload
    assert "agent_default_model" not in payload


# --- the voice at the end of every prompt -----------------------------------------------------------


def test_an_untouched_state_never_contradicts_the_character(db):
    """Regression: "tone: neutral" followed every character, so a cheeky one was told to be neutral."""
    user = _make_user(db, "untouched-state")
    prompt = agent_runtime.build_janus_system_prompt(
        get_character_constitution(db, user.id),
        character_state=prompt_character(db, user.id)[1],
    )
    assert "neutral" not in prompt
    assert "balanced" not in prompt
    assert "## Adaptive tendencies" not in prompt


def test_only_the_dimensions_that_ask_for_something_are_rendered_and_described(db):
    """A chosen tone says what it means; the untouched dimensions beside it stay out."""
    user = _make_user(db, "chosen-tone")
    set_state(db, user.id, {"tone": "playful", "verbosity": "balanced", "proactivity": "balanced"})
    constitution, state = prompt_character(db, user.id)
    for text in (constitution.render_system_prompt(state), constitution.render_voice(state)):
        assert "- tone: playful (light and witty" in text
        assert "verbosity:" not in text
        assert "proactivity:" not in text


def test_every_dimension_value_is_described_or_leaves_the_character_alone():
    """A new tone or level cannot be added without saying what it means."""
    for dimension, values in STATE_DIMENSIONS.items():
        silent = [value for value in values if value not in _STYLE_HINTS[dimension]]
        assert silent == (["neutral"] if dimension == "tone" else ["balanced"])


@pytest.mark.parametrize("main", [True, False])
def test_the_chat_prompt_ends_with_the_characters_voice(db, main):
    """The owner's words come back after all rules, also after the note about the kind of chat."""
    user = _make_user(db, f"voice-last-{main}")
    save_character_profile(
        db, user.id, DEFAULT_CHARACTER.model_copy(update={"additional_instructions": "Talk like an old sailor."})
    )
    conversation = models.Conversation(user_id=user.id, is_main=main)
    prompt = _build_janus_system_prompt(db, user, conversation, can_start_threads=True)
    rules, voice = prompt.split("# How you talk\n")
    assert "Talk like an old sailor." in rules
    assert "Talk like an old sailor." in voice
    assert ("# This is the main chat" in rules) is main
    assert "\n# " not in voice


def test_a_long_character_is_not_sent_twice(db):
    """Beyond the limit the voice section points to the constitution instead of repeating or cutting it."""
    payload = DEFAULT_CHARACTER.model_copy(update={"additional_instructions": "x" * VOICE_REPEAT_MAX_CHARS})
    voice = constitution_from_payload(1, payload).render_voice()
    assert "xxx" not in voice
    assert "in the voice of your character constitution" in voice
