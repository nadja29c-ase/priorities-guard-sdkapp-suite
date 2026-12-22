"""
Integration tests for edit_board new operations.

Invariant under test: All edit_board operations are non-destructive
with respect to existing priorities.

Tests:
1. test_add_thought_item_preserves_priorities — add item to board with P1/P2, verify priorities unchanged
2. test_add_tag_preserves_priorities — add tag to board with priorities, verify priorities unchanged
3. test_remove_tag_preserves_priorities — remove tag from board with priorities, verify priorities unchanged
4. (removed in Inc B — see test_inc_b_shared_fixes.py::test_edit_board_add_thought_item_is_persisted) shows new item
"""

import pytest
from unittest.mock import AsyncMock, patch
from mcp_server.clarity.tools.edit_board import handle as edit_handle


# ============================================================================
# Test Fixtures
# ============================================================================


def make_cluster(name, items=None, subclusters=None, priority=None, tags=None):
    """Helper to create cluster dicts."""
    return {
        "cluster_name": name,
        "thought_items": items or [],
        "subclusters": subclusters or [],
        "tags": tags or [],
        "priority": priority,
    }


def make_subcluster(name, items=None, priority=None, tags=None):
    """Helper to create subcluster dicts."""
    return {
        "subcluster_name": name,
        "thought_items": items or [],
        "tags": tags or [],
        "priority": priority,
    }


# ============================================================================
# Priority Preservation Integration Tests
# ============================================================================


class TestNewOperationsPriorityPreservation:
    """
    Integration tests verifying that new edit_board operations
    do NOT modify existing priorities.
    """

    @pytest.mark.asyncio
    async def test_add_thought_item_preserves_priorities(self):
        """
        add_thought_item to board with P1/P2 → priorities unchanged.
        """
        board = [
            make_cluster("Work", items=["task1"], priority={"rank": "P1", "reason": None}),
            make_cluster("Home", items=["chore"], priority={"rank": "P2", "reason": None}),
            make_cluster("Health", items=["exercise"]),
        ]

        result = await edit_handle(
            user_id="test-user",
            correlation_id="test-corr",
            arguments={
                "board": board,
                "operation": "add_thought_item",
                "parent_name": "Health",
                "text": "new thought item",
            },
        )

        assert result.isError is None or result.isError is False
        clusters = result.structuredContent["clusters"]

        # Verify P1/P2 are still intact
        work = next(c for c in clusters if c["cluster_name"] == "Work")
        home = next(c for c in clusters if c["cluster_name"] == "Home")
        health = next(c for c in clusters if c["cluster_name"] == "Health")

        assert work["priority"]["rank"] == "P1"
        assert home["priority"]["rank"] == "P2"
        assert health["priority"] is None

        # Verify new item was added
        assert "new thought item" in health["thought_items"]

    @pytest.mark.asyncio
    async def test_add_thought_item_preserves_thought_item_priorities(self):
        """
        add_thought_item when existing items have priorities → priorities unchanged.
        """
        board = [
            make_cluster("Work", items=[
                {"text": "important task", "priority": {"rank": "P1", "reason": None}},
                "regular task",
            ]),
        ]

        result = await edit_handle(
            user_id="test-user",
            correlation_id="test-corr",
            arguments={
                "board": board,
                "operation": "add_thought_item",
                "parent_name": "Work",
                "text": "new task",
            },
        )

        assert result.isError is None or result.isError is False
        clusters = result.structuredContent["clusters"]

        # Verify thought item priority preserved
        work = clusters[0]
        assert work["thought_items"][0]["priority"]["rank"] == "P1"

        # Verify new item was added
        assert "new task" in work["thought_items"]

    @pytest.mark.asyncio
    async def test_add_tag_preserves_priorities(self):
        """
        add_tag to board with priorities → priorities unchanged.
        """
        board = [
            make_cluster("Work", items=["task"], priority={"rank": "P1", "reason": None}),
            make_cluster("Home", items=["chore"], priority={"rank": "P2", "reason": None}),
        ]

        result = await edit_handle(
            user_id="test-user",
            correlation_id="test-corr",
            arguments={
                "board": board,
                "operation": "add_tag",
                "target_name": "Work",
                "tag": "research",
            },
        )

        assert result.isError is None or result.isError is False
        clusters = result.structuredContent["clusters"]

        # Verify priorities unchanged
        work = next(c for c in clusters if c["cluster_name"] == "Work")
        home = next(c for c in clusters if c["cluster_name"] == "Home")

        assert work["priority"]["rank"] == "P1"
        assert home["priority"]["rank"] == "P2"

        # Verify tag was added
        assert "research" in work["tags"]

    @pytest.mark.asyncio
    async def test_remove_tag_preserves_priorities(self):
        """
        remove_tag from board with priorities → priorities unchanged.
        """
        board = [
            make_cluster("Work", items=["task"], priority={"rank": "P1", "reason": None}, tags=["research"]),
            make_cluster("Home", items=["chore"], priority={"rank": "P2", "reason": None}),
        ]

        result = await edit_handle(
            user_id="test-user",
            correlation_id="test-corr",
            arguments={
                "board": board,
                "operation": "remove_tag",
                "target_name": "Work",
                "tag": "research",
            },
        )

        assert result.isError is None or result.isError is False
        clusters = result.structuredContent["clusters"]

        # Verify priorities unchanged
        work = next(c for c in clusters if c["cluster_name"] == "Work")
        home = next(c for c in clusters if c["cluster_name"] == "Home")

        assert work["priority"]["rank"] == "P1"
        assert home["priority"]["rank"] == "P2"

        # Verify tag was removed
        assert "research" not in work["tags"]

    @pytest.mark.asyncio
    async def test_add_thought_item_preserves_subcluster_priorities(self):
        """
        add_thought_item when subclusters have priorities → priorities unchanged.
        """
        board = [
            make_cluster("Work", subclusters=[
                make_subcluster("Urgent", items=["task"], priority={"rank": "P1", "reason": None}),
                make_subcluster("Later", items=["other"]),
            ]),
        ]

        result = await edit_handle(
            user_id="test-user",
            correlation_id="test-corr",
            arguments={
                "board": board,
                "operation": "add_thought_item",
                "parent_name": "Later",
                "text": "new thought",
            },
        )

        assert result.isError is None or result.isError is False
        clusters = result.structuredContent["clusters"]

        # Verify subcluster priority preserved
        work = clusters[0]
        urgent = next(s for s in work["subclusters"] if s["subcluster_name"] == "Urgent")
        later = next(s for s in work["subclusters"] if s["subcluster_name"] == "Later")

        assert urgent["priority"]["rank"] == "P1"

        # Verify new item was added
        assert "new thought" in later["thought_items"]


# TestAddThenSavePersists removed in Inc B (it imported the deleted save_board module and
# could not run). Replacement: tests/unit/mcp_clarity/test_inc_b_shared_fixes.py::
# test_edit_board_add_thought_item_is_persisted.
