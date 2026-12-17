"""
Claude surface harness — Inc 09.

Dispatches tool calls through the REAL Claude dispatcher
(mcp_server.priority_guardian_claude.handlers.tools_dupl.call_tool_request)
against the same deterministic fake backend the ChatGPT snapshot uses
(tests/unit/mcp_pg/chatgpt_surface_snapshot.py), with authentication stubbed.

Used by the Inc 09 compliance tests to scan EVERY Claude-visible result text
(success and error paths) for the banned R1/R2 phrase sets.
"""

from __future__ import annotations

import asyncio
import copy
import importlib
from unittest.mock import patch

from mcp import types as mcp_types

from tests.unit.mcp_pg import chatgpt_surface_snapshot as base

USER_ID = base.USER_ID
CORRELATION_ID = base.CORRELATION_ID


def claude_visible_text(result: mcp_types.CallToolResult) -> str:
    """Everything in a result that reaches Claude's model: the content text blocks.

    Per doc/structural_guideline_claude_vs_openai.md ("Model-Visible Channel"),
    Claude's model reads `content`; structuredContent goes to the widget only.
    """
    return "\n".join(getattr(b, "text", "") or "" for b in (result.content or []))


async def _dispatch_all_async(cases):
    from mcp_server.priority_guardian_claude.handlers import tools_dupl as claude_dispatch

    async def fake_auth(name, meta):
        return {"user_id": USER_ID, "correlation_id": CORRELATION_ID}

    patchers = [patch.object(claude_dispatch, "authenticate_request", fake_auth)]
    for mod_name in base._tool_modules():
        mod = importlib.import_module(mod_name)
        for fname, fake in base._FAKES.items():
            if hasattr(mod, fname):
                patchers.append(patch.object(mod, fname, fake))
    for p in patchers:
        p.start()
    out = {}
    try:
        for case_name, tool_name, args in cases:
            base._STATE.clear()
            base._STATE.update({"calendar_connected": False, **base.CASE_STATE.get(case_name, {})})
            req = mcp_types.CallToolRequest(
                method="tools/call",
                params=mcp_types.CallToolRequestParams(name=tool_name, arguments=copy.deepcopy(args)),
            )
            out[case_name] = await claude_dispatch.call_tool_request(req)
    finally:
        for p in reversed(patchers):
            p.stop()
    return out


def dispatch_all(cases) -> dict[str, mcp_types.CallToolResult]:
    return asyncio.run(_dispatch_all_async(cases))
