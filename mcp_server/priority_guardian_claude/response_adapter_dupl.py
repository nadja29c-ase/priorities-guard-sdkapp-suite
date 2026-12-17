# (duplicate) — exists because tool responses embed ChatGPT-specific fields.
#
# !! NOT COMPARED. This file names no single source file, so the 2026-08-09
# divergence sweep could not compare it. Unswept is not the same as clean.
# See doc/DUPL_DIVERGENCE_SWEEP_2026-08-09.md.
# Tool handlers in mcp_server/priority_guardian/tools/ are never modified.
# Post-OpenAI-approval refactor: move to mcp_server/shared/ and delete this file.

import json
from mcp import types as mcp_types

from mcp_server.priority_guardian_claude.handlers.resources_dupl import WIDGET_APP_DOMAIN, WIDGET_URI
from mcp_server.priority_guardian_claude.claude_result_facts import facts_for


def adapt_tool_result(
    result: mcp_types.CallToolResult,
    tool_name: str | None = None,
    arguments: dict | None = None,
) -> mcp_types.CallToolResult:
    """
    Adapt a shared tool result for Claude.

    Inc 09 (W4) — behaviour change, deliberate: the shared `assistant_guidance`
    block is NEVER forwarded to Claude. It carries ChatGPT conversational
    instructions; Anthropic's checklist and Directory Policy 2.A–2.G require
    Claude-visible text to describe what happened, not how Claude should behave.
    Until Inc 09 this function prepended that guidance to `content`.

    Claude's model reads `content`; structuredContent goes to the widget only
    (doc/structural_guideline_claude_vs_openai.md, "Model-Visible Channel").
    `content` is composed as:
        1. facts — derived from STRUCTURED fields by claude_result_facts.facts_for
           (never from a guidance string),
        2. the handler's own summary text,
        3. structuredContent.data serialized as JSON.

    structuredContent keeps everything except `assistant_guidance` and the
    nested OpenAI `_meta`. Top-level `_meta` is preserved. Always returns a new
    CallToolResult — never mutates the original.
    """
    existing_content = list(result.content) if result.content else []

    if result.structuredContent is None:
        return mcp_types.CallToolResult(
            content=existing_content,
            structuredContent=None,
            isError=result.isError,
            _meta=result.meta,
        )

    structured = result.structuredContent

    existing_text = ""
    if existing_content:
        first = existing_content[0]
        if getattr(first, "text", None):
            existing_text = first.text

    facts = facts_for(tool_name, structured, bool(result.isError), arguments)

    data = structured.get("data")
    data_str = json.dumps(data, ensure_ascii=False, indent=2) if data else ""

    parts = [p for p in [facts, existing_text, data_str] if p]
    new_content = (
        [mcp_types.TextContent(type="text", text="\n\n".join(parts))] if parts else existing_content
    )

    clean_structured = {
        k: v for k, v in structured.items()
        if k not in ("assistant_guidance", "_meta")
    }

    return mcp_types.CallToolResult(
        content=new_content,
        structuredContent=clean_structured,
        isError=result.isError,
        _meta=result.meta,
    )


def adapt_widget_tool_meta(result: mcp_types.CallToolResult) -> mcp_types.CallToolResult:
    """
    Add _meta.ui.resourceUri to widget tool results for display.

    MCP Apps standard: tool results with _meta.ui.resourceUri trigger
    the host to fetch and display the corresponding widget resource.
    Claude uses this pattern to show interactive UI after tool calls.

    Applies to: get_priorities, render_weekly_report, create_priority

    Only adds metadata if the result is not an error.

    Args:
        result: The CallToolResult from a widget tool (already adapted)

    Returns:
        New CallToolResult with _meta.ui.resourceUri added
    """
    # Don't add widget link to error results — return new object for consistency
    if result.isError:
        return mcp_types.CallToolResult(
            content=result.content,
            structuredContent=result.structuredContent,
            isError=result.isError,
            _meta=result.meta,
        )

    # Build new _meta with ui.resourceUri and ui.domain — defensive merge preserves existing ui keys.
    # Strip openai/outputTemplate: it's an OpenAI Apps SDK vendor key set by the shared tool
    # handler for the ChatGPT surface; Claude uses ui.resourceUri/ui.domain instead, so leaving
    # it in would leak an OpenAI-specific field into the Claude-facing _meta.
    existing_meta = {k: v for k, v in (result.meta or {}).items() if k != "openai/outputTemplate"}
    existing_ui = dict(existing_meta.get("ui", {}))
    existing_ui.update({"resourceUri": WIDGET_URI, "domain": WIDGET_APP_DOMAIN})
    new_meta = {**existing_meta, "ui": existing_ui}

    return mcp_types.CallToolResult(
        content=result.content,
        structuredContent=result.structuredContent,
        isError=result.isError,
        _meta=new_meta,
    )
