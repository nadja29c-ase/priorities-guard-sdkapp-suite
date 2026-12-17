"""
Claude-only `create_priority` surface — Inc 09 (W1).

WHY THIS EXISTS
The shared create_priority (mcp_server/priority_guardian/tools/create_priority.py)
requires `user_priority_name_verbatim`, `user_priority_type_verbatim` and, for
flexible priorities, `user_goal_verbatim` — fields asking the model to copy the
user's own words. They were added on ChatGPT because the model invented input
and called the tool without asking. They are a behavioural gate only: the
handler checks they are non-empty and NEVER sends them to the backend (its
payload is built from name/type/type-specific fields only, create_priority.py
"Step 3") and never logs their values.

Anthropic rejected the Claude listing (2026-12-16) for exactly this: "a
required field for the user's own messages, copied word for word". Directory
Policy 1.E: collect only what the tool needs. So on Claude:

  * the schema has no verbatim fields — required is ["name", "type"] plus the
    type-specific fields, checked here with factual error messages;
  * the guard against fabricated input is Claude's native approval prompt
    (destructiveHint=True on this tool) plus a factual precondition in the
    description (agreed mitigation, inc_09 §1).

HOW (copy-and-adjust, shared code untouched)
After Claude-side validation passes, this wrapper calls the SHARED handler so
the backend call, the fresh-list fetch and the widget payload stay on one code
path (no drift). The shared handler still enforces its ChatGPT gate, so the
wrapper fills those internal slots from the already-validated functional
values. Those slots are never sent to the backend, never logged and never
shown to Claude — the gate's purpose on Claude is served by the approval
prompt instead. ChatGPT is unaffected: it never routes through this module.
"""

from __future__ import annotations

from copy import deepcopy

from mcp import types as mcp_types

from mcp_server.priority_guardian.tools.create_priority import (
    INPUT_SCHEMA as SHARED_INPUT_SCHEMA,
    handle as shared_handle,
)

# Properties removed from the Claude schema, and why. The schema-drift invariant
# test (tests/unit/mcp_pg_claude/test_inc09_claude_surface.py) allows removal
# ONLY of properties listed here; every remaining property must equal the shared
# definition except for its description.
CLAUDE_REMOVED_PROPERTIES: dict[str, str] = {
    "user_priority_name_verbatim": "requests the user's own words verbatim (Policy 1.E; rejection reason 1)",
    "user_priority_type_verbatim": "requests the user's own words verbatim (Policy 1.E; rejection reason 1)",
    "user_goal_verbatim": "requests the user's own words verbatim (Policy 1.E; rejection reason 1)",
}

_PROPERTY_DESCRIPTIONS: dict[str, str] = {
    "name": "Name of the priority as provided by the user (max 100 characters).",
    "type": (
        "Priority type chosen by the user. 'deadline': a fixed external end date and concrete "
        "deliverables; progress is tracked as deliverables completed by that date. 'flexible': "
        "an ongoing commitment; progress is tracked as weekly hours against a target and a "
        "one-month goal. A date alone does not determine the type — a flexible priority also "
        "has a checkpoint date."
    ),
    "calendar_keyword": "Calendar keyword for this priority (optional). If omitted, the next available keyword is assigned.",
    "deadline": "Due date of a deadline priority, ISO format YYYY-MM-DD. Required when type is 'deadline'.",
    "weekly_hour_target": "Hours per week the user intends to spend on this priority. Required when type is 'flexible'.",
    "checkpoint_date": (
        "Date on which progress toward the one-month goal is evaluated, ISO format YYYY-MM-DD, "
        "typically about one month ahead. Required when type is 'flexible'."
    ),
    "initial_goal_text": (
        "The one-month goal for a flexible priority as provided by the user (max 200 characters). "
        "Required when type is 'flexible'."
    ),
}


def build_claude_input_schema() -> dict:
    schema = deepcopy(SHARED_INPUT_SCHEMA)
    for prop in CLAUDE_REMOVED_PROPERTIES:
        schema["properties"].pop(prop, None)
    schema["required"] = [r for r in schema["required"] if r not in CLAUDE_REMOVED_PROPERTIES]
    for prop, desc in _PROPERTY_DESCRIPTIONS.items():
        schema["properties"][prop]["description"] = desc
    return schema


CLAUDE_DESCRIPTION = (
    "Creates one Priority Guardian priority and returns the updated priority list, which the "
    "dashboard widget displays. A user can have up to 3 active priorities; each gets a calendar "
    "keyword (P1, P2 or P3), and calendar events whose titles contain that keyword count as time "
    "spent on it.\n\n"
    "Requires values the user has provided: a name and a type. A deadline priority also requires "
    "a due date; a flexible priority also requires a weekly hour target, a checkpoint date and a "
    "one-month goal. The server rejects calls with missing type-specific fields.\n\n"
    "Intended for: setting up a priority the user wants tracked against their calendar time.\n"
    "Not intended for: general advice on prioritising, planning or breaking down a project, or "
    "productivity questions."
)


def _error(code: str, message: str) -> mcp_types.CallToolResult:
    return mcp_types.CallToolResult(
        content=[mcp_types.TextContent(type="text", text=message)],
        structuredContent={"success": False, "error": code},
        isError=True,
    )


def _blank(v) -> bool:
    return not isinstance(v, str) or not v.strip()


def validate(arguments: dict) -> mcp_types.CallToolResult | None:
    """Functional validation for the Claude surface. Returns an error result or None."""
    if _blank(arguments.get("name")):
        return _error("missing_name", "Missing required field: name. A priority name is required (max 100 characters).")
    ptype = arguments.get("type")
    if ptype not in ("deadline", "flexible"):
        return _error("missing_type", "Missing or invalid field: type. It must be 'deadline' or 'flexible'.")
    if ptype == "deadline":
        if _blank(arguments.get("deadline")):
            return _error("missing_deadline", "Missing required field: deadline. A deadline priority requires a due date (YYYY-MM-DD).")
    else:
        hours = arguments.get("weekly_hour_target")
        if not isinstance(hours, (int, float)) or isinstance(hours, bool) or hours <= 0:
            return _error("missing_weekly_hours", "Missing or invalid field: weekly_hour_target. A flexible priority requires a weekly hour target greater than 0.")
        if _blank(arguments.get("checkpoint_date")):
            return _error("missing_checkpoint", "Missing required field: checkpoint_date. A flexible priority requires a checkpoint date (YYYY-MM-DD).")
        if _blank(arguments.get("initial_goal_text")):
            return _error("missing_goal", "Missing required field: initial_goal_text. A flexible priority requires a one-month goal (max 200 characters).")
    return None


async def handle_claude(user_id: str, correlation_id: str, arguments: dict) -> mcp_types.CallToolResult:
    error = validate(arguments)
    if error is not None:
        return error

    # Only the schema's functional fields are forwarded; anything else the caller
    # sent (including any verbatim-named key) is dropped.
    allowed = set(build_claude_input_schema()["properties"])
    forwarded = {k: v for k, v in arguments.items() if k in allowed}

    # Fill the shared ChatGPT gate's internal slots from validated functional values
    # (see module docstring). Not sent to the backend, not logged, not shown to Claude.
    forwarded["user_priority_name_verbatim"] = forwarded["name"]
    forwarded["user_priority_type_verbatim"] = forwarded["type"]
    if forwarded["type"] == "flexible":
        forwarded["user_goal_verbatim"] = forwarded["initial_goal_text"]

    return await shared_handle(user_id, correlation_id, forwarded)
