"""
ChatGPT surface snapshot harness — Inc 09 (PG-Claude directory resubmission).

Purpose: prove the published ChatGPT app is BYTE-IDENTICAL before and after
Inc 09, which edits only the Claude surface. Captures:

  1. `list_tools()` from the shared registry — exactly what the ChatGPT server
     serves on tools/list.
  2. CallToolResult for a fixed set of (tool, arguments) cases, dispatched
     through the REAL ChatGPT dispatcher
     (mcp_server.priority_guardian.handlers.tools.call_tool_request), with:
       - authentication stubbed to a fixed user/correlation id, and
       - every `backend_*` name in every tool module patched to one
         deterministic fake backend (canned JSON per path).

Serialization: model_dump(mode="json", by_alias=True, exclude_none=False)
→ json.dumps(sort_keys=True, ensure_ascii=False, indent=2). Comparing that
text is the byte-identity check.

Baseline was captured at HEAD 83e22a0 BEFORE any Inc 09 change
(see chatgpt_surface_baseline.json). Regenerate ONLY deliberately:
    poetry run python -m tests.unit.mcp_pg.chatgpt_surface_snapshot --write
A regenerated baseline is a reviewed change to the published app's surface,
not a test fix.

Coverage is stated, not implied: `SNAPSHOT_COVERAGE` in the JSON records, per
case, whether the result was a success or an error result, so a case that
only exercises an error path cannot pass itself off as success-path coverage.
"""

from __future__ import annotations

import asyncio
import copy
import importlib
import json
import pkgutil
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

from mcp import types as mcp_types

BASELINE_PATH = Path(__file__).with_name("chatgpt_surface_baseline.json")

USER_ID = "00000000-0000-4000-8000-000000000001"
CORRELATION_ID = "snapshot-correlation-id"

# ---------------------------------------------------------------------------
# Deterministic fake backend
# ---------------------------------------------------------------------------

_PRIORITIES = [
    {
        "id": "pri-deadline-1",
        "name": "Launch feature X",
        "type": "deadline",
        "calendar_keyword": "P1",
        "status": "active",
        "deadline": "2030-02-15",
        "weekly_hour_target": None,
        "weekly_hour_actual": 4,
        "checkpoint_date": None,
        "deliverables": [
            {"id": "del-1", "name": "Design doc", "done": True},
            {"id": "del-2", "name": "Implementation", "done": False},
        ],
        "goals": [],
        "total_hours_invested": 12.5,
        "avg_target_achievement": None,
        "created_at": "2030-01-01T10:00:00Z",
        "updated_at": "2030-01-10T15:30:00Z",
    },
    {
        "id": "pri-flex-1",
        "name": "Learn Rust",
        "type": "flexible",
        "calendar_keyword": "P2",
        "status": "active",
        "deadline": None,
        "weekly_hour_target": 5,
        "weekly_hour_actual": 3,
        "checkpoint_date": "2030-02-28",
        "deliverables": [],
        "goals": [
            {"id": "goal-1", "text": "Complete first 10 chapters", "achieved": False},
        ],
        "total_hours_invested": 9.0,
        "avg_target_achievement": 0.6,
        "created_at": "2030-01-05T09:00:00Z",
        "updated_at": "2030-01-12T11:00:00Z",
    },
]






# Backend contract: every route answers {"success": bool, "data": {...}} (shapes
# taken from the existing handler tests, e.g. test_render_weekly_report_handler.py,
# test_create_priority_provenance.py).

_CURRENT_WEEK_REPORT = {
    "week_start": "2030-01-14",
    "week_end": "2030-01-20",
    "is_current_week": True,
    "google_connection": {"connected": True},
    "priorities": [
        {"id": "pri-deadline-1", "name": "Launch feature X", "type": "deadline",
         "calendar_keyword": "P1", "status": "active", "actual_hours": 4.0, "event_count": 2,
         "target_hours": None, "deadline_date": "2030-02-15", "days_remaining": 32,
         "deliverables_total": 2, "deliverables_completed": 1},
        {"id": "pri-flex-1", "name": "Learn Rust", "type": "flexible",
         "calendar_keyword": "P2", "status": "active", "actual_hours": 3.0, "event_count": 1,
         "target_hours": 5.0},
    ],
    "time_allocation": {
        "total_tracked_hours": 17.0,
        "keywords": {"P1": {"hours": 4.0, "event_count": 2}, "P2": {"hours": 3.0, "event_count": 1}},
        "other_hours": 10.0,
    },
    "all_events": [
        {"title": "P1 design review", "description": "", "start": "2030-01-14T09:00:00Z",
         "end": "2030-01-14T10:30:00Z", "matchedKeywords": ["P1"], "matched_keywords": ["P1"]},
        {"title": "P1 coding", "description": "", "start": "2030-01-15T09:00:00Z",
         "end": "2030-01-15T11:30:00Z", "matchedKeywords": ["P1"], "matched_keywords": ["P1"]},
        {"title": "P2 rust book", "description": "", "start": "2030-01-16T18:00:00Z",
         "end": "2030-01-16T21:00:00Z", "matchedKeywords": ["P2"], "matched_keywords": ["P2"]},
        {"title": "Team standup", "description": "", "start": "2030-01-14T08:00:00Z",
         "end": "2030-01-14T08:30:00Z", "matchedKeywords": [], "matched_keywords": []},
    ],
}

_PAST_WEEK_REPORT = {**copy.deepcopy(_CURRENT_WEEK_REPORT), "week_start": "2030-01-07",
                     "week_end": "2030-01-13", "is_current_week": False, "all_events": []}

_CALENDAR = {
    "week_start": "2030-01-14T00:00:00Z",
    "week_end": "2030-01-20T23:59:59Z",
    "keywords": {"P1": {"hours": 4.0, "event_count": 2}, "P2": {"hours": 3.0, "event_count": 1},
                 "P3": {"hours": 0.0, "event_count": 0}},
    "total_tracked_hours": 17.0,
    "other_hours": 10.0,
    "bar_segments": [
        {"keyword": "P1", "hours": 4.0}, {"keyword": "P2", "hours": 3.0}, {"keyword": "other", "hours": 10.0},
    ],
}

_PATTERNS_DATA = {
    "pattern_count": 2,
    "weeks_available": 6,
    "reason": "",
    "patterns": [
        {"pattern_type": "consistency_streak", "priority_id": "pri-flex-1", "keyword": "P2", "weeks": 4},
        {"pattern_type": "priority_switching", "retired_priorities": [
            {"name": "Old project", "goals_total": 2, "deliverables_total": 3}]},
    ],
}


# Per-case fake state, set by the capture loop (see CASE_STATE).
_STATE = {"calendar_connected": False}

# Cases that need the calendar to read as connected (disconnect's success path).
CASE_STATE = {"disconnect_google_calendar": {"calendar_connected": True}}


def _priorities_data() -> dict:
    return {
        "priorities": copy.deepcopy(_PRIORITIES),
        "google_connection": {"connected": True},
        "available_keywords": ["P3"],
    }


def _ok(data: dict) -> dict:
    return {"success": True, "data": data}


def _route(method: str, path: str) -> Any:
    p, _, query = path.partition("?")
    if method == "get":
        if p == "/api/priority-guardian/priorities":
            return _ok(_priorities_data())
        if p == "/api/priority-guardian/calendar/time-allocation":
            return _ok(copy.deepcopy(_CALENDAR))
        if p == "/api/priority-guardian/weekly-report":
            past = "week_start=2030-01-07" in query
            return _ok(copy.deepcopy(_PAST_WEEK_REPORT if past else _CURRENT_WEEK_REPORT))
        if p == "/api/priority-guardian/patterns":
            return _ok(copy.deepcopy(_PATTERNS_DATA))
        if p == "/api/priority-guardian/google/connection-status":
            # Not enveloped in the real contract (connect/disconnect read top-level keys).
            if _STATE["calendar_connected"]:
                return {"connected": True, "connected_at": "2030-01-01T09:00:00Z"}
            return {"connected": False}
        return {"success": False, "error": {"code": "NOT_FOUND", "message": f"no GET route {p}"}}
    if method == "post":
        if p == "/api/priority-guardian/priorities":
            data = _priorities_data()
            data.update({"priority": copy.deepcopy(_PRIORITIES[0]), "active_priority_count": 2})
            return _ok(data)
        if p == "/api/priority-guardian/snapshots/ensure":
            return _ok({"checked": 2, "created": 0, "errors": 0})
        if p == "/api/priority-guardian/delete-data":
            return _ok({"tables_affected": 5, "google_revocation_confirmed": True})
        if p == "/api/priority-guardian/disconnect":
            return _ok({"disconnected": True})
        if p == "/api/priority-guardian/google/initiate-connection":
            # Not enveloped in the real contract.
            return {"connect_url": "https://www.priority-guard.com/google/connect?t=snapshot",
                    "expires_in": 600, "token": "snapshot-connect-token"}
        # add deliverable / add goal: backend returns the refreshed priority list
        return _ok(_priorities_data())
    if method in ("put", "delete"):
        return _ok(_priorities_data())
    return {"success": False, "error": {"code": "UNKNOWN", "message": "unknown method"}}


def _make_fake(method: str):
    async def fake(path, *args, **kwargs):
        return _route(method, path)
    return fake


_FAKES = {name: _make_fake(name.split("_", 1)[1]) for name in
          ("backend_get", "backend_post", "backend_put", "backend_delete")}


def _tool_modules() -> list[str]:
    import mcp_server.priority_guardian.tools as tools_pkg
    names = []
    for info in pkgutil.walk_packages(tools_pkg.__path__, tools_pkg.__name__ + "."):
        names.append(info.name)
    return sorted(names)


# ---------------------------------------------------------------------------
# Cases — fixed and ordered. Add cases only alongside a deliberate re-baseline.
# ---------------------------------------------------------------------------

CASES: list[tuple[str, str, dict]] = [
    # public tools
    ("get_priorities", "get_priorities", {}),
    ("create_priority__deadline_ok", "create_priority", {
        "user_priority_name_verbatim": "launch feature x", "name": "Launch feature X",
        "user_priority_type_verbatim": "it has a hard deadline", "type": "deadline",
        "deadline": "2030-02-15"}),
    ("create_priority__flexible_ok", "create_priority", {
        "user_priority_name_verbatim": "learn rust", "name": "Learn Rust",
        "user_priority_type_verbatim": "ongoing, no end date", "type": "flexible",
        "weekly_hour_target": 5, "checkpoint_date": "2030-02-28",
        "user_goal_verbatim": "finish ten chapters", "initial_goal_text": "Complete first 10 chapters"}),
    ("create_priority__missing_name_verbatim", "create_priority", {
        "name": "Launch feature X", "user_priority_type_verbatim": "deadline", "type": "deadline",
        "deadline": "2030-02-15"}),
    ("create_priority__missing_type_verbatim", "create_priority", {
        "user_priority_name_verbatim": "launch", "name": "Launch", "type": "deadline",
        "deadline": "2030-02-15"}),
    ("create_priority__flexible_missing_goal_verbatim", "create_priority", {
        "user_priority_name_verbatim": "learn rust", "name": "Learn Rust",
        "user_priority_type_verbatim": "ongoing", "type": "flexible",
        "weekly_hour_target": 5, "checkpoint_date": "2030-02-28",
        "initial_goal_text": "Complete first 10 chapters"}),
    ("create_priority__deadline_missing_date", "create_priority", {
        "user_priority_name_verbatim": "launch", "name": "Launch",
        "user_priority_type_verbatim": "deadline", "type": "deadline"}),
    ("get_priority_events__P1", "get_priority_events", {"semantic_target": "P1"}),
    ("get_priority_events__past_week", "get_priority_events", {"semantic_target": "P1", "week_start": "2030-01-07"}),
    ("render_weekly_report__past_week", "render_weekly_report", {"week_start": "2030-01-07"}),
    ("render_weekly_report__current_week", "render_weekly_report", {}),
    ("render_weekly_report__breakdown", "render_weekly_report", {
        "semantic_target": "P1",
        "semantic_groupings": [{"category": "Design", "hours": 1.5, "event_count": 1},
                               {"category": "Coding", "hours": 2.5, "event_count": 1}]}),
    ("get_patterns", "get_patterns", {}),
    ("onboarding_calendar_setup__keyword_education", "onboarding_calendar_setup", {"phase": "keyword_education"}),
    ("onboarding_calendar_setup__first_weekly_report", "onboarding_calendar_setup", {"phase": "first_weekly_report"}),
    ("onboarding_calendar_setup__reflection_setup", "onboarding_calendar_setup", {"phase": "reflection_setup"}),
    ("onboarding_calendar_setup__bad_phase", "onboarding_calendar_setup", {"phase": "nope"}),
    ("inspect_adapt__ok", "inspect_adapt", {
        "reflection_items": [{"id": "r1", "priority_keyword": "P1",
                              "user_reflection_verbatim": "meetings ate my mornings"}],
        "action_steps": [{"derived_from_id": "r1", "user_action_verbatim": "block 9-11 for P1"}]}),
    ("inspect_adapt__missing_verbatim", "inspect_adapt", {
        "reflection_items": [{"id": "r1", "priority_keyword": "P1"}],
        "action_steps": [{"derived_from_id": "r1"}]}),
    ("delete_my_priority_guardian_data", "delete_my_priority_guardian_data", {}),
    # private widget tools
    ("connect_google_calendar", "connect_google_calendar", {}),
    ("disconnect_google_calendar", "disconnect_google_calendar", {"confirm": True}),
    ("add_priority", "add_priority", {"name": "Write book", "type": "deadline", "deadline": "2030-05-01"}),
    ("update_priority", "update_priority", {"priority_id": "pri-deadline-1", "name": "Launch feature Y"}),
    ("delete_priority", "delete_priority", {"priority_id": "pri-deadline-1", "confirm": True}),
    ("delete_priority__no_confirm", "delete_priority", {"priority_id": "pri-deadline-1", "confirm": False}),
    ("add_deliverable", "add_deliverable", {"priority_id": "pri-deadline-1", "name": "Tests"}),
    ("update_deliverable", "update_deliverable", {"deliverable_id": "del-2", "done": True}),
    ("delete_deliverable", "delete_deliverable", {"deliverable_id": "del-2", "confirm": True}),
    ("add_goal", "add_goal", {"priority_id": "pri-flex-1", "text": "Build a CLI"}),
    ("update_goal", "update_goal", {"goal_id": "goal-1", "achieved": True}),
    ("delete_goal", "delete_goal", {"goal_id": "goal-1", "confirm": True}),
    ("record_widget_diagnostic", "record_widget_diagnostic", {"event": "snapshot", "data": {"k": "v"}}),
    ("unknown_tool", "definitely_not_a_tool", {}),
]


def _dump(model) -> Any:
    return model.model_dump(mode="json", by_alias=True, exclude_none=False)


async def _capture_async() -> dict:
    from mcp_server.priority_guardian.tools import list_tools
    from mcp_server.priority_guardian.handlers import tools as chatgpt_dispatch

    tools = await list_tools()
    snapshot: dict[str, Any] = {"list_tools": [_dump(t) for t in tools], "results": {}, "coverage": {}}

    async def fake_auth(name, meta):
        return {"user_id": USER_ID, "correlation_id": CORRELATION_ID}

    patchers = [patch.object(chatgpt_dispatch, "authenticate_request", fake_auth)]
    for mod_name in _tool_modules():
        mod = importlib.import_module(mod_name)
        for fname, fake in _FAKES.items():
            if hasattr(mod, fname):
                patchers.append(patch.object(mod, fname, fake))

    for p in patchers:
        p.start()
    try:
        for case_name, tool_name, args in CASES:
            _STATE.clear()
            _STATE.update({"calendar_connected": False, **CASE_STATE.get(case_name, {})})
            req = mcp_types.CallToolRequest(
                method="tools/call",
                params=mcp_types.CallToolRequestParams(name=tool_name, arguments=copy.deepcopy(args)),
            )
            result = await chatgpt_dispatch.call_tool_request(req)
            snapshot["results"][case_name] = _dump(result)
            snapshot["coverage"][case_name] = "error" if result.isError else "success"
    finally:
        for p in reversed(patchers):
            p.stop()
    return snapshot


def capture() -> dict:
    return asyncio.run(_capture_async())


def serialize(snapshot: dict) -> str:
    return json.dumps(snapshot, sort_keys=True, ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    if "--write" not in sys.argv:
        print("refusing to write without --write", file=sys.stderr)
        sys.exit(2)
    BASELINE_PATH.write_text(serialize(capture()), encoding="utf-8")
    print(f"wrote {BASELINE_PATH}")
