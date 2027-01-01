"""Tests for skill suggestions from repeated tool sequences (JAN-407)."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest

from janus import models, security, time_utils
from janus.services import skill_library_match, skill_proposer


def _user(db, name="skill-user") -> models.User:
    user = models.User(username=name, hashed_password=security.security_service.get_password_hash("secret"))
    db.add(user)
    db.commit()
    return user


def _turn(db, user, tools, *, title="Weekly report", days_ago=1, request=None, conversation=None):
    """One chat turn whose assistant message called ``tools`` in order, after the user's ``request``."""
    when = time_utils.utcnow() - timedelta(days=days_ago)
    conversation = conversation or models.Conversation(user_id=user.id, title=title)
    db.add(conversation)
    db.flush()
    if request is not None:
        db.add(
            models.ConversationMessage(conversation_id=conversation.id, role=models.MessageRole.USER, content=request)
        )
        db.flush()
    message = models.ConversationMessage(
        conversation_id=conversation.id, role=models.MessageRole.ASSISTANT, content="ok"
    )
    db.add(message)
    db.flush()
    for position, name in enumerate(tools):
        db.add(
            models.ConversationToolCall(
                message_id=message.id,
                position=position,
                call_id=f"c{position}",
                tool_name=name,
                phase="done",
                created_at=when,
            )
        )
    db.commit()


def test_a_sequence_in_five_chats_is_suggested_with_examples_and_a_brief(db):
    """Five chats with the same chain make one suggestion; its brief names the chain and the chats."""
    user = _user(db)
    for title in ("Report A", "Report B", "Report C", "Report D", "Report E"):
        _turn(db, user, ["search_mail", "read_email", "create_task"], title=title)
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.tools == ("search_mail", "read_email", "create_task")
    assert suggestion.turns == suggestion.chats == 5
    assert suggestion.examples == ["Report A", "Report B", "Report C"]
    assert "search_mail -> read_email -> create_task" in suggestion.brief
    assert suggestion.optional == (False, False, False)
    assert suggestion.requests == [] and suggestion.intent is None and suggestion.extends is None


def test_four_chats_are_not_enough_and_old_ones_are_ignored(db):
    """Below the threshold, or outside the window, nothing is suggested."""
    user = _user(db)
    for _ in range(4):
        _turn(db, user, ["a", "b"])
    _turn(db, user, ["a", "b"], days_ago=skill_proposer.WINDOW_DAYS + 5)
    assert skill_proposer.suggestions(db, user.id) == []


def test_repeating_a_routine_in_one_chat_counts_once(db):
    """Ten requests in one chat are not a habit; the same routine in four more chats makes it one."""
    user = _user(db)
    chat = models.Conversation(user_id=user.id, title="Long chat")
    for days_ago in range(1, 11):
        _turn(db, user, ["a", "b"], conversation=chat, days_ago=days_ago)
    assert skill_proposer.suggestions(db, user.id) == []
    for _ in range(4):
        _turn(db, user, ["a", "b"])
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert (suggestion.chats, suggestion.turns) == (5, 14)


def test_each_day_in_the_main_chat_counts_as_a_chat(db):
    """The main chat never ends, so what repeats there over several days still counts, but once per day."""
    user = _user(db)
    main = models.Conversation(user_id=user.id, title="Main chat", is_main=True)
    for days_ago in (1, 1, 2, 3, 4):
        _turn(db, user, ["a", "b"], conversation=main, days_ago=days_ago)
    assert skill_proposer.suggestions(db, user.id) == []
    _turn(db, user, ["a", "b"], conversation=main, days_ago=5)
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert (suggestion.chats, suggestion.turns) == (5, 6)


def test_a_contained_chain_folds_into_the_longer_one_even_when_it_is_more_frequent(db):
    """x->y in 7 chats and x->y->z in 5 make one suggestion: x->y, often followed by z, seen in 7 chats."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["x", "y", "z"])
    for _ in range(2):
        _turn(db, user, ["x", "y"])
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.tools == ("x", "y", "z")
    assert suggestion.optional == (False, False, True)
    assert suggestion.chats == 7
    assert "x -> y (often followed by z)" in suggestion.brief


def test_chaining_routines_join_into_one_longer_routine(db):
    """Runs longer than MAX_LENGTH are seen as overlapping grams; they join back into one routine."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["a", "b", "c", "d", "e"])
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.tools == ("a", "b", "c", "d", "e")
    assert suggestion.chats == 5


def test_routines_that_only_share_a_middle_step_stay_apart(db):
    """a->b->c and x->b->d share only b, so they are two routines."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["a", "b", "c"])
        _turn(db, user, ["x", "b", "d"])
    tools = sorted(s.tools for s in skill_proposer.suggestions(db, user.id))
    assert tools == [("a", "b", "c"), ("x", "b", "d")]


def test_repeating_one_tool_is_not_a_routine(db):
    """The same tool twice in a row is not offered as a routine."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search", "search"])
    assert skill_proposer.suggestions(db, user.id) == []


def test_a_call_recorded_in_several_phases_counts_once(db):
    """Rows sharing a call id (start, then done) are one call, so a -> a is never formed from them."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["a", "b"])
        message_id = db.query(models.ConversationMessage).order_by(models.ConversationMessage.id.desc()).first().id
        db.add(
            models.ConversationToolCall(message_id=message_id, position=5, call_id="c0", tool_name="a", phase="start")
        )
        db.commit()
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.tools == ("a", "b")


def test_other_users_turns_never_count(db):
    """Suggestions come from the user's own conversations only."""
    owner, other = _user(db, "owner"), _user(db, "other")
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, other, ["a", "b"])
    assert skill_proposer.suggestions(db, owner.id) == []
    assert len(skill_proposer.suggestions(db, other.id)) == 1


def test_dismissed_suggestions_stay_hidden_for_the_cooldown(db):
    """A dismissed pattern is hidden, and comes back once the cooldown has passed."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["a", "b"])
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    skill_proposer.dismiss(db, user.id, suggestion.key)
    db.commit()
    assert skill_proposer.suggestions(db, user.id) == []
    row = db.query(models.SkillSuggestionDismissal).one()
    row.dismissed_at = (time_utils.utcnow() - timedelta(days=skill_proposer.DISMISS_DAYS + 1)).replace(tzinfo=None)
    db.commit()
    assert [s.key for s in skill_proposer.suggestions(db, user.id)] == [suggestion.key]


def test_suggestions_carry_the_users_own_requests_as_intent(db):
    """The user message before each turn becomes a short request excerpt, shown and handed to the designer."""
    user = _user(db)
    long_request = "please " + "very " * 60 + "long request"
    for request in (
        "Turn the invoice mails into tasks",
        "Same for the new invoices\n\nthanks",
        long_request,
        "More",
        "And more",
    ):
        _turn(db, user, ["search_mail", "create_task"], request=request)
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.requests[:2] == ["Turn the invoice mails into tasks", "Same for the new invoices thanks"]
    assert len(suggestion.requests[2]) == skill_proposer.REQUEST_CHARS and suggestion.requests[2].endswith("…")
    assert '"Turn the invoice mails into tasks"' in suggestion.brief
    assert "shared goal behind these requests" in suggestion.brief


def test_the_request_is_the_latest_user_message_before_the_turn(db):
    """In a conversation with several user messages, each turn gets the one right before it."""
    user = _user(db)
    for index in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "create_task"], request=f"ask {index}")
    conversation = db.query(models.Conversation).first()
    db.add(models.ConversationMessage(conversation_id=conversation.id, role=models.MessageRole.USER, content="later"))
    db.commit()
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.requests == ["ask 0", "ask 1", "ask 2"]


def _skill(db, name, content, description="A skill"):
    db.add(models.AgentSkill(name=name, description=description, content=content))
    db.commit()
    return db.query(models.AgentSkill).filter_by(name=name).one()


def test_a_routine_a_library_skill_already_covers_is_not_suggested(db):
    """A skill naming every tool of the routine, in order, covers it."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "read_email", "create_task"])
    _skill(
        db, "invoice-triage", "1. Call `search_mail`.\n2. Open each hit with read_email.\n3. create_task per invoice."
    )
    assert skill_proposer.suggestions(db, user.id) == []


def test_a_routine_that_grows_a_library_skill_is_offered_as_an_extension(db):
    """A skill naming part of the routine is offered for extension, and the brief says so."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "read_email", "create_task"])
    skill = _skill(db, "mail-reading", "Use search_mail, then read_email for the details.")
    _skill(db, "unrelated", "Use create_task, then search_mail.")  # wrong order: no match beyond one tool
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.extends == skill_proposer.SkillRef(id=skill.id, name="mail-reading")
    assert 'existing skill "mail-reading"' in suggestion.brief


def test_tool_names_match_as_whole_words_only(db):
    """`search_mail_v2` does not mention `search_mail`."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "read_email"])
    _skill(db, "other", "Use search_mail_v2 and then read_email_raw.")
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.extends is None


def test_the_brief_fits_the_design_assistant_limit(db):
    """Long titles and requests never push the brief past the designer's 2000-character goal limit."""
    user = _user(db)
    for index in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "create_task"], title="t" * 80 + str(index), request="r" * 500 + str(index))
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert len(suggestion.brief) <= skill_proposer.BRIEF_CHARS


class _FakeLLM:
    def __init__(self, answer):
        self.answer = answer
        self.prompts: list[str] = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        if isinstance(self.answer, Exception):
            raise self.answer
        return SimpleNamespace(content=self.answer)


def _fake_llm(monkeypatch, answer) -> _FakeLLM:
    fake = _FakeLLM(answer)
    monkeypatch.setattr(skill_proposer.llm_service, "LLMService", lambda **_: SimpleNamespace(llm=fake))
    return fake


def test_intents_are_written_once_and_cached(db, monkeypatch):
    """One model call writes the missing intent lines; the next call and the list reuse the cache."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "create_task"], request="Turn invoice mails into tasks")
    fake = _fake_llm(monkeypatch, '```json\n{"r1": "  Turn invoice mails into planner tasks.  "}\n```')
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert skill_proposer.generate_intents(db, user.id) == {suggestion.key: "Turn invoice mails into planner tasks"}
    db.commit()
    assert len(fake.prompts) == 1 and '"Turn invoice mails into tasks"' in fake.prompts[0]
    assert skill_proposer.generate_intents(db, user.id) == {suggestion.key: "Turn invoice mails into planner tasks"}
    assert len(fake.prompts) == 1
    (listed,) = skill_proposer.suggestions(db, user.id)
    assert listed.intent == "Turn invoice mails into planner tasks"
    assert listed.brief.startswith("Goal (as Janus understood it): Turn invoice mails into planner tasks.")


def test_intents_expire_with_the_window(db, monkeypatch):
    """A cached line older than the window is written again."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "create_task"])
    _fake_llm(monkeypatch, '{"r1": "Old goal"}')
    skill_proposer.generate_intents(db, user.id)
    db.commit()
    row = db.query(models.SkillSuggestionIntent).one()
    row.created_at = (time_utils.utcnow() - timedelta(days=skill_proposer.WINDOW_DAYS + 1)).replace(tzinfo=None)
    db.commit()
    assert skill_proposer.suggestions(db, user.id)[0].intent is None
    _fake_llm(monkeypatch, '{"r1": "New goal"}')
    assert list(skill_proposer.generate_intents(db, user.id).values()) == ["New goal"]
    db.commit()
    assert db.query(models.SkillSuggestionIntent).one().intent == "New goal"


@pytest.mark.parametrize("answer", [ValueError("no model configured"), "not json", '["r1"]', '{"r1": 3}'])
def test_without_a_usable_model_answer_no_intent_is_stored(db, monkeypatch, answer):
    """A missing model, a failing call or an unusable answer leaves the suggestions without intent."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "create_task"])
    _fake_llm(monkeypatch, answer)
    assert skill_proposer.generate_intents(db, user.id) == {}
    assert db.query(models.SkillSuggestionIntent).count() == 0


# --- API -------------------------------------------------------------------------------------


@pytest.fixture
def auth_client(client, db):
    """A cookie-authenticated client with CSRF configured."""
    _user(db, "skill-api-user")
    response = client.post("/api/auth/login", json={"username": "skill-api-user", "password": "secret"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]
    return client


def test_api_lists_and_dismisses_suggestions(auth_client, db):
    """GET lists the user's suggestions (not shadowed by /api/skills/{id}); POST dismiss hides one."""
    user = db.query(models.User).filter_by(username="skill-api-user").one()
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["list_events", "draft_reply"])
    listed = auth_client.get("/api/skills/suggestions")
    assert listed.status_code == 200, listed.text
    (row,) = listed.json()
    assert row["tools"] == ["list_events", "draft_reply"] and row["chats"] == 5 and "list_events" in row["brief"]
    assert auth_client.post("/api/skills/suggestions/dismiss", json={"key": row["key"]}).status_code == 204
    assert auth_client.get("/api/skills/suggestions").json() == []


def test_api_returns_routine_details_and_writes_intents(auth_client, db, monkeypatch):
    """The list carries optional steps, requests and the library match; POST intents fills the intent."""
    user = db.query(models.User).filter_by(username="skill-api-user").one()
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["list_events", "draft_reply", "send_reply"], request="Answer the invite")
    _skill(db, "replies", "Call draft_reply, then send_reply.")
    (row,) = auth_client.get("/api/skills/suggestions").json()
    assert row["optional"] == [False, False, False] and row["requests"] == ["Answer the invite"]
    assert row["extends"]["name"] == "replies" and row["intent"] is None
    _fake_llm(monkeypatch, '{"r1": "Answer meeting invites"}')
    response = auth_client.post("/api/skills/suggestions/intents")
    assert response.status_code == 200, response.text
    assert response.json() == {"intents": {row["key"]: "Answer meeting invites"}}
    assert auth_client.get("/api/skills/suggestions").json()[0]["intent"] == "Answer meeting invites"


def test_deleting_a_user_removes_their_cached_intents_and_dismissals(auth_client, db, monkeypatch):
    """A later user that reuses the id never sees the deleted user's request-derived goal lines."""
    admin = db.query(models.User).filter_by(username="skill-api-user").one()
    admin.is_admin = True
    gone = _user(db, "skill-gone")
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, gone, ["search_mail", "create_task"], request="private request")
    _fake_llm(monkeypatch, '{"r1": "Private goal"}')
    skill_proposer.generate_intents(db, gone.id)
    skill_proposer.dismiss(db, gone.id, "other-key")
    db.commit()
    gone_id = gone.id
    assert auth_client.delete("/api/auth/users/skill-gone").status_code == 200
    db.expire_all()
    assert db.query(models.SkillSuggestionIntent).filter_by(user_id=gone_id).count() == 0
    assert db.query(models.SkillSuggestionDismissal).filter_by(user_id=gone_id).count() == 0


# --- Provenance: the routines a skill was drafted from (#41) ------------------------------------


def test_recording_a_routine_keeps_only_the_longest_overlapping_ones(db):
    """A contained routine adds nothing, a containing one replaces, and only the latest few are kept."""
    skill = _skill(db, "recorded", "Some steps.")
    skill_library_match.record_source(skill, ["a", "b"])
    skill_library_match.record_source(skill, ["a", "b", "c"])
    skill_library_match.record_source(skill, ["b", "c"])
    assert skill.source_routines == [["a", "b", "c"]]
    for index in range(skill_library_match.MAX_RECORDED_ROUTINES + 2):
        skill_library_match.record_source(skill, [f"x{index}", f"y{index}"])
    assert len(skill.source_routines) == skill_library_match.MAX_RECORDED_ROUTINES
    assert skill.source_routines[-1] == [
        f"x{skill_library_match.MAX_RECORDED_ROUTINES + 1}",
        f"y{skill_library_match.MAX_RECORDED_ROUTINES + 1}",
    ]


def test_a_skill_drafted_from_a_routine_covers_it_whatever_its_text_says(db):
    """The recorded routine counts even when the skill's text describes the steps without naming the tools."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "read_email", "create_task"])
    skill = _skill(db, "invoice-triage", "Find the invoice mails, read them, and file one task each.")
    skill_library_match.record_source(skill, ["search_mail", "read_email", "create_task"])
    db.commit()
    assert skill_proposer.suggestions(db, user.id) == []


def test_recorded_routines_take_precedence_over_tool_names_in_the_text(db):
    """A skill with recorded routines is matched by them only, so naming tools in passing no longer counts."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "read_email"])
    skill = _skill(db, "calendar", "Unlike search_mail and read_email, this skill is about the calendar.")
    skill_library_match.record_source(skill, ["list_events", "draft_reply"])
    db.commit()
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.tools == ("search_mail", "read_email") and suggestion.extends is None


def test_a_routine_growing_a_recorded_one_offers_that_skill_for_extension(db):
    """A routine sharing a recorded stretch of at least two tools extends the skill it was recorded on."""
    user = _user(db)
    for _ in range(skill_proposer.MIN_CHATS):
        _turn(db, user, ["search_mail", "read_email", "create_task"])
    skill = _skill(db, "mail-reading", "Read the mails that matter.")
    skill_library_match.record_source(skill, ["search_mail", "read_email"])
    db.commit()
    (suggestion,) = skill_proposer.suggestions(db, user.id)
    assert suggestion.extends == skill_proposer.SkillRef(id=skill.id, name="mail-reading")


def test_api_records_the_routine_on_create_and_extend(auth_client, db):
    """Creating from a suggestion records its routine; extending adds one; detail returns them."""
    admin = db.query(models.User).filter_by(username="skill-api-user").one()
    admin.is_admin = True
    db.commit()
    created = auth_client.post(
        "/api/skills",
        json={
            "name": "mail-reading",
            "description": "d",
            "content": "c",
            "source_tools": ["search_mail", "read_email"],
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["source_routines"] == [["search_mail", "read_email"]]
    skill_id = created.json()["id"]
    updated = auth_client.put(
        f"/api/skills/{skill_id}", json={"content": "c2", "source_tools": ["list_events", "draft_reply"]}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["source_routines"] == [["search_mail", "read_email"], ["list_events", "draft_reply"]]
    plain = auth_client.put(f"/api/skills/{skill_id}", json={"content": "c3"})
    assert plain.json()["source_routines"] == [["search_mail", "read_email"], ["list_events", "draft_reply"]]
    assert auth_client.get(f"/api/skills/{skill_id}").json()["source_routines"] == plain.json()["source_routines"]


@pytest.mark.parametrize("tools", [["only_one"], [f"t{i}" for i in range(9)], ["", "b"]])
def test_api_rejects_a_routine_that_is_not_two_to_eight_named_tools(auth_client, db, tools):
    """``source_tools`` is validated like the routines suggestions produce."""
    admin = db.query(models.User).filter_by(username="skill-api-user").one()
    admin.is_admin = True
    db.commit()
    response = auth_client.post(
        "/api/skills", json={"name": "bad-routine", "description": "d", "content": "c", "source_tools": tools}
    )
    assert response.status_code == 422
