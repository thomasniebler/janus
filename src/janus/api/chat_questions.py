"""Answers and skips for the questions Janus asks with buttons (``services/chat_questions.py``)."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from janus import database, models, security
from janus.api.conversations import UIBlockResponse
from janus.services import chat_questions, ui_blocks
from janus.services.conversation_service import ConversationService

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


class QuestionAnswer(BaseModel):
    """What the user pressed under a question: an option's position, or ``None`` for Skip."""

    option: int | None = Field(ge=0, lt=ui_blocks.MAX_REPLY_OPTIONS)


@router.post("/{conversation_id}/ui-blocks/{block_id}/answer", response_model=UIBlockResponse)
def answer_question(
    block_id: str,
    payload: QuestionAnswer,
    conversation: models.Conversation = Depends(security.get_owned_conversation),
    db: Session = Depends(database.get_db),
    _user: models.User = Depends(security.get_current_user),
):
    """Keeps what the user pressed under a question. Sending the answer as a chat message is up to the client."""
    try:
        return chat_questions.settle(db, conversation, block_id, payload.option)
    except chat_questions.QuestionError as error:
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
