"""Speech for chat: recordings to text and replies to audio, by a provider chosen in the settings.

Listening and speaking are two separate choices (``Settings.speech_provider`` and ``Settings.voice_provider``);
``None`` leaves that half to the browser. OpenAI and Gemini reuse the stored key of the chat provider with the
same name; ``local`` is any server with OpenAI's audio endpoints (``Settings.speech_base_url``), such as a
self-hosted Whisper. OpenAI only listens: it shuts its text-to-speech endpoint down in January 2027.

:func:`transcribe` gives the model :class:`SpeechHints`: what was just said in the chat and the names Janus knows
(topics, the character), so a word is recognised by whether it fits, while the model listens. Nothing rewrites
the text afterwards.

Errors are :class:`SpeechError` with a short message that is safe to show (never the key).
See ``docs/docs/tech-spec/backend-api.md#speech``.
"""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from janus import models, security
from janus.services.conversation_service import ConversationService
from janus.services.llm_provider_clients import DEFAULT_OPENAI_BASE_URL

OPENAI, GEMINI, LOCAL = "openai", "gemini", "local"
#: Providers that can listen and that can speak, with the model used when none is set.
DEFAULT_SPEECH_MODELS = {OPENAI: "gpt-transcribe", GEMINI: "gemini-transcribe-1", LOCAL: "whisper-1"}
DEFAULT_VOICE_MODELS = {GEMINI: "gemini-3.8-flash-lite-tts", LOCAL: "tts-1"}
DEFAULT_VOICES = {GEMINI: "Kore", LOCAL: "alloy"}
PROVIDER_LABELS = {OPENAI: "OpenAI", GEMINI: "Gemini", LOCAL: "the speech server"}
GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"

#: File name ending by recording type: what browsers and Telegram record, and both cloud providers take.
AUDIO_TYPES = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/m4a": "m4a",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
}
MAX_AUDIO_BYTES = 15 * 1024 * 1024
MAX_SPOKEN_CHARS = 2000
MAX_RESPONSE_BYTES = 30 * 1024 * 1024
MAX_HINT_MESSAGES = 4
MAX_HINT_CHARS = 600
MAX_KEYWORDS = 40
MAX_KEYWORD_CHARS = 60
REQUEST_TIMEOUT_SECONDS = 60.0

_LANGUAGE = re.compile(r"[a-z]{2,3}(-[A-Z]{2}|-[0-9]{3})?")
_NAME = re.compile(r"[\w.:/-]{1,100}")

#: Overridable in tests (``httpx.MockTransport``); ``None`` = the real network.
HTTP_TRANSPORT: httpx.BaseTransport | None = None


class SpeechError(RuntimeError):
    """Speech is not usable or a provider call failed; the message is short and safe to show."""


class SpeechConfigError(ValueError):
    """The chosen speech settings are not usable; the message says why."""


@dataclass(frozen=True)
class SpeechHints:
    """What the recording is likely about, for the recognition model."""

    context: str = ""
    keywords: tuple[str, ...] = ()


def _one_line(text: str) -> str:
    """OpenAI refuses the whole request over a line break or an angle bracket in a keyword."""
    return " ".join(re.sub(r"[<>]", " ", text).split())


def build_hints(db: Session, user_id: int, conversation_id: int | None) -> SpeechHints:
    """The end of the user's own conversation, the character's name and the names of active topics."""
    context = ""
    service = ConversationService(db)
    if conversation_id is not None and service.get_conversation_for_user(conversation_id, user_id) is not None:
        recent = (
            db.query(models.ConversationMessage.content)
            .filter(models.ConversationMessage.conversation_id == conversation_id)
            .order_by(models.ConversationMessage.created_at.desc(), models.ConversationMessage.id.desc())
            .limit(MAX_HINT_MESSAGES)
            .all()
        )
        context = _one_line(" ".join(content or "" for (content,) in reversed(recent)))[-MAX_HINT_CHARS:]
    names = [
        name
        for (name,) in db.query(models.CharacterProfile.name).filter(models.CharacterProfile.user_id == user_id).all()
    ]
    names += [
        name
        for (name,) in db.query(models.TrackedTopic.title)
        .filter(models.TrackedTopic.user_id == user_id, models.TrackedTopic.status == models.TopicStatus.ACTIVE)
        .order_by(models.TrackedTopic.last_seen_at.desc())
        .limit(MAX_KEYWORDS)
        .all()
    ]
    keywords = dict.fromkeys(word for name in names if (word := _one_line(name or "")[:MAX_KEYWORD_CHARS]))
    return SpeechHints(context, tuple(keywords)[:MAX_KEYWORDS])


# -- settings ---------------------------------------------------------------------


def _choice(provider: str | None, defaults: dict[str, str], what: str) -> str | None:
    cleaned = (provider or "").strip().lower() or None
    if cleaned is not None and cleaned not in defaults:
        raise SpeechConfigError(f"{what} must be one of: {', '.join(defaults)} (or empty to use the browser)")
    return cleaned


def _name(value: str | None, what: str) -> str | None:
    cleaned = (value or "").strip() or None
    if cleaned is not None and not _NAME.fullmatch(cleaned):
        raise SpeechConfigError(f"the {what} contains characters that are not allowed")
    return cleaned


def apply_update(settings: models.Settings, sent: dict[str, str | None]) -> None:
    """Apply the speech fields in ``sent`` to the settings row, validated together with the stored ones."""

    def value(field: str) -> str | None:
        return sent[field] if field in sent else getattr(settings, field)

    speech = _choice(value("speech_provider"), DEFAULT_SPEECH_MODELS, "speech_provider")
    voice = _choice(value("voice_provider"), DEFAULT_VOICE_MODELS, "voice_provider")
    language = (value("speech_language") or "").strip() or None
    if language is not None and not _LANGUAGE.fullmatch(language):
        raise SpeechConfigError("speech_language must be a language code such as de-DE (or empty to detect it)")
    base_url = (value("speech_base_url") or "").strip().rstrip("/") or None
    if base_url is not None:
        parsed = urlparse(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.query:
            raise SpeechConfigError("the speech server must be an http(s) address such as http://localhost:8000/v1")
    if LOCAL in (speech, voice) and base_url is None:
        raise SpeechConfigError("your own speech server needs its address")
    # A new provider must not keep the old one's model or voice, unless they were sent with it.
    same_speech, same_voice = speech == settings.speech_provider, voice == settings.voice_provider
    speech_model = value("speech_model") if same_speech or "speech_model" in sent else None
    voice_model = value("voice_model") if same_voice or "voice_model" in sent else None
    voice_name = value("voice_name") if same_voice or "voice_name" in sent else None
    models_and_voice = (
        _name(speech_model, "recognition model") if speech else None,
        _name(voice_model, "voice model") if voice else None,
        _name(voice_name, "voice") if voice else None,
    )
    settings.speech_provider, settings.voice_provider = speech, voice
    settings.speech_language, settings.speech_base_url = language, base_url
    settings.speech_model, settings.voice_model, settings.voice_name = models_and_voice


def detached_settings(db: Session) -> models.Settings | None:
    """The settings, with the database connection given back: a provider call may take a while."""
    settings = db.query(models.Settings).first()
    if settings is not None:
        db.expunge(settings)
    db.rollback()
    return settings


def is_ready(settings: models.Settings | None, provider: str | None) -> bool:
    """Whether ``provider`` has what it needs: a stored key, or the server's address."""
    if settings is None or provider is None:
        return False
    if provider == LOCAL:
        return bool(settings.speech_base_url)
    return bool(getattr(settings, f"{provider}_api_key"))


def _key(settings: models.Settings, provider: str) -> str:
    encrypted = getattr(settings, f"{provider}_api_key")
    if not encrypted:
        raise SpeechError(f"no {PROVIDER_LABELS[provider]} API key is stored")
    return security.security_service.decrypt(encrypted)


def _openai_style(settings: models.Settings, provider: str) -> tuple[str, dict[str, str], str]:
    """Base URL, headers and secret of an endpoint that speaks OpenAI's audio API."""
    if provider == LOCAL:
        if not settings.speech_base_url:
            raise SpeechError("the speech server has no address")
        return settings.speech_base_url, {}, ""
    key = _key(settings, provider)
    base = (settings.openai_base_url or DEFAULT_OPENAI_BASE_URL).rstrip("/")
    return base, {"Authorization": f"Bearer {key}"}, key


# -- calls ------------------------------------------------------------------------


def _post(provider: str, url: str, *, secret: str = "", **request: Any) -> httpx.Response:
    label = PROVIDER_LABELS[provider]
    try:
        with (
            httpx.Client(transport=HTTP_TRANSPORT, timeout=REQUEST_TIMEOUT_SECONDS) as client,
            client.stream("POST", url, **request) as streamed,
        ):
            body = bytearray()
            for chunk in streamed.iter_bytes():
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise SpeechError(f"{label} sent too much data")
            response = httpx.Response(
                streamed.status_code,
                headers={"content-type": streamed.headers.get("content-type", "")},
                content=bytes(body),
            )
    except httpx.HTTPError as error:
        raise SpeechError(f"could not reach {label} ({error.__class__.__name__})") from error
    if response.status_code >= 400:
        detail = " ".join(response.text.split())
        if secret:
            detail = detail.replace(secret, "[redacted]")
        raise SpeechError(f"{label} answered HTTP {response.status_code}: {detail[:200]}")
    return response


def _json(provider: str, response: httpx.Response) -> dict[str, Any]:
    try:
        parsed = response.json()
    except ValueError as error:
        raise SpeechError(f"{PROVIDER_LABELS[provider]} sent an unreadable answer") from error
    if not isinstance(parsed, dict):
        raise SpeechError(f"{PROVIDER_LABELS[provider]} sent an unreadable answer")
    return parsed


def _gemini(settings: models.Settings, payload: dict[str, Any], wanted: str) -> list[dict[str, Any]]:
    """One Interactions API call; the content parts of type ``wanted`` in its answer."""
    key = _key(settings, GEMINI)
    response = _post(
        GEMINI,
        GEMINI_INTERACTIONS_URL,
        secret=key,
        headers={"x-goog-api-key": key},
        # Google would otherwise keep the interaction for later turns.
        json={**payload, "store": False},
    )
    steps = _json(GEMINI, response).get("steps")
    return [
        part
        for step in (steps if isinstance(steps, list) else [])
        if isinstance(step, dict) and step.get("type") == "model_output"
        for part in step.get("content") or []
        if isinstance(part, dict) and part.get("type") == wanted
    ]


def transcribe(settings: models.Settings | None, audio: bytes, mime_type: str, hints: SpeechHints) -> str:
    """The words in ``audio`` (empty when nothing was said)."""
    provider = settings.speech_provider if settings is not None else None
    if settings is None or provider not in DEFAULT_SPEECH_MODELS:
        raise SpeechError("speech recognition is left to the browser")
    kind = mime_type.split(";", 1)[0].strip().lower()
    if kind not in AUDIO_TYPES:
        raise SpeechError("this kind of recording is not supported")
    if not audio or len(audio) > MAX_AUDIO_BYTES:
        raise SpeechError("the recording is empty or too long")
    model = settings.speech_model or DEFAULT_SPEECH_MODELS[provider]
    if provider == GEMINI:
        config: dict[str, Any] = {"language_codes": [settings.speech_language] if settings.speech_language else []}
        if hints.keywords:
            config["custom_vocabulary"] = list(hints.keywords)
        payload = {
            "model": model,
            "input": [
                {
                    "type": "audio",
                    "data": base64.b64encode(audio).decode("ascii"),
                    "mime_type": "audio/m4a" if kind == "audio/mp4" else kind,
                }
            ],
            "generation_config": {"transcription_config": config},
        }
        return "".join(str(part.get("text") or "") for part in _gemini(settings, payload, "text")).strip()

    base, headers, secret = _openai_style(settings, provider)
    fields: dict[str, Any] = {"model": model}
    language = (settings.speech_language or "").split("-", 1)[0]
    if model.startswith("gpt-transcribe"):
        if hints.keywords:
            fields["keywords[]"] = list(hints.keywords)
        if language:
            fields["languages[]"] = [language]
    elif language:
        fields["language"] = language
    if hints.context:
        fields["prompt"] = hints.context
    response = _post(
        provider,
        f"{base}/audio/transcriptions",
        secret=secret,
        headers=headers,
        data=fields,
        files={"file": (f"speech.{AUDIO_TYPES[kind]}", audio, kind)},
    )
    return str(_json(provider, response).get("text") or "").strip()


def speak(settings: models.Settings | None, text: str) -> tuple[bytes, str]:
    """``text`` read aloud, as audio bytes and their type."""
    provider = settings.voice_provider if settings is not None else None
    if settings is None or provider not in DEFAULT_VOICE_MODELS:
        raise SpeechError("reading aloud is left to the browser")
    model = settings.voice_model or DEFAULT_VOICE_MODELS[provider]
    voice = settings.voice_name or DEFAULT_VOICES[provider]
    if provider == GEMINI:
        payload = {
            "model": model,
            "input": [{"type": "user_input", "content": [{"type": "text", "text": text}]}],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": voice}]},
        }
        parts = _gemini(settings, payload, "audio")
        try:
            audio = base64.b64decode(str(parts[-1].get("data") or ""), validate=True) if parts else b""
        except (binascii.Error, ValueError) as error:
            raise SpeechError("Gemini sent audio that cannot be read") from error
    else:
        base, headers, secret = _openai_style(settings, provider)
        audio = _post(
            provider,
            f"{base}/audio/speech",
            secret=secret,
            headers=headers,
            json={"model": model, "voice": voice, "input": text, "response_format": "wav"},
        ).content
    if not audio:
        raise SpeechError(f"{PROVIDER_LABELS[provider]} sent no audio")
    return audio, "audio/wav" if audio[:4] == b"RIFF" else "audio/mpeg"
