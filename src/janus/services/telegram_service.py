"""Telegram bot connector (JAN-405): the user's own bot, linked to the user's own chat.

The user creates a bot with @BotFather and gives Janus its token. Janus checks it
(``getMe``), stores it Fernet-encrypted, and shows a one-time pairing code. The
user sends ``/start <code>`` to the bot from their own Telegram; that chat
becomes the only one Janus listens to and writes to. Everyone else is ignored.

* **Inbound:** a supervised worker (``workers/telegram.py``) long-polls
  ``getUpdates`` and calls :func:`handle_update`. With the chat switched on
  (``chat_enabled``), text and voice messages and button presses from the linked
  chat go to :data:`chat_bridge` (``websocket/telegram_chat.py``). Otherwise a text
  message emits ``telegram.message_received`` for the bot's owner, as untrusted
  event data like every event.
* **Outbound:** :func:`send_to_owner` sends text to the linked chat only, at
  most :data:`MAX_SENT_PER_DAY` messages a day (the ``telegram.notify`` tool and
  urgent conversations, :func:`announce_conversation`). Link previews are off: Telegram
  would fetch the address, and with it anything a message smuggled into it.

Telegram's Bot API base URL is a setting (``telegram_api_base_url``) so the e2e
backend can use a local fake.
"""

from __future__ import annotations

import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import httpx
from sqlalchemy import or_
from sqlalchemy.orm import Session

from janus import config, models, security, time_utils, trigger_definition_service
from janus.services import chat_questions, notification_gate
from janus.trigger_events import TriggerEvent

logger = logging.getLogger(__name__)

POLL_TIMEOUT_SECONDS = 25
MAX_TEXT_CHARS = 4000
MAX_SENT_PER_DAY = 20
#: The gate's name for this channel.
CHANNEL = "telegram"
MAX_BODY_CHARS = 4000
MAX_VOICE_BYTES = 15 * 1024 * 1024
#: How long after its last message a conversation still counts as going on.
CHATTING_WINDOW = timedelta(minutes=30)
#: ``callback_data`` of the button that moves the linked chat to a conversation.
OPEN_PREFIX = "open:"
#: ``callback_data`` of an answer: ``answer:<question row>:<option>``, with no option for Skip.
ANSWER_PREFIX = "answer:"
#: Text of a conversation Janus started that is shown in Telegram; the rest is in the app.
MAX_ANNOUNCED_CHARS = 3500
_NO_PREVIEW = {"link_preview_options": {"is_disabled": True}}
_TOKEN_CHARS = set("0123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-")


class ChatBridge(Protocol):
    """Chat over Telegram, provided by the web layer; called from the polling thread."""

    def message(self, user_id: int, text: str, *, conversation_id: int | None = None) -> None:
        """The user wrote ``text``, in ``conversation_id`` when they answered a message of that conversation."""
        ...

    def button(self, user_id: int, data: str, callback_id: str, message_id: int | None) -> None:
        """The user pressed the button carrying ``data`` under message ``message_id``."""
        ...


#: Set at startup by the app that serves chat; ``None`` in a process without one.
chat_bridge: ChatBridge | None = None

_TOKEN_IN_URL = re.compile(r"/bot[0-9]+:[A-Za-z0-9_-]+")


class _RedactBotTokens(logging.Filter):
    """Redact bot tokens from log records: the Bot API puts the token in the URL path, and httpx logs URLs at INFO."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if _TOKEN_IN_URL.search(message):
            record.msg, record.args = _TOKEN_IN_URL.sub("/bot<redacted>", message), ()
        return True


def _install_log_redaction() -> None:
    for name in ("httpx", "httpcore"):
        target = logging.getLogger(name)
        if not any(isinstance(existing, _RedactBotTokens) for existing in target.filters):
            target.addFilter(_RedactBotTokens())


_install_log_redaction()


class TelegramError(ValueError):
    """A Telegram request refused or failed."""


def _api(token: str, method: str, payload: dict[str, Any] | None = None, *, timeout: float = 15.0) -> Any:
    """Call one Bot API method and return its ``result``."""
    base = config.settings.telegram_api_base_url.rstrip("/")
    try:
        response = httpx.post(f"{base}/bot{token}/{method}", json=payload or {}, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise TelegramError("Telegram did not answer in time") from exc
    except httpx.HTTPError as exc:
        raise TelegramError("Telegram could not be reached") from exc
    try:
        body = response.json()
    except ValueError as exc:
        raise TelegramError(f"Telegram returned HTTP {response.status_code}") from exc
    if not body.get("ok"):
        if response.status_code in (401, 404):
            raise TelegramError("Telegram rejected the bot token")
        raise TelegramError(str(body.get("description") or f"Telegram returned HTTP {response.status_code}")[:200])
    return body.get("result")


def _clean_token(token: str) -> str:
    value = (token or "").strip()
    if ":" not in value or len(value) > 100 or not set(value) <= _TOKEN_CHARS:
        raise TelegramError("that does not look like a bot token from @BotFather (digits, a colon, then letters)")
    return value


def get_bot(db: Session, user: models.User) -> models.TelegramBot | None:
    """The user's bot, if connected."""
    return db.query(models.TelegramBot).filter(models.TelegramBot.user_id == user.id).first()


def connect(db: Session, user: models.User, token: str) -> models.TelegramBot:
    """Check the token with Telegram and (re)connect the user's bot; a new pairing code is issued."""
    value = _clean_token(token)
    me = _api(value, "getMe")
    if not isinstance(me, dict) or not me.get("is_bot"):
        raise TelegramError("that token does not belong to a bot")
    bot = get_bot(db, user) or models.TelegramBot(user_id=user.id)
    bot.encrypted_token = security.security_service.encrypt(value)
    bot.bot_username = str(me.get("username") or "bot")[:64]
    bot.chat_id = None
    bot.pairing_code = f"{secrets.randbelow(10**8):08d}"
    bot.enabled = True
    bot.last_error = None
    bot.last_update_id = None
    db.add(bot)
    db.flush()
    return bot


def disconnect(db: Session, user: models.User) -> None:
    """Forget the user's bot (the worker stops at its next poll)."""
    db.query(models.TelegramBot).filter(models.TelegramBot.user_id == user.id).delete(synchronize_session=False)
    db.flush()


def delete_all_for_user(db: Session, user_id: int) -> None:
    """Delete a user's bot: SQLite does not cascade, and a reused id must not inherit the token."""
    db.query(models.TelegramBot).filter(models.TelegramBot.user_id == user_id).delete(synchronize_session=False)


def token_of(bot: models.TelegramBot) -> str:
    """The decrypted bot token (never returned by the API)."""
    return security.security_service.decrypt(bot.encrypted_token)


def _voice_text(db: Session, bot: models.TelegramBot, voice: dict[str, Any]) -> str | None:
    """The words of a voice message, echoed to the user; ``None`` (and a reason in the chat) when there are none."""
    # Lazy: speech reads conversations, which this connector otherwise does not need.
    from janus.services import speech

    settings = db.query(models.Settings).first()
    try:
        if int(voice.get("file_size") or 0) > MAX_VOICE_BYTES:
            raise speech.SpeechError("the recording is too long")
        if not speech.is_ready(settings, settings.speech_provider if settings is not None else None):
            raise speech.SpeechError(
                "choose who recognises speech under Settings, AI & Models, Search, speech & images"
            )
        audio = _download(bot, str(voice.get("file_id") or ""))
        hints = speech.build_hints(db, bot.user_id, bot.conversation_id)
        text = speech.transcribe(settings, audio, str(voice.get("mime_type") or "audio/ogg"), hints)
    except (speech.SpeechError, TelegramError) as exc:
        send_text(bot, f"I could not listen to that: {exc}.")
        return None
    if not text:
        send_text(bot, "I did not hear any words in that.")
        return None
    send_text(bot, f"🎤 {text}")
    return text


def _answered_conversation(message: dict[str, Any]) -> int | None:
    """The conversation of the message this one replies to, read from that message's own button."""
    replied = message.get("reply_to_message")
    markup = replied.get("reply_markup") if isinstance(replied, dict) else None
    rows = markup.get("inline_keyboard") if isinstance(markup, dict) else None
    for row in rows if isinstance(rows, list) else []:
        for button in row if isinstance(row, list) else []:
            data = button.get("callback_data") if isinstance(button, dict) else None
            if isinstance(data, str) and data.startswith(OPEN_PREFIX) and data[len(OPEN_PREFIX) :].isdecimal():
                return int(data[len(OPEN_PREFIX) :])
    return None


def _handle_button(bot: models.TelegramBot, query: dict[str, Any]) -> str:
    message = query.get("message") if isinstance(query.get("message"), dict) else {}
    chat = message.get("chat") if isinstance(message.get("chat"), dict) else {}
    data = query.get("data")
    if not bot.chat_id or str(chat.get("id") or "") != bot.chat_id or not isinstance(data, str):
        return "ignored"
    if chat_bridge is None or not bot.chat_enabled:
        return "ignored"
    chat_bridge.button(bot.user_id, data, str(query.get("id") or ""), message.get("message_id"))
    return "button"


def handle_update(db: Session, bot: models.TelegramBot, update: dict[str, Any]) -> str:
    """Process one update; returns what happened (``paired``, ``chat``, ``button``, ``event``, or ``ignored``)."""
    query = update.get("callback_query") if isinstance(update, dict) else None
    if isinstance(query, dict):
        return _handle_button(bot, query)
    message = update.get("message") if isinstance(update, dict) else None
    if not isinstance(message, dict):
        return "ignored"
    chat = message.get("chat") if isinstance(message.get("chat"), dict) else {}
    chat_id = str(chat.get("id") or "")
    text = message.get("text") if isinstance(message.get("text"), str) else ""
    if bot.chat_id is None:
        if (
            chat.get("type") == "private"
            and bot.pairing_code
            and text.strip()
            in (
                f"/start {bot.pairing_code}",
                bot.pairing_code,
            )
        ):
            bot.chat_id = chat_id
            bot.pairing_code = None
            db.flush()
            send_text(bot, "Linked to Janus. Messages you send here can start your Telegram automations.")
            return "paired"
        return "ignored"
    if chat_id != bot.chat_id:
        return "ignored"
    if bot.chat_enabled and chat_bridge is not None:
        voice = message.get("voice")
        words = _voice_text(db, bot, voice) if isinstance(voice, dict) else text.strip()
        if not words:
            return "ignored"
        chat_bridge.message(bot.user_id, words, conversation_id=_answered_conversation(message))
        return "chat"
    if not text:
        return "ignored"
    sender = message.get("from") if isinstance(message.get("from"), dict) else {}
    sent_at = message.get("date")
    received_at = datetime.fromtimestamp(int(sent_at), UTC).isoformat() if isinstance(sent_at, int | float) else ""
    data = {
        "message_id": message.get("message_id"),
        "bot": f"@{bot.bot_username}",
        "sender": " ".join(str(sender.get(k) or "") for k in ("first_name", "last_name")).strip()[:120],
        "received_at": received_at,
        "body": text[:MAX_BODY_CHARS],
    }
    trigger_definition_service.emit_event(
        db,
        bot.user_id,
        TriggerEvent.TELEGRAM_MESSAGE_RECEIVED,
        f"{bot.id}:{bot.chat_id}:{message.get('message_id')}",
        data,
    )
    return "event"


def poll_once(db: Session, bot: models.TelegramBot, *, timeout: int = POLL_TIMEOUT_SECONDS) -> int:
    """Fetch and handle pending updates once; returns how many were handled."""
    offset = (bot.last_update_id + 1) if bot.last_update_id is not None else None
    payload: dict[str, Any] = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
    if offset is not None:
        payload["offset"] = offset
    token = token_of(bot)
    updates = _api(token, "getUpdates", payload, timeout=timeout + 10) or []
    # The long poll can take a while: if the user reconnected (a new token) or removed the bot
    # meanwhile, these updates belong to the old bot and its offset must not land on the new one.
    db.expire(bot)
    current = db.query(models.TelegramBot).filter(models.TelegramBot.id == bot.id).first()
    if current is None or token_of(current) != token:
        db.rollback()
        return 0
    for update in updates:
        try:
            handle_update(db, bot, update)
        except Exception as exc:  # noqa: BLE001 - one bad update must not stall the queue
            db.rollback()
            logger.warning("Telegram update %s for bot %s failed: %s", update.get("update_id"), bot.id, exc)
        update_id = update.get("update_id")
        if isinstance(update_id, int):
            bot.last_update_id = max(update_id, bot.last_update_id or 0)
        db.commit()  # per update: the next one may take a while (a voice message), and must not hold the lock
    bot.last_error = None
    db.commit()
    return len(updates)


def _download(bot: models.TelegramBot, file_id: str) -> bytes:
    token = token_of(bot)
    file = _api(token, "getFile", {"file_id": file_id})
    path = str(file.get("file_path") or "") if isinstance(file, dict) else ""
    if not re.fullmatch(r"[\w./-]+", path) or ".." in path:
        raise TelegramError("Telegram did not provide the recording")
    base = config.settings.telegram_api_base_url.rstrip("/")
    try:
        response = httpx.get(f"{base}/file/bot{token}/{path}", timeout=30.0)
    except httpx.HTTPError as exc:
        raise TelegramError("the recording could not be downloaded") from exc
    if response.status_code != 200 or len(response.content) > MAX_VOICE_BYTES:
        raise TelegramError("the recording could not be downloaded")
    return response.content


def send_text(bot: models.TelegramBot, text: str, buttons: list[tuple[str, str]] | None = None) -> None:
    """Send ``text`` to the linked chat, with ``(label, callback data)`` buttons.

    Two stand side by side, more below each other.
    """
    payload: dict[str, Any] = {"chat_id": bot.chat_id, "text": text[:MAX_TEXT_CHARS], **_NO_PREVIEW}
    if buttons:
        row = [{"text": label, "callback_data": data} for label, data in buttons]
        payload["reply_markup"] = {"inline_keyboard": [row] if len(row) <= 2 else [[button] for button in row]}
    _api(token_of(bot), "sendMessage", payload)


def send_typing(bot: models.TelegramBot) -> None:
    """Show "typing" in the linked chat for a few seconds."""
    _api(token_of(bot), "sendChatAction", {"chat_id": bot.chat_id, "action": "typing"})


def answer_button(bot: models.TelegramBot, callback_id: str, note: str, *, settled_message: int | None = None) -> None:
    """Acknowledge a button press with ``note``; ``settled_message`` loses its buttons."""
    token = token_of(bot)
    _api(token, "answerCallbackQuery", {"callback_query_id": callback_id, "text": note})
    if settled_message is not None:
        _api(token, "editMessageReplyMarkup", {"chat_id": bot.chat_id, "message_id": settled_message})


def send_to_owner(  # noqa: PLR0913 - a message and what the gate needs to know about it
    db: Session,
    user_id: int,
    text: str,
    buttons: list[tuple[str, str]] | None = None,
    *,
    kind: str,
    origin: str = "Janus",
) -> notification_gate.Verdict:
    """Send ``text`` to the user's linked chat if the notification gate lets a message of ``kind`` through.

    Returns the gate's verdict: anything but ``send`` means the message was held back and waits in Janus (that
    commits). Raises :class:`TelegramError` without a linked chat, for empty text, and past the daily cap.
    """
    bot = db.query(models.TelegramBot).filter(models.TelegramBot.user_id == user_id).first()
    if bot is None or not bot.enabled or not bot.chat_id:
        raise TelegramError("no linked Telegram chat")
    message = (text or "").strip()
    if not message:
        raise TelegramError("the message is empty")
    verdict = notification_gate.verdict(db, user_id, kind)
    if verdict != notification_gate.SEND:
        notification_gate.hold(
            db, user_id, channel=CHANNEL, kind=kind, reason=verdict, text=message, origin=origin, gathers=True
        )
        return verdict
    send_counted(db, bot, message, buttons)
    return verdict


def send_counted(
    db: Session, bot: models.TelegramBot, message: str, buttons: list[tuple[str, str]] | None = None
) -> None:
    """Send what the gate let through, within the bot's own daily cap, and count it on the owner's day."""
    today = time_utils.utcnow().date()
    if bot.sent_day != today:
        bot.sent_day, bot.sent_today = today, 0
    if bot.sent_today >= MAX_SENT_PER_DAY:
        raise TelegramError(f"the daily limit of {MAX_SENT_PER_DAY} Telegram messages is reached")
    send_text(bot, message, buttons)
    bot.sent_today += 1
    notification_gate.count(db, bot.user_id)
    db.flush()


def current_thread(db: Session, bot: models.TelegramBot) -> int | None:
    """The thread the linked chat is in, or ``None`` for the main chat.

    A thread the user wrote in is left :data:`CHATTING_WINDOW` after its last message: whoever comes back later
    means the main chat. One that still waits for the user's first message is not.
    """
    conversation = models.Conversation
    return (
        db.query(conversation.id)
        .filter(
            conversation.id == bot.conversation_id,
            conversation.user_id == bot.user_id,
            conversation.is_main.is_(False),
            or_(
                conversation.updated_at >= time_utils.utcnow() - CHATTING_WINDOW,
                ~conversation.messages.any(models.ConversationMessage.role == models.MessageRole.USER),
            ),
        )
        .scalar()
    )


def _is_chatting(db: Session, bot: models.TelegramBot) -> bool:
    """Whether the conversation the linked chat is in had a message lately."""
    conversation = models.Conversation
    current = current_thread(db, bot)
    place = conversation.is_main.is_(True) if current is None else conversation.id == current
    return (
        db.query(conversation.id)
        .filter(
            conversation.user_id == bot.user_id,
            place,
            conversation.messages.any(),
            conversation.updated_at >= time_utils.utcnow() - CHATTING_WINDOW,
        )
        .first()
        is not None
    )


def _answer_buttons(message: models.ConversationMessage) -> list[tuple[str, str]]:
    """The answers to a message's question, and Skip."""
    row = next((block for block in message.ui_blocks if block.block_type == chat_questions.REPLIES), None)
    if row is None:
        return []
    options = [(label, f"{ANSWER_PREFIX}{row.id}:{index}") for index, label in enumerate(row.payload["options"])]
    return [*options, ("Skip", f"{ANSWER_PREFIX}{row.id}:")]


def announce_conversation(db: Session, user_id: int, conversation_id: int) -> bool:
    """Send an urgent conversation Janus just started to the linked chat; returns whether it went out."""
    bot = db.query(models.TelegramBot).filter(models.TelegramBot.user_id == user_id).first()
    conversation = (
        db.query(models.Conversation)
        .filter(models.Conversation.id == conversation_id, models.Conversation.user_id == user_id)
        .first()
    )
    if bot is None or not bot.chat_id or conversation is None or not conversation.messages:
        return False
    body = str(conversation.messages[0].content)
    if len(body) > MAX_ANNOUNCED_CHARS:
        body = body[:MAX_ANNOUNCED_CHARS] + "… (the rest is in Janus)"
    text, buttons = f"{conversation.title}\n\n{body}", None
    # Whoever is not chatting right now answers this; in the middle of a chat, the button says which one is meant.
    joins = bool(bot.chat_enabled) and not _is_chatting(db, bot)
    if bot.chat_enabled:
        buttons = [*_answer_buttons(conversation.messages[0]), ("Answer here", f"{OPEN_PREFIX}{conversation_id}")]
        text += "\n\nYour next message answers this." if joins else ""
    try:
        if send_to_owner(db, user_id, text, buttons, kind="conversation") != notification_gate.SEND:
            return False
        if joins:
            bot.conversation_id = conversation_id
    except TelegramError as exc:
        db.rollback()
        logger.warning("Conversation %s did not reach Telegram: %s", conversation_id, exc)
        return False
    db.commit()
    return True


__all__ = [
    "ANSWER_PREFIX",
    "MAX_SENT_PER_DAY",
    "OPEN_PREFIX",
    "ChatBridge",
    "TelegramError",
    "announce_conversation",
    "answer_button",
    "connect",
    "delete_all_for_user",
    "disconnect",
    "get_bot",
    "handle_update",
    "poll_once",
    "send_text",
    "send_to_owner",
    "send_typing",
    "token_of",
]
