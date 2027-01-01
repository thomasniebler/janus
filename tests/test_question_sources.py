"""The registry behind "Waiting for you" and the action inbox: one registration reaches both lists."""

import pytest
from thread_fixtures import user as user

from janus.schemas.waiting import WaitingItem
from janus.services import question_sources, waiting_list
from janus.services.inbox_service import InboxError, InboxService
from janus.services.question_sources import DeviceSide, Question, QuestionSource
from janus.time_utils import utcnow


def _only(monkeypatch, *sources):
    monkeypatch.setattr(question_sources, "_SOURCES", {source.kind: source for source in sources})


def _mail(title="Reply to Ada"):
    return Question(
        WaitingItem(kind="mail", id=7, title=title, detail="ada@example.com", created_at=utcnow(), open_url="/emails"),
        device_title="Ada waits for a reply",
    )


def test_a_registered_source_reaches_the_page_and_the_devices(db, user, monkeypatch):
    """Neither list names its sources: what is registered is listed, worded for a device where the source says so."""
    done = []
    _only(
        monkeypatch,
        QuestionSource(
            "mail",
            lambda db, user, asked_in: [_mail()],
            device=DeviceSide("conversation", ("mark_read",), lambda db, user, item_id: done.append(item_id) or True),
        ),
    )

    assert [(item.kind, item.title) for item in waiting_list.of(db, user).items] == [("mail", "Reply to Ada")]
    inbox = InboxService(db).list_items(user)
    assert [(i.kind, i.id, i.title, i.summary, i.risk, i.actions) for i in inbox] == [
        ("conversation", 7, "Ada waits for a reply", "ada@example.com", "low", ["mark_read"])
    ]
    InboxService(db).act(user, "conversation", 7, "mark_read")
    assert done == [7]


def test_a_source_without_a_device_side_stays_in_the_web_app(db, user, monkeypatch):
    """Devices hear nothing of it and can act on nothing."""
    _only(monkeypatch, QuestionSource("mail", lambda db, user, asked_in: [_mail()]))

    assert len(waiting_list.of(db, user).items) == 1
    assert InboxService(db).list_items(user) == []
    with pytest.raises(InboxError):
        InboxService(db).act(user, "mail", 7, "dismiss")


def test_blocking_sources_come_first_and_tell_the_others_where_they_asked(db, user, monkeypatch):
    """A calm source gets the conversations that already have a blocking item."""
    seen = []
    asking = WaitingItem(
        kind="question",
        id=1,
        title="Which train?",
        created_at=utcnow(),
        open_url="/chat?conversation=5",
        is_blocking=True,
        thread={"id": 5, "title": "Trip"},
    )
    _only(
        monkeypatch,
        QuestionSource("mail", lambda db, user, asked_in: seen.append(set(asked_in)) or [_mail()]),
        QuestionSource("question", lambda db, user, asked_in: [Question(asking)], blocking=True),
    )

    assert [item.kind for item in waiting_list.of(db, user).items] == ["question", "mail"]
    assert seen == [{5}]


def test_a_kind_registers_once(monkeypatch):
    """A second source for a kind is a mistake, not an override."""
    _only(monkeypatch)
    source = QuestionSource("mail", lambda db, user, asked_in: [])
    question_sources.register(source)

    with pytest.raises(ValueError, match="already registered"):
        question_sources.register(source)


def test_the_shipped_sources_cover_every_kind_a_device_knows():
    """Every inbox kind of the API has a source, and every action a device may take can be run."""
    from janus.schemas.inbox import InboxKind  # noqa: PLC0415
    from janus.services import waiting_sources  # noqa: F401, PLC0415 - registers the sources

    devices = [source.device for source in question_sources.sources() if source.device is not None]
    assert {device.kind for device in devices} == set(InboxKind.__args__)
    assert all(device.act is not None for device in devices if device.actions)
    assert {d.kind for d in devices if not d.actions} == {"chat_approval", "peer_question", "trigger_proposal"}
