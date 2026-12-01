"""Reading chat model answers (JAN-410) and shaping the chat history sent to the model (JAN-319)."""

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

#: Stands in for the user turn before Janus's opening message in a conversation Janus started, so the
#: message list begins with a user turn as every provider requires.
JANUS_OPENED_PLACEHOLDER = "(Janus started this conversation.)"


def message_text(message: object) -> str:
    """The answer text of a chat model message, or of raw content such as a test fake's string.

    Some providers (the OpenAI Responses API, Anthropic with thinking) answer
    with a list of content blocks: reasoning blocks, often with encrypted
    content, then the text. ``str()`` of that list would keep all of it;
    ``BaseMessage.text`` keeps only the text blocks.
    """
    if isinstance(message, BaseMessage):
        return message.text
    content = getattr(message, "content", message)
    return "" if content is None else str(content)


def history_to_messages(history: list[tuple[str, str]]) -> list[HumanMessage | AIMessage]:
    """Turns ``(user, assistant)`` pairs into chat messages; an empty user text marks Janus's opening message."""
    messages: list[HumanMessage | AIMessage] = []
    for user_msg, assistant_msg in history:
        messages.append(HumanMessage(content=user_msg or JANUS_OPENED_PLACEHOLDER))
        messages.append(AIMessage(content=assistant_msg))
    return messages
