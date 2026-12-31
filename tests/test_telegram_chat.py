"""Chat with Janus over Telegram: the linked chat is one more window on ordinary conversations. A fake Bot API."""

import asyncio
import dataclasses
import threading
import time
from datetime import timedelta

import httpx
import pytest
from langchain_core.tools import StructuredTool

import janus.database as db_module
import janus.llm_service as llm_mod
from janus import config, models, security
from janus.services import chat_questions, chat_threads, live_chats, speech, telegram_service
from janus.time_utils import utcnow
from janus.websocket import telegram_chat
from janus.websocket.thread_runner import ThreadRunner

# The polling thread, the event loop and the test each need a connection of their own.
pytestmark = pytest.mark.usefixtures("file_database")

WAIT = 10
CHAT = 42


class Bot:
    """The fake Bot API, and the user's side of the linked chat."""

    def __init__(self, session_factory):
        """Read updates through ``session_factory``."""
        self.calls: list[tuple[str, dict]] = []
        self.fail_next = 0
        #: Called while a message is on its way to the user.
        self.on_send = lambda text: None
        self._sessions = session_factory
        self._ids = iter(range(1, 1000))

    def api(self, _token, method, payload=None, *, timeout=15.0):
        """Answer one Bot API method."""
        if method == "sendMessage" and self.fail_next:
            self.fail_next -= 1
            raise telegram_service.TelegramError("Telegram could not be reached")
        self.calls.append((method, payload or {}))
        if method == "sendMessage":
            self.on_send(payload["text"])
        return {"file_path": "voice/file_1.oga"} if method == "getFile" else {}

    def update(self, **update) -> str:
        """Telegram delivers an update to the polling worker."""
        with self._sessions() as db:
            result = telegram_service.handle_update(db, db.query(models.TelegramBot).one(), update)
            db.commit()
        return result

    def write(self, text="", chat=CHAT, **extra) -> str:
        """The user writes in the chat."""
        message = {"message_id": next(self._ids), "chat": {"id": chat, "type": "private"}, "text": text, **extra}
        return self.update(message=message)

    def press(self, data, chat=CHAT, message_id=7) -> str:
        """The user presses a button."""
        return self.update(
            callback_query={"id": "cb", "data": data, "message": {"message_id": message_id, "chat": {"id": chat}}}
        )

    def texts(self) -> list[str]:
        """What the user got to read."""
        return [payload["text"] for method, payload in list(self.calls) if method == "sendMessage"]

    def notes(self) -> list[str]:
        """Answers to button presses."""
        return [payload["text"] for method, payload in list(self.calls) if method == "answerCallbackQuery"]

    def buttons(self) -> dict[str, str]:
        """Label and data of the buttons of the newest message that has some."""
        rows = [p["reply_markup"]["inline_keyboard"][0] for m, p in list(self.calls) if p.get("reply_markup")]
        return {button["text"]: button["callback_data"] for button in rows[-1]}


def _wait_until(check):
    deadline = time.monotonic() + WAIT
    while not (value := check()):
        assert time.monotonic() < deadline, "condition not reached"
        time.sleep(0.02)
    return value


class _Model:
    """Answers ``done: <message>``; a held message waits for its release, and ``tool`` runs for "use the tool"."""

    def __init__(self):
        self.held: dict[str, threading.Event] = {}
        self.seen: list[tuple[str, int]] = []


@pytest.fixture
def model(monkeypatch, testing_session_local):
    """The scripted chat model."""
    script = _Model()
    monkeypatch.setattr(db_module, "SessionLocal", testing_session_local)
    monkeypatch.setattr(llm_mod.LLMService, "__init__", lambda self, **_kw: None)

    async def stream(self, system_prompt, tools, history, user_msg, **_kwargs):
        text = user_msg.split("\n\n(The user writes from Telegram")[0]
        script.seen.append((user_msg, len(history)))
        yield "Well, "
        deadline = time.monotonic() + WAIT
        while text in script.held and not script.held[text].is_set() and time.monotonic() < deadline:
            await asyncio.sleep(0.01)
        if text == "fail":
            raise RuntimeError("model gone")
        yield f"done: {text}"

    async def title(self, msg):
        return f"About {msg}"

    monkeypatch.setattr(llm_mod.LLMService, "stream_agent_chat", stream)
    monkeypatch.setattr(llm_mod.LLMService, "generate_conversation_title", title)
    yield script
    for event in script.held.values():
        event.set()


@pytest.fixture
def owner(db) -> models.User:
    """A user whose linked bot has the chat switched on."""
    user = models.User(username="tg", hashed_password=security.security_service.get_password_hash("pw"))
    db.add(user)
    db.commit()
    db.add(
        models.TelegramBot(
            user_id=user.id,
            encrypted_token=security.security_service.encrypt("1:a"),
            bot_username="b",
            chat_id=str(CHAT),
            chat_enabled=True,
        )
    )
    db.commit()
    return user


@pytest.fixture
def bot(model, owner, monkeypatch, testing_session_local):
    """The bot, with its chats running on an event loop of their own."""
    fake = Bot(testing_session_local)
    monkeypatch.setattr(telegram_service, "_api", fake.api)
    monkeypatch.setattr(telegram_chat, "SEND_RETRY_SECONDS", 0.01)
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(telegram_service, "chat_bridge", telegram_chat.TelegramChats(loop))
    # Not the runner an app of an earlier test left behind: its loop and database are not this test's.
    monkeypatch.setattr(chat_threads, "runner", ThreadRunner(loop))
    yield fake
    for event in model.held.values():
        event.set()

    async def finish():
        others = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        await asyncio.wait(others, timeout=WAIT) if others else None

    asyncio.run_coroutine_threadsafe(finish(), loop).result(WAIT + 1)
    loop.call_soon_threadsafe(loop.stop)
    thread.join(WAIT)
    loop.close()


def _chats(db) -> list[tuple[str | None, list[str]]]:
    db.expire_all()
    return [
        (chat.title, [message.content for message in chat.messages])
        for chat in db.query(models.Conversation).order_by(models.Conversation.id)
    ]


def test_a_message_is_answered_in_the_main_chat(bot, model, db):
    """The next message continues it, with its history; it is the chat the app opens with."""
    assert bot.write("hello") == "chat"
    _wait_until(lambda: bot.texts() == ["Well, done: hello"])
    assert ("sendMessage", {"chat_id": "42", "text": "Well, done: hello", **telegram_service._NO_PREVIEW}) in bot.calls
    _wait_until(lambda: _chats(db) == [("Main chat", ["hello", "Well, done: hello"])])
    bot.write("again")
    _wait_until(lambda: len(bot.texts()) == 2)
    assert _chats(db)[0][1] == ["hello", "Well, done: hello", "again", "Well, done: again"]
    assert db.query(models.Conversation).one().unread is False
    assert "writes from Telegram" in model.seen[1][0] and model.seen[1][1] == 1


def test_messages_sent_while_janus_works_wait_and_too_many_are_refused(bot, model, db):
    """All land in the main chat, in order; none is dropped silently."""
    model.held["first"] = threading.Event()
    for text in ["first", "2", "3", "4", "5", "6"]:
        bot.write(text)
    _wait_until(lambda: any("send this again" in text for text in bot.texts()))
    model.held["first"].set()
    _wait_until(lambda: "Well, done: 5" in bot.texts())
    assert [text for text in bot.texts() if text.startswith("Well")] == [
        f"Well, done: {text}" for text in ["first", "2", "3", "4", "5"]
    ]
    assert len(_chats(db)) == 1


def test_new_starts_a_thread_that_does_not_wait_for_the_main_chat(bot, model, db):
    """Threads over Telegram are as independent as in the app; /main leads back."""
    model.held["slow"] = threading.Event()
    bot.write("slow")
    _wait_until(lambda: model.seen)
    bot.write("/new")
    bot.write("quick")
    _wait_until(lambda: "Well, done: quick" in bot.texts())
    model.held["slow"].set()
    _wait_until(lambda: "Well, done: slow" in bot.texts())
    assert [messages[0] for _title, messages in _chats(db)] == ["slow", "quick"]
    current = db.query(models.TelegramBot).one().conversation_id
    thread = db.get(models.Conversation, current)
    assert thread.messages[0].content == "quick" and thread.parent_id is not None
    bot.write("/main")
    bot.write("back")
    _wait_until(lambda: len(_chats(db)[0][1]) == 4)
    assert _chats(db)[0][1][2] == "back"


def test_a_thread_is_left_after_a_while_unless_it_still_waits_for_the_user(bot, db, owner):
    """Whoever writes hours later means the main chat, but the answer to a waiting question still arrives."""
    waiting, _row = _asked(db, owner)
    long_ago = utcnow() - telegram_service.CHATTING_WINDOW - timedelta(minutes=1)
    db.query(models.TelegramBot).update({"conversation_id": waiting})
    db.query(models.Conversation).filter_by(id=waiting).update({"updated_at": long_ago})
    db.commit()
    bot.write("paid")
    _wait_until(lambda: "Well, done: paid" in bot.texts())
    db.query(models.Conversation).filter_by(id=waiting).update({"updated_at": long_ago})
    db.commit()
    bot.write("something else")
    _wait_until(lambda: "Well, done: something else" in bot.texts())
    chats = dict(_chats(db))
    assert "something else" in chats["Main chat"] and chats["Bill"][-2:] == ["paid", "Well, done: paid"]


def test_stop_ends_the_reply(bot, model, db):
    """/stop works like the app's Stop; without a reply it says so."""
    bot.write("/stop")
    _wait_until(lambda: bot.texts() == ["Nothing is running."])
    model.held["long"] = threading.Event()
    bot.write("long")
    _wait_until(lambda: _chats(db) and live_chats.activities(db.query(models.User).one().id))
    bot.write("/stop")
    _wait_until(lambda: "_Stopped._" in bot.texts()[-1])


def test_a_failure_is_told_and_the_next_message_works(bot, db):
    """The user is never left without an answer."""
    bot.write("fail")
    _wait_until(lambda: any(text.startswith("That did not work") for text in bot.texts()))
    bot.write("hello")
    _wait_until(lambda: "Well, done: hello" in bot.texts())


def test_a_reply_is_sent_again_when_telegram_hiccups(bot):
    """One failed send does not lose the reply."""
    bot.fail_next = 1
    bot.write("hello")
    _wait_until(lambda: bot.texts() == ["Well, done: hello"])


def test_strangers_and_a_switched_off_chat_reach_nothing(bot, model, db):
    """Only the linked chat talks to Janus, and only while the owner wants it to."""
    assert bot.write("hello", chat=666) == "ignored"
    assert bot.press("open:1", chat=666) == "ignored"
    db.query(models.TelegramBot).update({"chat_enabled": False})
    db.commit()
    assert bot.write("hello") == "event"
    assert bot.press("open:1") == "ignored"
    assert model.seen == [] and bot.calls == []


def test_a_message_sent_while_the_last_reply_goes_out_is_answered(bot):
    """The socket of the first message has already left then, and would never read the next one."""

    def write_back(text):
        if text == "Well, done: one":
            bot.write("two")
            time.sleep(0.2)  # the first reply is still being sent when the second message is handled

    bot.on_send = write_back
    bot.write("one")
    _wait_until(lambda: "Well, done: two" in bot.texts())


def test_the_answer_here_button_and_a_reply_switch_the_conversation(bot, db, owner):
    """Both lead to the conversation of the message, if it is the user's own."""
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    mine, reply, foreign = (
        models.Conversation(user_id=user.id, title=title, origin="janus", unread=True)
        for user, title in ((owner, "Mine"), (owner, "Reply"), (other, "Foreign"))
    )
    db.add_all([mine, reply, foreign])
    db.commit()
    ids = [mine.id, reply.id, foreign.id]

    bot.press(f"open:{ids[2]}")
    bot.press(f"open:{ids[0]}")
    _wait_until(lambda: set(bot.notes()) == {"This chat no longer exists.", "Your next message goes to: Mine"})
    bot.write("to mine")
    _wait_until(lambda: "Well, done: to mine" in bot.texts())

    def answer(conversation_id, text):
        markup = {"inline_keyboard": [[{"text": "Answer here", "callback_data": f"open:{conversation_id}"}]]}
        bot.write(text, reply_to_message={"message_id": 1, "reply_markup": markup})
        _wait_until(lambda: f"Well, done: {text}" in bot.texts())

    answer(ids[1], "to reply")
    answer(ids[2], "not foreign")
    chats = dict(_chats(db))
    assert chats["Mine"][0] == "to mine" and chats["Foreign"] == []
    assert chats["Reply"][::2] == ["to reply", "not foreign"]
    assert db.get(models.Conversation, ids[1]).unread is False


def _asked(db, user, title="Bill"):
    message = models.ConversationMessage(role=models.MessageRole.ASSISTANT, content="It is due on Friday.")
    chat_questions.add_question(message, title, ["Paid", "Remind me"])
    conversation = models.Conversation(user_id=user.id, title=title, origin="janus", unread=True, messages=[message])
    db.add(conversation)
    db.commit()
    return conversation.id, message.ui_blocks[0].id


def test_the_answer_buttons_answer_and_skip_the_question(bot, model, db, owner):
    """An answer runs in its conversation; Skip only settles it, with no model call; a second press does nothing."""
    other = models.User(username="other", hashed_password="x")
    db.add(other)
    db.commit()
    (paid, paid_row), (skipped, skipped_row) = _asked(db, owner), _asked(db, owner, "Dentist")
    (_foreign, foreign_row) = _asked(db, other, "Foreign")

    bot.press(f"answer:{foreign_row}:0")
    bot.press(f"answer:{skipped_row}:")
    _wait_until(lambda: set(bot.notes()) == {"This question no longer exists.", "Skipped."})
    assert model.seen == []

    bot.press(f"answer:{paid_row}:0")
    _wait_until(lambda: any("done:" in text and "Bill: Paid" in text for text in bot.texts()))
    bot.press(f"answer:{paid_row}:1")
    _wait_until(lambda: "You already answered this." in bot.notes())
    assert len(model.seen) == 1
    db.expire_all()
    rows = {row.id: (row.answered_at is not None, row.answer) for row in db.query(models.ConversationUIBlock)}
    assert rows == {paid_row: (True, "Paid"), skipped_row: (True, None), foreign_row: (False, None)}
    assert not db.get(models.Conversation, paid).unread and not db.get(models.Conversation, skipped).unread


@pytest.fixture
def risky(monkeypatch):
    """A tool that needs approval, called by the model for "use the tool"; returns what ran."""
    ran: list[str] = []

    def send_it(text: str) -> str:
        ran.append(text)
        return "sent"

    from janus.websocket import chat as chat_module

    original = chat_module.RuntimeAdapter.prepare_step

    def prepare(self, **kwargs):
        prepared = original(self, **kwargs)
        tool = StructuredTool.from_function(func=send_it, name="send_it", description="Send.")
        entry = next(entry for entry in self.registry.entries() if entry.confirmation == "required")
        gated = kwargs["approval_gate"](tool, entry, prepared.call_log, prepared.trace)
        return dataclasses.replace(prepared, tools=[gated])

    monkeypatch.setattr(chat_module.RuntimeAdapter, "prepare_step", prepare)

    async def stream(self, system_prompt, tools, history, user_msg, **_kwargs):
        yield "I would send this."
        text = "x" * 5000 if user_msg.startswith("long") else "Hi Bob"
        call = {"type": "tool_call", "id": f"call-{len(history)}", "name": "send_it", "args": {"text": text}}
        result = await asyncio.to_thread(tools[0].invoke, call)
        yield "Sent." if "BLOCKED" not in str(result.content) else "Not sent."

    monkeypatch.setattr(llm_mod.LLMService, "stream_agent_chat", stream)
    return ran


def test_a_risky_tool_asks_with_its_full_arguments_and_runs_once(bot, risky):
    """Allow runs exactly what was shown, a second press does nothing, and the buttons go away."""
    bot.write("use the tool")
    _wait_until(lambda: len(bot.texts()) == 2)
    assert bot.texts()[0] == "I would send this." and '"text": "Hi Bob"' in bot.texts()[1]
    assert risky == []
    allow = bot.buttons()["Approve"]
    bot.press(allow, message_id=55)
    bot.press(allow, message_id=55)
    _wait_until(lambda: bot.texts()[-1] == "Sent." and len(bot.notes()) == 2)
    assert risky == ["Hi Bob"]
    assert sorted(bot.notes()) == ["Approved.", "This no longer waits for an answer."]
    assert ("editMessageReplyMarkup", {"chat_id": "42", "message_id": 55}) in bot.calls


def test_deny_refuses_the_call(bot, risky):
    """Nothing runs, and Janus says so."""
    bot.write("use the tool")
    _wait_until(lambda: len(bot.texts()) == 2)
    bot.press(bot.buttons()["Deny"])
    _wait_until(lambda: bot.texts()[-1] == "Not sent.")
    assert risky == [] and bot.notes() == ["Denied."]


def test_a_late_press_still_answers(bot, risky, db, monkeypatch):
    """The reply went on without an answer; the buttons keep working, once."""
    monkeypatch.setattr(config.settings, "chat_tool_approval_timeout_seconds", 0.1)
    bot.write("use the tool")
    # The reply and the buttons race once nobody waits any more.
    _wait_until(lambda: "Not sent." in bot.texts() and any(p.get("reply_markup") for _method, p in list(bot.calls)))
    assert db.query(models.ChatApproval).count() == 1
    deny = bot.buttons()["Deny"]
    bot.press(deny)
    _wait_until(lambda: bot.notes() == ["Denied."])
    bot.press(deny)
    _wait_until(lambda: len(bot.notes()) == 2)
    assert bot.notes()[1] == "This no longer waits for an answer."
    # Janus goes on by itself (the scripted model asks again, and nothing runs).
    _wait_until(lambda: len(_chats(db)[0][1]) == 3)
    assert risky == []


def test_a_call_too_long_to_show_cannot_be_allowed_in_telegram(bot, risky):
    """Nobody approves what they cannot see."""
    bot.write("long one")
    _wait_until(lambda: any("Open Janus" in text for text in bot.texts()) or bot.texts()[-1:] == ["Not sent."])
    assert not any(payload.get("reply_markup") for _method, payload in bot.calls)
    bot.write("/stop")
    _wait_until(lambda: "Not sent." in "".join(bot.texts()) or "Stopped" in bot.texts()[-1])
    assert risky == []


def test_a_voice_message_is_transcribed_in_context_and_echoed(bot, db, monkeypatch):
    """The user sees what was understood; without a provider the bot says what to do."""
    voice = {"file_id": "abc", "mime_type": "audio/ogg", "file_size": 5}
    assert bot.write(voice=voice) == "ignored"
    assert "choose who recognises speech" in bot.texts()[0]

    db.query(models.Settings).delete()
    db.add(models.Settings(speech_provider="local", speech_base_url="http://whisper/v1"))
    db.commit()
    urls = []

    def download(url, timeout):
        urls.append(url)
        return httpx.Response(200, content=b"OggS")

    monkeypatch.setattr(telegram_service.httpx, "get", download)
    heard = []
    monkeypatch.setattr(
        speech, "transcribe", lambda _settings, audio, mime, _hints: heard.append((audio, mime)) or "Hallo"
    )
    assert bot.write(voice=voice) == "chat"
    _wait_until(lambda: "Well, done: Hallo" in bot.texts())
    assert "🎤 Hallo" in bot.texts() and heard == [(b"OggS", "audio/ogg")]
    assert urls[0].endswith("/file/bot1:a/voice/file_1.oga")


def test_split_text_cuts_between_paragraphs_and_loses_nothing():
    """Long replies arrive in readable parts."""
    text = "\n\n".join(["word " * 100] * 20).strip()
    parts = telegram_chat.split_text(text, 1000)
    assert all(len(part) <= 1000 for part in parts) and len(parts) > 5
    assert " ".join(" ".join(parts).split()) == " ".join(text.split())
    assert telegram_chat.split_text("x" * 2500, 1000) == ["x" * 1000, "x" * 1000, "x" * 500]
    assert telegram_chat.split_text("  ") == []
