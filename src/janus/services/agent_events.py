"""The event stream of one tool-calling agent run, with the files that came with the messages."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from langchain_core.messages import HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from janus import config
from janus.services.agent_loop import LOOP_NAME
from janus.services.llm_messages import AttachmentBudget, History, MessageAttachment, has_images, history_to_messages

#: What the agent's model gets; :func:`agent_events` fills all but the scratchpad.
AGENT_PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", "{system_prompt}"),
        MessagesPlaceholder("history"),
        MessagesPlaceholder("input"),
        MessagesPlaceholder("agent_scratchpad"),
    ]
)
#: How providers word that a model takes no images (OpenAI, Anthropic, Gemini, OpenRouter, Ollama).
_IMAGE_REFUSAL = re.compile(r"image|vision|multi-?modal|content (?:type|part)|must be a string", re.IGNORECASE)
#: Once one of these was streamed, the user may have seen something of the reply.
_ANSWER_EVENTS = frozenset({"on_chat_model_stream", "on_chat_model_end", "on_tool_start"})


@dataclass
class StepLimit:
    """How many model rounds one reply may take, and whether the agent stopped there unfinished."""

    steps: int
    rounds: int = 0
    reached: bool = False

    def observe(self, event: dict[str, Any]) -> None:
        """Count the model's rounds and hear from the loop's closing event whether it ran out of them."""
        kind = event.get("event")
        if kind == "on_chat_model_start":
            self.rounds += 1
        elif kind == "on_chain_end" and event.get("name") == LOOP_NAME:
            self.reached = bool(getattr(event.get("data", {}).get("output"), "limit_reached", False))


def steps_allowed(step_limit: StepLimit | None) -> int:
    """The rounds a reply may take: the caller's limit, or the instance's (``chat_max_steps``)."""
    return step_limit.steps if step_limit is not None else config.settings.chat_max_steps


class _Executor(Protocol):
    def astream_events(self, inputs: dict[str, Any], *, version: str) -> AsyncIterator[Any]: ...


def refuses_images(error: Exception) -> bool:
    """Whether a model call failed because of the pictures in it, not for example a rate limit or a wrong key."""
    status = getattr(error, "status_code", None) or getattr(error, "code", None)
    if isinstance(status, int) and (status in (401, 403, 408, 429) or status >= 502):
        return False
    return _IMAGE_REFUSAL.search(str(error)) is not None


async def agent_events(
    executor: _Executor,
    *,
    system_prompt: str,
    history: History,
    user_message: str,
    attachments: Sequence[MessageAttachment] = (),
    replay_tool_calls: bool,
    step_limit: StepLimit | None = None,
) -> AsyncIterator[Any]:
    """The ``astream_events`` v2 events of the agent answering ``user_message``.

    A model that refuses images before it said anything gets the message again without them, with a note that it
    cannot see them.
    """
    shows_images = has_images(history, attachments)
    while True:
        # The newest message first: it has the first claim on the room for files.
        budget = AttachmentBudget(shows_images=shows_images)
        message = HumanMessage(content=budget.content(user_message, attachments))
        earlier = history_to_messages(history, replay_tool_calls=replay_tool_calls, attachments=budget)
        inputs = {"input": [message], "history": earlier, "system_prompt": system_prompt}
        answered = False
        try:
            async for event in executor.astream_events(inputs, version="v2"):
                answered = answered or event.get("event") in _ANSWER_EVENTS
                if step_limit is not None:
                    step_limit.observe(event)
                yield event
            return
        except Exception as error:
            if answered or not shows_images or not refuses_images(error):
                raise
            shows_images = False
