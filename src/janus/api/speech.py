"""Speech for chat: who listens and reads aloud, transcribing a recording, and reading a text aloud.

The provider work lives in ``services/speech.py``. Every signed-in user may use speech; only an administrator
chooses the providers, as for the other AI settings.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.services import speech

router = APIRouter(prefix="/api/speech", tags=["speech"])


class SpeechStatus(BaseModel):
    """The speech settings; ``*_ready`` tells the chat whether to use the server instead of the browser."""

    speech_provider: str | None = None
    speech_model: str | None = None
    speech_language: str | None = None
    speech_ready: bool = False
    voice_provider: str | None = None
    voice_model: str | None = None
    voice_name: str | None = None
    voice_ready: bool = False
    #: Only told to an administrator.
    speech_base_url: str | None = None
    #: The model used while none is chosen, by provider; the keys are the providers to choose from.
    speech_default_models: dict[str, str] = Field(default_factory=lambda: dict(speech.DEFAULT_SPEECH_MODELS))
    voice_default_models: dict[str, str] = Field(default_factory=lambda: dict(speech.DEFAULT_VOICE_MODELS))
    voice_default_names: dict[str, str] = Field(default_factory=lambda: dict(speech.DEFAULT_VOICES))
    max_spoken_chars: int = speech.MAX_SPOKEN_CHARS

    @classmethod
    def of(cls, settings: models.Settings | None, user: models.User) -> SpeechStatus:
        """What ``user`` may see of the stored settings."""
        if settings is None:
            return cls()
        return cls(
            speech_provider=settings.speech_provider,
            speech_model=settings.speech_model,
            speech_language=settings.speech_language,
            speech_ready=speech.is_ready(settings, settings.speech_provider),
            voice_provider=settings.voice_provider,
            voice_model=settings.voice_model,
            voice_name=settings.voice_name,
            voice_ready=speech.is_ready(settings, settings.voice_provider),
            speech_base_url=settings.speech_base_url if user.is_admin else None,
        )


class SpeechUpdate(BaseModel):
    """Only the fields sent change; ``null`` or empty resets one (an empty provider = the browser)."""

    speech_provider: str | None = Field(default=None, max_length=20)
    speech_model: str | None = Field(default=None, max_length=100)
    speech_language: str | None = Field(default=None, max_length=16)
    speech_base_url: str | None = Field(default=None, max_length=300)
    voice_provider: str | None = Field(default=None, max_length=20)
    voice_model: str | None = Field(default=None, max_length=100)
    voice_name: str | None = Field(default=None, max_length=100)


class Transcript(BaseModel):
    """What was said; empty when no words were heard."""

    text: str


class SpokenText(BaseModel):
    """A piece of a reply to read aloud."""

    text: str = Field(min_length=1, max_length=speech.MAX_SPOKEN_CHARS)


@router.get("", response_model=SpeechStatus)
def get_speech(db: Session = Depends(database.get_db), user: models.User = Depends(security.get_current_user)):
    """Who listens and who reads aloud."""
    return SpeechStatus.of(db.query(models.Settings).first(), user)


@router.put("", response_model=SpeechStatus)
def update_speech(
    payload: SpeechUpdate,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.admin_required),
):
    """Choose who listens and who reads aloud."""
    settings = db.query(models.Settings).first()
    if settings is None:
        settings = models.Settings()
        db.add(settings)
    try:
        speech.apply_update(settings, payload.model_dump(exclude_unset=True))
    except speech.SpeechConfigError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    db.commit()
    return SpeechStatus.of(settings, user)


@router.post("/transcribe", response_model=Transcript)
def transcribe(
    audio: UploadFile = File(...),
    conversation_id: int | None = Form(default=None),
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The words in a recording, recognised in the context of the user's conversation; nothing is stored."""
    recording = audio.file.read(speech.MAX_AUDIO_BYTES + 1)
    hints = speech.build_hints(db, user.id, conversation_id)
    settings = speech.detached_settings(db)
    try:
        return Transcript(text=speech.transcribe(settings, recording, audio.content_type or "", hints))
    except speech.SpeechError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/speak", response_class=Response, responses={200: {"content": {"audio/wav": {}}}})
def speak(
    payload: SpokenText,
    db: Session = Depends(database.get_db),
    user: models.User = Depends(security.get_current_user),
):
    """The text read aloud, as an audio file."""
    settings = speech.detached_settings(db)
    try:
        audio, media_type = speech.speak(settings, payload.text)
    except speech.SpeechError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return Response(audio, media_type=media_type, headers={"Cache-Control": "no-store"})
