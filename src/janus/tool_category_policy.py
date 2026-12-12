"""Per-user settings for the reading or writing toolboxes of a Tools page category.

A category setting sits between a toolbox's own ``tool_policies`` row and the user's mode (see
:mod:`janus.tool_policy` for how the layers resolve). This module stores and describes them; the resolution
itself lives in ``tool_policy`` because every switch lookup needs it.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from janus import event_logger, models, tool_catalog
from janus.tool_policy import (
    CHAT_MODE_ALWAYS,
    CHAT_MODES,
    SCOPE_READ,
    SCOPE_WRITE,
    SCOPES,
    UNCHANGED,
    CategoryError,
    ChatSwitchError,
    _category_rows,
)


def describe_category_policies(db: Session, user_id: int) -> list[dict[str, object]]:
    """Return every Tools page category with its stored ``read`` and ``write`` settings (``None`` = not set)."""
    rows = _category_rows(db, user_id)
    result: list[dict[str, object]] = []
    for category in tool_catalog.CATEGORIES:
        item: dict[str, object] = {"id": category.id, "name": category.name, "description": category.description}
        for scope in (SCOPE_READ, SCOPE_WRITE):
            row = rows.get((category.id, scope))
            item[scope] = {
                "unattended_allowed": row.unattended_allowed if row else None,
                "chat_mode": row.chat_mode if row and row.chat_mode in CHAT_MODES else None,
            }
        result.append(item)
    return result


def update_category_policy(
    db: Session,
    user_id: int,
    category: str,
    scope: str,
    *,
    unattended_allowed: bool | None | object = UNCHANGED,
    chat_mode: str | None | object = UNCHANGED,
) -> None:
    """Set a category's reading or writing switches; :data:`UNCHANGED` keeps a value, ``None`` clears it.

    Raises :class:`CategoryError` for an unknown category or scope and :class:`ChatSwitchError` for an unknown
    In chat value. A row with both values cleared is deleted. Allowing a category's writes unattended is
    logged as a warning event, like the blanket mode.
    """
    if category not in {known.id for known in tool_catalog.CATEGORIES} or scope not in SCOPES:
        raise CategoryError("Unknown tool category.")
    if chat_mode is not UNCHANGED and chat_mode is not None and chat_mode not in CHAT_MODES:
        raise ChatSwitchError(f"Unknown In chat setting: {chat_mode!r}.")
    row = db.scalar(
        select(models.ToolCategoryPolicy).where(
            models.ToolCategoryPolicy.user_id == user_id,
            models.ToolCategoryPolicy.category == category,
            models.ToolCategoryPolicy.scope == scope,
        )
    )
    if row is None:
        row = models.ToolCategoryPolicy(
            user_id=user_id, category=category, scope=scope, unattended_allowed=None, chat_mode=None
        )
        db.add(row)
    if unattended_allowed is not UNCHANGED:
        row.unattended_allowed = unattended_allowed  # type: ignore[assignment]
    if chat_mode is not UNCHANGED:
        row.chat_mode = chat_mode  # type: ignore[assignment]
    if row.unattended_allowed is None and row.chat_mode is None:
        if row in db.new:
            db.expunge(row)
        else:
            db.delete(row)
    else:
        row.updated_at = datetime.now(UTC).replace(tzinfo=None)  # type: ignore[assignment]
    db.commit()
    event_logger.log(
        models.EventType.WARNING
        if scope == SCOPE_WRITE and (unattended_allowed is True or chat_mode == CHAT_MODE_ALWAYS)
        else models.EventType.INFO,
        "ToolPolicy",
        "tool_policy.category_changed",
        {"user_id": user_id, "category": category, "scope": scope},
        user_id=user_id,
    )


__all__ = ["describe_category_policies", "update_category_policy"]
