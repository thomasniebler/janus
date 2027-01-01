"""What a model service does in a conversation: the streamed chat reply, a conversation title, memory merges.

:class:`ChatReplies` is the chat part of ``llm_service.LLMService``.
"""

import json
from collections.abc import Sequence
from typing import Any

from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from janus import event_logger, models
from janus.services import plan_step_events
from janus.services.agent_events import AGENT_PROMPT, StepLimit, agent_events, steps_allowed
from janus.services.agent_loop import AgentLoop, format_to_tool_messages
from janus.services.llm_messages import History, MessageAttachment

CHAT_STREAM_ERROR_PREFIX = "[Error during chat]:"


class ChatReplies:
    """The conversation prompts of a model service; ``self.llm`` is the chat model they run on."""

    llm: Any

    async def stream_agent_chat(
        self,
        system_prompt: str,
        tools,
        history: History,  # turns with their tool calls, replayed as tool messages while tools are bound
        user_message: str,
        message_formatter=format_to_tool_messages,  # chat: TurnControl.format_scratchpad
        offered=None,  # chat: offered_tools.OfferedTools, ``tools`` plus what request_tools may add while it runs
        attachments: Sequence[MessageAttachment] = (),  # the files that came with ``user_message``
        step_limit: StepLimit | None = None,  # chat: the rounds the reply may take; told when it stopped there
    ):
        """Streams chat text plus in-band tool protocol markers from a tool-calling agent.

        Yields:
            str: Chat text tokens and protocol markers: ``__TOOL_EVENT__:<json>``
                and private ``__TOOL_HISTORY__:<json>`` (``services/tool_call_events.py``),
                ``__PLAN_EVENT__:<json>`` for the turn's steps (JAN-316,
                ``services/plan_step_events.py``), and the deprecated
                ``__TOOL_CALL__:<tool_name>`` / ``__TOOL_RESULT__:<tool_name>``.
        """
        turn = plan_step_events.TurnEventStream()
        try:
            llm, tools = (offered.model(self.llm), offered.every()) if offered else (self.llm, tools)
            steps = steps_allowed(step_limit)
            executor = AgentLoop(llm, tools, AGENT_PROMPT, message_formatter=message_formatter, max_steps=steps)

            async for event in agent_events(
                executor,
                system_prompt=system_prompt,
                history=history,
                user_message=user_message,
                attachments=attachments,
                replay_tool_calls=bool(tools),
                step_limit=step_limit,
            ):
                event_type, tool_name = event.get("event"), event.get("name")
                for frame in turn.observe(event):
                    yield frame
                if event_type == "on_tool_start" and tool_name:
                    yield f"__TOOL_CALL__:{tool_name}"
                elif event_type == "on_tool_end" and tool_name:
                    yield f"__TOOL_RESULT__:{tool_name}"
                elif event_type == "on_chat_model_stream":
                    text = plan_step_events.chunk_text(event.get("data", {}).get("chunk"))
                    if text:
                        yield turn.text.text(text)
            # A step whose calls LangChain answered without a tool run is still open.
            for frame in turn.finish():
                yield frame
        except Exception as e:
            for frame in turn.finish(failed=True):
                yield frame
            event_logger.log(models.EventType.ERROR, "LLMService", f"LLM Chat failed: {e}")
            yield f"\n\n[Error during chat]: {e}"

    def suggest_memory_compactions(self, facts: list[models.AgentMemoryFact]) -> list[dict]:
        """Suggest merged facts for overlapping active memories."""
        facts_payload = [
            {
                "id": fact.id,
                "summary": fact.summary,
                "detail": fact.detail,
                "source": fact.source.value,
                "created_at": fact.created_at.isoformat(),
                "updated_at": fact.updated_at.isoformat(),
            }
            for fact in facts
        ]

        template = """
        You compact related durable memory facts into cleaner synthesized facts.

        FACTS:
        {facts_text}

        Return JSON with this exact shape:
        {{
            "compactions": [
                {{
                    "summary": "merged durable fact",
                    "detail": "optional detail or null",
                    "source_ids": [1, 2]
                }}
            ]
        }}

        Rules:
        - Only compact facts that clearly overlap or repeat the same underlying information.
        - Each compaction must reference at least two source IDs from the input.
        - Preserve meaning; do not invent details that are not present in the input.
        - Prefer a small number of high-confidence merges.
        - Return an empty list when nothing should be compacted.
        """

        prompt = ChatPromptTemplate.from_template(template)
        chain = prompt | self.llm | JsonOutputParser()

        try:
            result = chain.invoke({"facts_text": json.dumps(facts_payload, default=str)})
            compactions = result.get("compactions", [])
            if not isinstance(compactions, list):
                return []
            return [item for item in compactions if isinstance(item, dict)]
        except Exception as e:
            event_logger.log(models.EventType.ERROR, "LLMService", f"Memory compaction suggestion failed: {e}")
            return []

    async def generate_conversation_title(self, first_user_message: str) -> str:
        """Generates a short title for a conversation from the first user message.

        Args:
            first_user_message: The first message the user sent in the conversation.

        Returns:
            A short title string. Falls back to a truncated version of the message if LLM fails.
        """
        fallback = first_user_message[:60].strip()
        if not fallback:
            fallback = "New Conversation"

        template = (
            "Generate a very short title (at most 6 words) that summarizes what this chat is about. "
            "Reply with only the title text and nothing else. "
            "Message: {message}"
        )
        prompt = ChatPromptTemplate.from_template(template)
        chain = prompt | self.llm | StrOutputParser()

        try:
            result = await chain.ainvoke({"message": first_user_message})
            title = result.strip().strip('"').strip("'")
            return title if title else fallback
        except Exception as e:
            event_logger.log(models.EventType.WARNING, "LLMService", f"Conversation title generation failed: {e}")
            return fallback
