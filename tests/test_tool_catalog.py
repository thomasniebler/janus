"""The Tools page groups every built-in registry entry; this keeps the placement table complete."""

from __future__ import annotations

from collections import defaultdict

from janus import tool_catalog
from janus.agent_tools import DEFAULT_TOOL_REGISTRY


def test_every_registry_entry_is_placed_and_no_placement_is_stale():
    """Every registry entry has a placement and no placement names a deleted entry."""
    entry_ids = [entry.id for entry in DEFAULT_TOOL_REGISTRY.entries()]

    assert set(entry_ids) - set(tool_catalog.PLACEMENTS) == set(), "add the new entry to tool_catalog.PLACEMENTS"
    assert set(tool_catalog.PLACEMENTS) - set(entry_ids) == set(), "remove placements of deleted entries"


def test_placements_use_declared_categories_and_names_are_not_blank():
    """Placements use declared categories and have non-blank service and line names."""
    category_ids = {category.id for category in tool_catalog.CATEGORIES}
    assert len(category_ids) == len(tool_catalog.CATEGORIES)
    for entry_id, placement in tool_catalog.PLACEMENTS.items():
        assert placement.category in category_ids, entry_id
        assert placement.service.strip() and placement.capability.strip(), entry_id


def test_a_service_stays_inside_one_category_and_lines_are_unique():
    """A service card sits in one category and no two entries share a line."""
    categories_of: dict[str, set[str]] = defaultdict(set)
    lines: dict[tuple[str, str], str] = {}
    for entry_id, placement in tool_catalog.PLACEMENTS.items():
        categories_of[placement.service].add(placement.category)
        key = (placement.service, placement.capability)
        assert key not in lines, f"{entry_id} and {lines[key]} share the line {key}"
        lines[key] = entry_id
    assert {service for service, found in categories_of.items() if len(found) > 1} == set()


def test_every_category_has_at_least_one_entry():
    """No category on the Tools page is empty."""
    used = {placement.category for placement in tool_catalog.PLACEMENTS.values()}
    assert used == {category.id for category in tool_catalog.CATEGORIES}


def test_unplaced_entry_falls_back_without_raising():
    """An entry nobody placed falls back to a named catch-all line."""
    placement = tool_catalog.placement_for("not.registered", "Some tool")

    assert placement.category == "janus"
    assert placement.capability == "Some tool"
