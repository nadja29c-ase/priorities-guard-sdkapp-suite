"""
Unit tests for MindSort's server-side gates after Inc A (2026-12-20).

Until Inc A these tested the free-text provenance gates (`*_verbatim` fields), removed
after the Anthropic Directory rejection of 2026-12-16 (Policy 1.E). What remains, and is
tested here, are the deterministic gates:

- organize_thoughts saves only when user_confirmed_no_more_thoughts is true;
- start_prioritization_flow rejects the removed fields (unknown keys) and any priority
  without a criterion (`reason`), before reading or writing the board.

What these tests do NOT prove: that the user actually confirmed or chose anything —
the booleans and reasons are model-reported (Clarity_known_limitations.md §7).
"""

from unittest.mock import AsyncMock, patch

import pytest

CLUSTERS = [{"cluster_name": "Home", "thought_items": ["fix tap", "buy present"]}]


class TestOrganizeThoughtsCompletionGate:
    """organize_thoughts: completion gate without any free-text field."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("args", [
        {"clusters": CLUSTERS},
        {"clusters": CLUSTERS, "user_confirmed_no_more_thoughts": False, "thoughts_exhausted": True},
    ])
    async def test_unconfirmed_is_rejected_and_nothing_saved(self, args):
        """Would still pass: a gate that rejects for a different error code."""
        from mcp_server.clarity.tools.organize_thoughts import handle
        with patch("mcp_server.clarity.tools.organize_thoughts.persist_cluster",
                   new_callable=AsyncMock) as persist:
            result = await handle(user_id="test", correlation_id="test", arguments=args)
        assert result.isError is True
        assert result.structuredContent["error"] == "thoughts_not_confirmed"
        persist.assert_not_called()

    @pytest.mark.asyncio
    async def test_confirmed_saves_without_any_verbatim_field(self):
        """Would still pass: a save with the wrong cluster payload."""
        from mcp_server.clarity.tools.organize_thoughts import handle
        with patch("mcp_server.clarity.tools.organize_thoughts.persist_cluster",
                   new_callable=AsyncMock) as persist:
            persist.return_value = "cid-1"
            result = await handle(
                user_id="test", correlation_id="test",
                arguments={"clusters": CLUSTERS, "user_confirmed_no_more_thoughts": True,
                           "thoughts_exhausted": True},
            )
        assert not result.isError
        persist.assert_called_once()

    def test_schema_has_no_verbatim_field(self):
        from mcp_server.clarity.tools.organize_thoughts import INPUT_SCHEMA
        assert not [k for k in INPUT_SCHEMA["properties"] if "verbatim" in k]
        assert "user_confirmed_no_more_thoughts" in INPUT_SCHEMA["required"]


class TestStartPrioritizationFlowGates:
    """start_prioritization_flow: removed fields rejected; criterion required per priority."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("args,code", [
        ({"user_priorities_verbatim": "Test is my P1",
          "priorities": [{"name": "Test", "rank": "P1", "reason": "relief"}]}, "unknown_top_level_fields"),
        ({"user_prioritization_criterion_verbatim": "relief",
          "priorities": [{"name": "Test", "rank": "P1", "reason": "relief"}]}, "unknown_top_level_fields"),
        ({"priorities": [{"name": "Test", "rank": "P1"}]}, "missing_reason"),
        ({"priorities": [{"name": "Test", "rank": "P1", "reason": "  "}]}, "missing_reason"),
    ])
    async def test_rejected_before_any_read_or_write(self, args, code):
        """Would still pass: a guard that fires after a read but before the write."""
        from mcp_server.clarity.tools.start_prioritization_flow import handle
        with patch("mcp_server.clarity.tools.start_prioritization_flow.get_cluster",
                   new_callable=AsyncMock) as get, \
             patch("mcp_server.clarity.tools.start_prioritization_flow.persist_cluster",
                   new_callable=AsyncMock) as persist:
            result = await handle(user_id="test", correlation_id="test", arguments=args)
        assert result.isError is True
        assert result.structuredContent["error"] == code
        assert result.structuredContent["state_modified"] is False
        get.assert_not_called()
        persist.assert_not_called()

    @pytest.mark.asyncio
    async def test_valid_priority_with_reason_is_saved(self):
        """Would still pass: the reason saved under a different key."""
        from mcp_server.clarity.tools.start_prioritization_flow import handle
        with patch("mcp_server.clarity.tools.start_prioritization_flow.get_cluster",
                   new_callable=AsyncMock) as get, \
             patch("mcp_server.clarity.tools.start_prioritization_flow.persist_cluster",
                   new_callable=AsyncMock) as persist:
            get.return_value = {"cluster_data": {"clusters": [
                {"cluster_name": "Test", "thought_items": ["item1"], "subclusters": []}]}}
            persist.return_value = "cid-1"
            result = await handle(
                user_id="test", correlation_id="test",
                arguments={"priorities": [{"name": "Test", "rank": "P1", "reason": "blocker"}]},
            )
        assert not result.isError
        persist.assert_called_once()
        assert result.structuredContent["clusters"][0]["priority"] == {"rank": "P1", "reason": "blocker"}
