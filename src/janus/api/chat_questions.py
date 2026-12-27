"""Answers and skips under questions (``services/chat_questions.py``) and mail cards (``services/mail_cards.py``)."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.schemas.conversations import UIBlockResponse
from janus.services import chat_questions, mail_cards, ui_blocks
from janus.services.chat_threads import ChatThreadError
from janus.services.conversation_service import ConversationService

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class QuestionAnswer(BaseModel):
    """What the user pressed under a question: an option's position, or ``None`` for Skip."""

    option: int | None = Field(ge=0, lt=ui_blocks.MAX_REPLY_OPTIONS)
    #: Also send the answer to the thread, which nobody has open here (the main chat's buttons).
    send: bool = False


@router.post("/{conversation_id}/ui-blocks/{block_id}/answer", response_model=UIBlockResponse)
def answer_question(
    block_id: str,
    payload: QuestionAnswer,
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    db: Session = Depends(database.get_db),
    _user: models.User = Depends(security.get_current_user),
):
    """Keeps what the user pressed under a question; the client sends the answer itself, unless ``send`` is set."""
    try:
        if payload.send and payload.option is not None:
            chat_questions.answer_from_outside(db, conversation, block_id, payload.option)
        return chat_questions.settle(db, conversation, block_id, payload.option)
    except chat_questions.QuestionError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except ChatThreadError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error


class MailCardAnswer(BaseModel):
    """What the user pressed on a mail card: the reply to send, as the card shows it, or ``None`` for Skip."""

    reply: str | None = Field(max_length=mail_cards.MAX_REPLY_CHARS)


@router.post("/{conversation_id}/ui-blocks/{block_id}/mail", response_model=UIBlockResponse)
def answer_mail_card(
    block_id: str,
    payload: MailCardAnswer,
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    db: Session = Depends(database.get_db),
    _user: models.User = Depends(security.get_current_user),
):
    """Sends the reply on a mail card to the mail's sender, or skips the mail. A card is settled once."""
    try:
        return mail_cards.settle(db, conversation, block_id, payload.reply)
    except mail_cards.MailNotSentError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    except mail_cards.MailCardAnsweredError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except mail_cards.MailCardError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.post("/{conversation_id}/skip", status_code=status.HTTP_204_NO_CONTENT)
def skip_conversation(
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    db: Session = Depends(database.get_db),
    _user: models.User = Depends(security.get_current_user),
):
    """Marks a conversation read without opening it, and skips its question when it asks just one."""
    chat_questions.skip_unread(db, conversation)
    ConversationService(db).mark_read_for_user(conversation)
