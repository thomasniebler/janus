"""The one place that turns a chat session's events into frames and back (websocket/chat_frames.py)."""

import re
from pathlib import Path

import pytest

from janus.websocket import chat_frames
from janus.websocket.chat_frames import Kind

SOURCE = Path(__file__).resolve().parents[1] / "src" / "janus"

FRAMES = [
    ("Hello, ", Kind.TEXT),
    ("__CONVERSATION_ID__:7", Kind.CONVERSATION),
    ('__TOOL_SELECTION__:{"tools": []}', Kind.TOOL_SELECTION),
    ("__START__", Kind.START),
    ("__END__", Kind.END),
    ("__STOPPED__", Kind.STOPPED),
    ("__ERROR__:a &lt;b&gt;", Kind.ERROR),
    ('__RESUME__:{"running": false}', Kind.RESUME),
    ('__USER_MESSAGE__:{"id": 1}', Kind.USER_MESSAGE),
    ('__STEERED__:{"mode": "next"}', Kind.STEERED),
    ('__TOOL_EVENT__:{"call_id": "c"}', Kind.TOOL_EVENT),
    ('__TOOL_HISTORY__:{"call_id": "c"}', Kind.TOOL_HISTORY),
    ("__TOOL_CALL__:search", Kind.LEGACY_TOOL_MARKER),
    ("__TOOL_RESULT__:search", Kind.LEGACY_TOOL_MARKER),
    ('__PLAN_EVENT__:{"step": 1}', Kind.PLAN_EVENT),
    ('__TOOL_APPROVAL__:{"call_id": "c"}', Kind.TOOL_APPROVAL),
    ('__UI_ACTION__:{"id": 1}', Kind.UI_ACTION),
    ('__UI_BLOCK__:{"type": "table"}', Kind.UI_BLOCK),
    ('__UI_INTROSPECT__:{"id": 1}', Kind.UI_INTROSPECT),
]


@pytest.mark.parametrize(("frame", "kind"), FRAMES)
def test_every_frame_is_read_as_its_kind_and_written_back_unchanged(frame, kind):
    """Parsing loses nothing: the event's frame is the frame it came from."""
    event = chat_frames.parse(frame)

    assert event.kind is kind
    assert event.frame == frame
    assert event.is_reply_text is (kind is Kind.TEXT)


def test_every_kind_has_a_frame_here():
    """A kind nobody can parse would be a frame some client has to guess at."""
    assert {kind for _frame, kind in FRAMES} == set(Kind)


def test_the_builders_write_what_the_clients_know():
    """The session's own events keep their wire form, and an error's text survives the escaping."""
    assert chat_frames.conversation(7).frame == "__CONVERSATION_ID__:7"
    assert chat_frames.start().frame == "__START__"
    assert chat_frames.end().frame == "__END__"
    assert chat_frames.stopped().frame == "__STOPPED__"
    assert chat_frames.tool_selection({"tools": []}).data == {"tools": []}
    assert chat_frames.resume({"running": True}).data == {"running": True}
    assert chat_frames.user_message({"id": 3}).frame == '__USER_MESSAGE__:{"id": 3}'
    failed = chat_frames.error("a <b> & c")
    assert failed.frame == "__ERROR__:a &lt;b&gt; &amp; c"
    assert chat_frames.parse(failed.frame).message == "a <b> & c"


def test_text_that_only_looks_like_a_frame_stays_text():
    """Reply text is never mistaken for a control frame, and the other way round."""
    assert chat_frames.parse("__START__ing").kind is Kind.TEXT
    assert chat_frames.parse("__NOT_A_FRAME__:x").kind is Kind.TEXT
    assert chat_frames.parse("").kind is Kind.TEXT


def test_no_chat_frame_is_invented_outside_the_codec():
    """Every ``__NAME__`` literal the chat modules write is a frame the codec can read."""
    known = {re.match(r"__[A-Z_]+__", frame).group() for frame, kind in FRAMES if kind is not Kind.TEXT}
    written = set()
    for path in sorted((SOURCE / "websocket").glob("chat*.py")) + [SOURCE / "websocket" / "telegram_chat.py"]:
        code = re.sub(r'"""[\s\S]*?"""', "", path.read_text(encoding="utf-8"))
        written |= set(re.findall(r"[\"'](__[A-Z_]+__)", code))

    assert written <= known, sorted(written - known)
