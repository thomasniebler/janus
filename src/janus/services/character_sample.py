"""A sample reply of a (draft) character, so its owner hears the voice before saving it.

It runs only on the user's request, on the chat model and with the chat's system prompt, but without tools,
memory or skills: the day it talks about is invented, so nothing private is read. Nothing is stored.
"""

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy.orm import Session

from janus import event_logger, llm_service, models
from janus.schemas.character import CharacterSampleResponse
from janus.services.llm_messages import message_text

#: What the sample may talk about.
SAMPLE_SITUATION = (
    "# This is a sample\n"
    "The user is trying out how you sound. You have no tools here. Answer their message as you would in chat. If it "
    "is about their day, use this invented one: 10:00 dentist; the report for Anna is due today and not started; "
    "a parcel arrives between 14:00 and 16:00; nothing else is urgent."
)


def sample_reply(db: Session, user_id: int, system_prompt: str, message: str) -> CharacterSampleResponse:
    """Return the answer to ``message`` under a draft character's prompt, or an error for the user."""
    try:
        with event_logger.owned_by(user_id):  # the call counts toward this user's usage
            choice = llm_service.model_choice_from_settings(db, "chat")
            service = llm_service.build_llm_service(db, choice, purpose="chat")
            db.commit()  # give the connection back: the model may take a while
            answer = service.llm.invoke([SystemMessage(content=system_prompt), HumanMessage(content=message)])
    except Exception as error:  # noqa: BLE001 - every provider failure becomes a message on the page
        event_logger.log(models.EventType.ERROR, "CharacterSample", f"Sample reply failed: {error}", user_id=user_id)
        return CharacterSampleResponse(error=llm_service.user_facing_llm_error(error))
    reply = message_text(answer).strip()
    if not reply:
        return CharacterSampleResponse(error="The model answered with nothing. Please try again.")
    return CharacterSampleResponse(reply=reply)
