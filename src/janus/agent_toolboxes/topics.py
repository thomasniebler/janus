"""Topic-focused Janus agent tools."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, tool

from janus import models
from janus.agent_toolboxes.shared import ToolContext, run_isolated_tool_mutation
from janus.services import topic_links, topic_notes
from janus.services.topic_service import TopicService


def build_topic_tools(context: ToolContext) -> list[BaseTool]:
    """Build tools for reading and updating tracked topics."""
    service = TopicService(context.db)
    user_id = context.user.id

    @tool("list_topics")
    def list_topics(status: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        """List tracked topics for the current user."""
        parsed_status = models.TopicStatus(status) if status is not None else None
        return run_isolated_tool_mutation(
            context,
            TopicService,
            lambda mutation_service: mutation_service.list_topics(user_id, status=parsed_status, limit=limit),
        )

    @tool("create_topic")
    def create_topic(title: str, summary: str | None = None, pinned: bool | None = None) -> dict[str, Any]:
        """Create or confirm a manual tracked topic for the current user."""
        return run_isolated_tool_mutation(
            context,
            TopicService,
            lambda mutation_service: mutation_service.serialize_topic_summary(
                mutation_service.create_topic(
                    user_id=user_id,
                    title=title,
                    summary=summary,
                    pinned=pinned,
                )
            ),
        )

    @tool("search_topics")
    def search_topics(query: str, include_inactive: bool = False, limit: int = 10) -> list[dict[str, Any]]:
        """Search tracked topics by title or summary text; each comes with its notes, the newest first.

        A note matters for that topic only, such as a wish about one trip. When two notes disagree, the newer one
        holds. Topics that are still candidates are included.
        """
        statuses = [None] if include_inactive else [models.TopicStatus.ACTIVE, models.TopicStatus.CANDIDATE]
        found = run_isolated_tool_mutation(
            context,
            TopicService,
            lambda mutation_service: [
                topic
                for status in statuses
                for topic in mutation_service.list_topics(user_id, query=query, status=status, limit=limit)
            ],
        )
        return [{**topic, "notes": topic_notes.for_janus(context.db, user_id, topic["id"])} for topic in found[:limit]]

    @tool("get_topic_detail")
    def get_topic_detail(topic_id: int) -> dict[str, Any]:
        """Return one tracked topic with its notes (the newest first) and evidence."""
        detail = service.get_topic_detail(user_id, topic_id)
        return {**detail, "notes": topic_notes.for_janus(context.db, user_id, topic_id)}

    @tool("update_topic_state")
    def update_topic_state(topic_id: int, status: str, pinned: bool | None = None) -> dict[str, Any]:
        """Update a tracked topic's lifecycle state and optional pin flag."""
        return run_isolated_tool_mutation(
            context,
            TopicService,
            lambda mutation_service: mutation_service.get_topic_detail(
                user_id,
                mutation_service.update_topic(
                    user_id=user_id,
                    topic_id=topic_id,
                    status=models.TopicStatus(status),
                    pinned=pinned,
                ).id,
            ),
        )

    @tool("link_to_topic")
    def link_to_topic(kind: topic_links.LinkKind, item_id: int, topic_id: int | None) -> dict[str, Any]:
        """Put one of the user's threads, tasks, automations or artifacts under the topic it is about.

        The user sees everything about a topic on its page. ``item_id`` is the thread_id, or the id of the task,
        automation or artifact. ``topic_id`` null takes it out of its topic again.
        """
        topic = run_isolated_tool_mutation(
            context, lambda db: db, lambda db: topic_links.set_topic(db, user_id, kind, item_id, topic_id)
        )
        return {"kind": kind, "item_id": item_id, "topic": topic}

    @tool("add_topic_note")
    def add_topic_note(topic_id: int, text: str) -> dict[str, Any]:
        """Keep something that matters for one of the user's topics only, as a note on that topic.

        Use it instead of add_memory_fact when the user asks you to remember something that says nothing outside the
        topic, such as how they want to travel on one trip. In a chat, use it only when the user asks: the nightly
        memory review learns the rest. When the user changed their mind, delete the old note (delete_topic_note).
        """
        note = run_isolated_tool_mutation(
            context, lambda db: db, lambda db: topic_notes.add(db, user_id, topic_id, text, by_user=False).id
        )
        return {"topic_id": topic_id, "note_id": note}

    @tool("delete_topic_note")
    def delete_topic_note(topic_id: int, note_id: int) -> dict[str, Any]:
        """Delete a note of one of the user's topics, when it no longer holds or the user asks for it."""
        run_isolated_tool_mutation(
            context, lambda db: db, lambda db: topic_notes.delete(db, user_id, topic_id, note_id)
        )
        return {"topic_id": topic_id, "note_id": note_id, "deleted": True}

    return [
        list_topics,
        create_topic,
        search_topics,
        get_topic_detail,
        update_topic_state,
        link_to_topic,
        add_topic_note,
        delete_topic_note,
    ]
