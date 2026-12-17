# (duplicate) — exists because shared list_tools() embeds ChatGPT-specific _meta.
#
# !! NOT COMPARED. This file names no single source file, so the 2026-08-09
# divergence sweep could not compare it. Unswept is not the same as clean.
# See doc/DUPL_DIVERGENCE_SWEEP_2026-08-09.md.
# Reads from mcp_server/priority_guardian/tools/ (source of truth — never modified here).
# Post-OpenAI-approval refactor: move to mcp_server/shared/ and delete this file.

from copy import deepcopy
from mcp import types as mcp_types

from mcp_server.priority_guardian.tools import TOOL_REGISTRY
from mcp_server.priority_guardian_claude.response_adapter_dupl import WIDGET_URI, WIDGET_APP_DOMAIN
from mcp_server.priority_guardian_claude.create_priority_claude import (
    CLAUDE_DESCRIPTION as _CREATE_PRIORITY_CLAUDE_DESCRIPTION,
    CLAUDE_REMOVED_PROPERTIES as _CREATE_PRIORITY_REMOVED_PROPERTIES,
    build_claude_input_schema as _build_create_priority_claude_schema,
)

# ============================================================================
# Claude tool surface — Inc 09 (W2/W3/W5)
# ============================================================================
#
# The Claude surface is defined EXPLICITLY here, not derived from the shared
# registry's `visibility` field (which serves ChatGPT). Three disjoint sets:
#
#   CLAUDE_MODEL_TOOL_NAMES     listed; _meta.ui.visibility ["model"] (or
#                               ["model","app"] for get_priorities, which the
#                               widget also calls). The model can call them.
#   CLAUDE_APP_ONLY_TOOL_NAMES  listed; _meta.ui.visibility ["app"]. Called only
#                               by the Claude widget via app.callServerTool; per
#                               the MCP Apps spec (2026-01-26) hosts hide them
#                               from the model and reject app calls to tools
#                               whose visibility lacks "app". Listed, not hidden:
#                               no Anthropic page confirms widget calls to tools
#                               absent from tools/list are permitted (inc_09 R4).
#   CLAUDE_EXCLUDED_TOOL_NAMES  not listed AND rejected by the Claude dispatcher.
#
# The dispatcher (handlers/tools_dupl.py) rejects any name outside
# CLAUDE_CALLABLE_TOOL_NAMES. Listing and visibility are NOT access control —
# server-side authorization (JWT + pg.access + per-user backend queries) is.
#
# Widget-called set verified against the Claude widget source and built bundle
# (widget-react/src/App.tsx, components/ConnectionStatus.tsx,
# widgets/pg-dashboard-claude.html): exactly get_priorities plus the 11 app-only
# tools below; every call site uses a literal tool name.

CLAUDE_MODEL_TOOL_NAMES: frozenset[str] = frozenset({
    "create_priority",
    "get_priorities",
    "get_priority_events",
    "render_weekly_report",
    "get_patterns",
    "onboarding_calendar_setup",
    "delete_my_priority_guardian_data",
})

# Model-visible tools the widget also calls.
_CLAUDE_MODEL_AND_APP_TOOL_NAMES: frozenset[str] = frozenset({"get_priorities"})

CLAUDE_APP_ONLY_TOOL_NAMES: frozenset[str] = frozenset({
    "add_priority",
    "update_priority",
    "delete_priority",
    "add_deliverable",
    "update_deliverable",
    "delete_deliverable",
    "add_goal",
    "update_goal",
    "delete_goal",
    "connect_google_calendar",
    "disconnect_google_calendar",
})

CLAUDE_EXCLUDED_TOOL_NAMES: dict[str, str] = {
    # W2 (approved): persists nothing, echoes input back, and requires the user's
    # verbatim words (user_reflection_verbatim / user_action_verbatim).
    "inspect_adapt": "removed from Claude (Inc 09 W2): verbatim-input, no persistent effect",
    # W5: the Claude widget never calls it (0 references in widget-react/src and in the
    # built widgets/pg-dashboard-claude.html), so it is neither listed nor callable here.
    "record_widget_diagnostic": "not used by the Claude widget (Inc 09 W5)",
}

CLAUDE_CALLABLE_TOOL_NAMES: frozenset[str] = CLAUDE_MODEL_TOOL_NAMES | CLAUDE_APP_ONLY_TOOL_NAMES

# Tools that render the widget (need _meta.ui.resourceUri in tool definition)
_WIDGET_TOOL_NAMES = {"get_priorities", "render_weekly_report", "create_priority"}

# Claude-specific readOnlyHint overrides.
#
# get_priorities is declared read_only_hint=True in the shared ToolDefinition and stays
# that way for ChatGPT (that app is published; this is not the moment to change its
# descriptor). On the Claude surface it is False, because the tool DOES modify persistent
# state on essentially every call:
#
#   1. ALWAYS (connected happy path): GET /calendar/time-allocation sets
#      connection.last_used_at (calendar_service.py:460, :498). calendar_service issues no
#      commit of its own — get_db() commits at successful request teardown
#      (backend/core/database.py:50), so the UPDATE lands on every call.
#   2. CONDITIONALLY: POST /snapshots/ensure inserts pg_weekly_snapshots rows and updates
#      aggregates (snapshot_service.py:393). This leg CAN no-op — it returns at
#      snapshot_service.py:151-158 when no weeks are missing — so it is the weaker half of
#      the case, not the load-bearing one.
#   3. CONDITIONALLY: expired-token refresh rewrites the connection's encrypted token and
#      commits (google_token_management.py:200-204). Shared with the other Google-reading
#      tools and left alone — session maintenance is defensible as read-only.
#
# MCP schema defines readOnlyHint as "the tool does not modify its environment". (1) makes
# that false unconditionally. Superseded rationale, kept here so it is not re-derived: the
# shared definition's comment argued the snapshot write was "invisible bookkeeping" — that
# reasoning addressed (2) only and never accounted for (1).
_CLAUDE_READ_ONLY_HINT_OVERRIDES: dict[str, bool] = {
    "get_priorities": False,
}

# Claude-specific destructiveHint overrides.
# create_priority has destructive_hint=False in shared ToolDefinition to preserve
# ChatGPT UX — ChatGPT shows confirmation UI for destructiveHint=True on public tools.
# Anthropic policy §5E requires True for any tool that writes data. On Claude it is also
# the agreed guard against fabricated input (native approval prompt; inc_09 §1).
# All app-only write tools already carry destructive_hint=True in the shared registry.
#
# get_priorities follows create_priority's precedent: it writes, so the Claude surface
# declares it destructive while ChatGPT keeps the non-confirming descriptor.
_CLAUDE_DESTRUCTIVE_HINT_OVERRIDES: dict[str, bool] = {
    "create_priority": True,
    "get_priorities": True,
}

# ============================================================================
# Claude-only description/schema overrides (compliance surface split)
# ============================================================================
#
# mcp_server/priority_guardian/tools/*.py is shared with the published ChatGPT app.
# Its descriptions carry conversational instructions for the ChatGPT model. On
# Claude, descriptions state what the tool does, its inputs/outputs, factual
# preconditions and when it applies (Directory Policy 2.A–2.B) — not how Claude
# should behave (pre-submission checklist, "Avoid prompt-injection patterns").
# Inc 09 W4 rewrote every model-visible description below in that register.
# App-only tools keep the shared text (already factual; verified by the Inc 09
# banned-phrase tests, which run over the whole Claude tools/list).
_CLAUDE_DESCRIPTION_OVERRIDES: dict[str, str] = {
    "create_priority": _CREATE_PRIORITY_CLAUDE_DESCRIPTION,

    "get_priorities": (
        "Returns the user's Priority Guardian priorities with their deliverables, goals, "
        "calendar keywords and current-week tracked hours, plus the Google Calendar connection "
        "status. The dashboard widget displays the result. The call also updates the calendar "
        "connection's last-used record and may create a weekly tracking snapshot.\n\n"
        "Intended for: showing the user's saved priorities, dashboard or progress.\n"
        "Not intended for: advice on what to prioritise or work on, planning or breaking down "
        "projects, or general productivity questions."
    ),

    "get_priority_events": (
        "Returns the current week's calendar events for one priority (priorityEvents), for "
        "breaking down the time spent within that priority. render_weekly_report accepts "
        "groupings derived from these events (semantic_groupings with semantic_target) and "
        "displays them as a breakdown in the chart.\n\n"
        "Event-level data exists only for the current week; for a past week the result is an "
        "error stating that a breakdown is unavailable.\n\n"
        "Intended for: a breakdown of time within a single priority (e.g. 'break down my P1 "
        "time'). Not intended for: the weekly report itself, which render_weekly_report returns "
        "directly."
    ),

    "render_weekly_report": (
        "Returns the user's weekly report — time invested in each priority and non-priority "
        "time — and displays it as a pie chart in the widget. Defaults to the current week; "
        "week_start selects a past week. With semantic_groupings and semantic_target, the chart "
        "replaces that slice with the given subcategories (current week only).\n\n"
        "Intended for: questions about the user's week, progress or hours, a weekly summary or "
        "reflection, and displaying a breakdown after get_priority_events.\n"
        "Not intended for: priority setup, or trends across weeks (get_patterns returns those)."
    ),

    "get_patterns": (
        "Returns behavioural patterns detected in the user's priority tracking history: "
        "consistency streaks, low investment in a priority (flexible priorities, or deadline "
        "priorities close to their deadline), frequent priority switching, and how priorities "
        "held up under calendar pressure. Requires at least 4 completed weeks of tracking data; "
        "with fewer, the result states how many weeks are available. Results change only when "
        "tracking data changes.\n\n"
        "Intended for: questions about trends or patterns over time, and weekly reflection.\n"
        "Not intended for: onboarding (not enough data yet) or editing priorities."
    ),

    "onboarding_calendar_setup": (
        "Returns onboarding information about how Priority Guardian tracks calendar time, "
        "together with the user's data for that step: the priorities and their keywords "
        "(keyword_education), the current week's tracking data (first_weekly_report), or how "
        "progress is reviewed over time (reflection_setup).\n\n"
        "Preconditions: at least one priority exists and Google Calendar is connected through "
        "the dashboard; otherwise the result states what is missing. This tool does not create "
        "the connection. The server validates the phase but does not store or enforce phase "
        "order.\n\n"
        "Intended for: users who have not completed onboarding."
    ),

    # App-only, but its description is published in tools/list. The shared text ("Delete a
    # priority and its deliverables") overstated the effect: the backend RETIRES the priority
    # (priorities_router.py delete_priority: status='retired', keyword cleared) and keeps its
    # deliverables, goals and history. Policy 2.B: descriptions must precisely match.
    "delete_priority": (
        "Retires a priority (called by the dashboard widget): its status becomes 'retired' and its "
        "calendar keyword is freed for reuse. Its deliverables, goals and tracking history are kept "
        "as part of the weekly history and patterns; delete_my_priority_guardian_data removes them. "
        "Requires confirm=true."
    ),

    "delete_my_priority_guardian_data": (
        "Permanently deletes the user's Priority Guardian data. This cannot be undone.\n\n"
        "Deletes: priorities with their goals and deliverables; weekly progress snapshots and "
        "tracking history; the Google Calendar connection (access is revoked at Google); "
        "Priority Guardian authorization data.\n"
        "Does not delete: a limited security audit record (kept up to 90 days); data belonging "
        "to other Priority Guard apps; the shared Priority Guard sign-in identity.\n\n"
        "Precondition: the user has explicitly asked to delete their Priority Guardian data. "
        "The tool is annotated as destructive, so Claude asks for approval before it runs unless "
        "the user's permission settings let it run automatically.\n\n"
        "Not intended for: deleting a single priority (done in the dashboard), disconnecting "
        "Google Calendar while keeping priorities (done in the dashboard), or deleting an "
        "account across all Priority Guard apps (handled by support)."
    ),
}

# Claude-only schema *property description* patches for tools whose schema is otherwise
# shared verbatim. Only the "description" string at each path is replaced. create_priority
# is NOT here: its Claude schema is built by create_priority_claude.build_claude_input_schema
# (verbatim properties removed — see CLAUDE_REMOVED_PROPERTIES there).
#
# Invariant (tests/unit/mcp_pg_claude/test_inc09_claude_surface.py,
# test_claude_schemas_cannot_drift_from_shared_validation): for EVERY listed tool, every
# property present in the Claude schema equals the shared property except `description`;
# a property may be absent only if listed in a declared removal map; `required` equals the
# shared `required` minus removed properties; additionalProperties is unchanged.
_CLAUDE_SCHEMA_DESCRIPTION_PATCHES: dict[str, dict[tuple, str]] = {
    "onboarding_calendar_setup": {
        ("properties", "phase"): (
            "Onboarding step: keyword_education (how keyword tracking works, with the user's "
            "priorities and keywords), first_weekly_report (the current week's tracking data), "
            "or reflection_setup (how progress is reviewed over time). The server does not "
            "store or enforce phase order."
        ),
    },
    "get_priority_events": {
        ("properties", "semantic_target"): (
            "Keyword of the priority whose current-week calendar events are returned (P1, P2 or P3)."
        ),
    },
    "render_weekly_report": {
        ("properties", "semantic_groupings"): (
            "Subcategories for one slice of the chart. Together with semantic_target, the chart "
            "replaces that slice with these subcategory slices. For 'other', the categories "
            "describe non-priority time; for P1/P2/P3, they are derived from the events "
            "returned by get_priority_events. Current week only."
        ),
        ("properties", "semantic_target"): (
            "The slice that semantic_groupings replaces: P1, P2, P3, or 'other' (non-priority time)."
        ),
    },
}

# Properties removed from a Claude schema, per tool (for the drift invariant).
CLAUDE_SCHEMA_REMOVED_PROPERTIES: dict[str, frozenset[str]] = {
    "create_priority": frozenset(_CREATE_PRIORITY_REMOVED_PROPERTIES),
}


def _patch_schema_descriptions(schema: dict, patches: dict[tuple, str]) -> dict:
    """Replace only the "description" string at each path of a deep-copied schema."""
    for path, new_description in patches.items():
        node = schema
        for key in path:
            node = node[key]
        node["description"] = new_description
    return schema


def claude_input_schema(tool_name: str) -> dict:
    """The input schema Claude sees for a tool."""
    if tool_name == "create_priority":
        return _build_create_priority_claude_schema()
    schema = deepcopy(TOOL_REGISTRY[tool_name].input_schema)
    if tool_name in _CLAUDE_SCHEMA_DESCRIPTION_PATCHES:
        schema = _patch_schema_descriptions(schema, _CLAUDE_SCHEMA_DESCRIPTION_PATCHES[tool_name])
    return schema


def _claude_tool_meta(tool_name: str) -> dict:
    if tool_name in CLAUDE_APP_ONLY_TOOL_NAMES:
        ui: dict = {"visibility": ["app"]}
    elif tool_name in _CLAUDE_MODEL_AND_APP_TOOL_NAMES:
        ui = {"visibility": ["model", "app"]}
    else:
        ui = {"visibility": ["model"]}
    if tool_name in _WIDGET_TOOL_NAMES:
        ui.update({"resourceUri": WIDGET_URI, "domain": WIDGET_APP_DOMAIN})
    return {"ui": ui}


async def list_tools_for_claude() -> list[mcp_types.Tool]:
    """
    Build the MCP tools/list for Claude.

    Lists exactly CLAUDE_CALLABLE_TOOL_NAMES (model-visible + app-only), each with
    `_meta.ui.visibility`, ToolAnnotations (title, readOnlyHint, destructiveHint,
    openWorldHint) and the Claude description/schema. No OpenAI Apps SDK fields.
    Sorted by name for deterministic output.
    """
    tools = []
    for name in sorted(CLAUDE_CALLABLE_TOOL_NAMES):
        tool_def = TOOL_REGISTRY[name]

        tool = mcp_types.Tool(
            name=name,
            description=_CLAUDE_DESCRIPTION_OVERRIDES.get(name, tool_def.description),
            inputSchema=claude_input_schema(name),
            _meta=_claude_tool_meta(name),
        )
        tool.annotations = mcp_types.ToolAnnotations(
            title=tool_def.title,
            readOnlyHint=_CLAUDE_READ_ONLY_HINT_OVERRIDES.get(name, tool_def.read_only_hint),
            destructiveHint=_CLAUDE_DESTRUCTIVE_HINT_OVERRIDES.get(name, tool_def.destructive_hint),
            openWorldHint=tool_def.open_world_hint,
        )
        tools.append(tool)
    return tools
