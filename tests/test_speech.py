"""Speech for chat: provider requests, recognition hints and the settings. No network: a mock transport."""

import base64
import json

import httpx
import pytest

from janus import models, security
from janus.services import speech

KEY = "sk-secret-key"


@pytest.fixture
def calls(monkeypatch):
    """Answers provider calls with ``calls.answer`` and records them."""

    class Calls(list):
        answer = httpx.Response(200, json={"text": " Hallo Janus "})

    recorded = Calls()

    def handle(request: httpx.Request) -> httpx.Response:
        request.read()
        recorded.append(request)
        return recorded.answer

    monkeypatch.setattr(speech, "HTTP_TRANSPORT", httpx.MockTransport(handle))
    return recorded


def _settings(**fields) -> models.Settings:
    encrypted = security.security_service.encrypt(KEY)
    return models.Settings(**({"openai_api_key": encrypted, "gemini_api_key": encrypted} | fields))


HINTS = speech.SpeechHints("Wann fährt der Zug nach Würzburg?", ("Janus", "Würzburg"))


def test_openai_gets_the_chat_as_context_and_the_names_as_keywords(calls):
    """The model hears the recording knowing what the chat is about, instead of being corrected afterwards."""
    text = speech.transcribe(
        _settings(speech_provider="openai", speech_language="de-DE"), b"audio", "audio/webm;codecs=opus", HINTS
    )
    assert text == "Hallo Janus"
    request = calls[0]
    body = request.content.decode()
    assert str(request.url) == "https://api.openai.com/v1/audio/transcriptions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert 'name="model"\r\n\r\ngpt-transcribe' in body
    assert body.count('name="keywords[]"') == 2 and 'name="languages[]"\r\n\r\nde' in body
    assert f'name="prompt"\r\n\r\n{HINTS.context}' in body and 'filename="speech.webm"' in body


def test_a_local_server_gets_whisper_fields_and_no_key(calls):
    """A self-hosted Whisper knows ``language`` and ``prompt`` only, and never sees a cloud key."""
    settings = _settings(speech_provider="local", speech_base_url="http://whisper.lan:8000/v1", speech_language="de-DE")
    assert speech.transcribe(settings, b"audio", "audio/ogg", HINTS) == "Hallo Janus"
    body = calls[0].content.decode()
    assert str(calls[0].url) == "http://whisper.lan:8000/v1/audio/transcriptions"
    assert "authorization" not in calls[0].headers
    assert 'name="language"\r\n\r\nde' in body and "keywords" not in body


def test_gemini_transcribes_with_a_custom_vocabulary_and_stores_nothing(calls):
    """Gemini gets the names as vocabulary and is told not to keep the interaction."""
    calls.answer = httpx.Response(
        200,
        json={
            "steps": [
                {"type": "thought", "content": [{"type": "text", "text": "hmm"}]},
                {"type": "model_output", "content": [{"type": "text", "text": "Hallo Janus"}]},
            ]
        },
    )
    assert speech.transcribe(_settings(speech_provider="gemini"), b"audio", "audio/mp4", HINTS) == "Hallo Janus"
    payload = json.loads(calls[0].content)
    assert calls[0].headers["x-goog-api-key"] == KEY and KEY not in str(calls[0].url)
    assert payload["model"] == "gemini-transcribe-1" and payload["store"] is False
    assert payload["input"][0] == {
        "type": "audio",
        "data": base64.b64encode(b"audio").decode(),
        "mime_type": "audio/m4a",
    }
    assert payload["generation_config"]["transcription_config"] == {
        "language_codes": [],
        "custom_vocabulary": ["Janus", "Würzburg"],
    }


def test_reading_aloud_with_gemini_and_a_local_server(calls):
    """Both return the audio with its real type."""
    wav = b"RIFF....WAVE"
    calls.answer = httpx.Response(
        200,
        json={
            "steps": [{"type": "model_output", "content": [{"type": "audio", "data": base64.b64encode(wav).decode()}]}]
        },
    )
    assert speech.speak(_settings(voice_provider="gemini", voice_name="Puck"), "Hallo") == (wav, "audio/wav")
    assert json.loads(calls[0].content)["generation_config"] == {"speech_config": [{"voice": "Puck"}]}

    calls.answer = httpx.Response(200, content=b"ID3mp3")
    local = _settings(voice_provider="local", speech_base_url="http://tts.lan/v1")
    assert speech.speak(local, "Hallo") == (b"ID3mp3", "audio/mpeg")
    assert str(calls[1].url) == "http://tts.lan/v1/audio/speech"


def test_a_provider_error_is_reported_without_the_key(calls):
    """The message can be shown to every user."""
    calls.answer = httpx.Response(401, text=f"bad key {KEY}")
    with pytest.raises(speech.SpeechError) as caught:
        speech.transcribe(_settings(speech_provider="openai"), b"audio", "audio/webm", HINTS)
    assert "HTTP 401" in str(caught.value) and KEY not in str(caught.value)


@pytest.mark.parametrize(
    ("settings", "audio", "mime"),
    [
        ({}, b"audio", "audio/webm"),
        ({"speech_provider": "openai"}, b"audio", "text/html"),
        ({"speech_provider": "openai"}, b"", "audio/webm"),
        ({"speech_provider": "openai", "openai_api_key": None}, b"audio", "audio/webm"),
    ],
)
def test_unusable_requests_never_reach_a_provider(calls, settings, audio, mime):
    """No provider, no recording, another file type or no key: refused locally."""
    with pytest.raises(speech.SpeechError):
        speech.transcribe(_settings(**settings), audio, mime, HINTS)
    assert calls == []


@pytest.fixture
def people(db):
    """Two users; the first has a conversation, a character and topics."""
    owner, other = (models.User(username=name, hashed_password="x") for name in ("owner", "other"))
    db.add_all([owner, other])
    db.commit()
    conversation = models.Conversation(user_id=owner.id)
    db.add(conversation)
    db.commit()
    for role, content in (("USER", "Trip to\nWürzburg?"), ("ASSISTANT", "On <Friday>.")):
        db.add(
            models.ConversationMessage(conversation_id=conversation.id, role=models.MessageRole[role], content=content)
        )
        db.commit()
    db.add(models.TrackedTopic(user_id=owner.id, slug="a", title="Projekt\nBärlauch"))
    db.add(models.TrackedTopic(user_id=other.id, slug="b", title="Foreign topic"))
    db.commit()
    return owner, other, conversation


def test_hints_come_from_the_users_own_chat_and_topics_only(db, people):
    """One line, without the characters OpenAI refuses, and nothing of another user."""
    owner, other, conversation = people
    hints = speech.build_hints(db, owner.id, conversation.id)
    assert hints.context == "Trip to Würzburg? On Friday ."
    assert "Projekt Bärlauch" in hints.keywords and "Foreign topic" not in hints.keywords
    assert speech.build_hints(db, other.id, conversation.id).context == ""


def _login(client, db, *, is_admin: bool):
    user = models.User(
        username=f"speech-{is_admin}",
        hashed_password=security.security_service.get_password_hash("pw"),
        is_admin=is_admin,
    )
    db.add(user)
    db.commit()
    response = client.post("/api/auth/login", json={"username": user.username, "password": "pw"})
    client.headers[security.CSRF_HEADER_NAME] = response.json()["csrf_token"]


def test_an_admin_chooses_providers_and_an_old_model_does_not_stay(client, db):
    """Switching the provider drops the other one's model and voice; unusable choices are refused."""
    _login(client, db, is_admin=True)
    assert client.get("/api/speech").json()["speech_provider"] is None

    saved = client.put("/api/speech", json={"speech_provider": "openai", "speech_model": "gpt-transcribe-next"})
    assert saved.json()["speech_model"] == "gpt-transcribe-next"
    assert saved.json()["speech_ready"] is False  # no key yet: the browser keeps listening
    assert client.put("/api/speech", json={"speech_provider": "gemini"}).json()["speech_model"] is None

    for refused in (
        {"voice_provider": "openai"},
        {"speech_provider": "azure"},
        {"speech_provider": "local"},
        {"speech_base_url": "file:///etc/passwd"},
        {"speech_language": "German"},
        {"speech_model": "x\ny"},
    ):
        assert client.put("/api/speech", json=refused).status_code == 422, refused
    local = {"voice_provider": "local", "speech_base_url": "http://localhost:8000/v1/", "speech_language": "de-DE"}
    status = client.put("/api/speech", json=local).json()
    assert (status["voice_ready"], status["speech_base_url"]) == (True, "http://localhost:8000/v1")
    assert status["speech_provider"] == "gemini"


def test_users_speak_but_do_not_choose_providers(client, db, calls):
    """Transcribing and reading aloud are for everyone, the settings and the server's address are not."""
    db.query(models.Settings).delete()
    db.add(_settings(speech_provider="local", voice_provider="local", speech_base_url="http://tts.lan/v1"))
    db.commit()
    assert client.post("/api/speech/speak", json={"text": "Hallo"}).status_code in (401, 403)
    _login(client, db, is_admin=False)
    assert client.put("/api/speech", json={"speech_provider": None}).status_code == 403
    assert client.get("/api/speech").json()["speech_base_url"] is None

    heard = client.post("/api/speech/transcribe", files={"audio": ("speech", b"audio", "audio/webm")})
    assert heard.json() == {"text": "Hallo Janus"}
    calls.answer = httpx.Response(200, content=b"RIFFdata")
    spoken = client.post("/api/speech/speak", json={"text": "Hallo"})
    assert (spoken.content, spoken.headers["content-type"]) == (b"RIFFdata", "audio/wav")
    assert client.post("/api/speech/speak", json={"text": "x" * 2001}).status_code == 422
    calls.answer = httpx.Response(500, text="boom")
    failed = client.post("/api/speech/speak", json={"text": "Hallo"})
    assert failed.status_code == 502 and "HTTP 500" in failed.json()["detail"]
