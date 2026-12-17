"""
Claude-visible result text — Inc 09 (W4).

WHY THIS EXISTS
The shared tool handlers (mcp_server/priority_guardian/tools/) attach an
`assistant_guidance` block to their results: conversational instructions for
the ChatGPT model ("Do NOT repeat…", "IMMEDIATELY call…", "You MUST end your
response with…", tone and narration rules). ChatGPT is published and keeps
them. Anthropic's pre-submission checklist ("Describe what the tool does, and
don't tell Claude how to behave") and Directory Policy 2.A–2.G apply to what
Claude sees, which includes tool results.

So on Claude the shared guidance is NEVER forwarded — not filtered, not
rephrased from its text. Instead, this module states facts derived from the
result's STRUCTURED fields (counts, keywords, week flags, error codes): what
happened, what the data contains, and what the tools can do. No directives
about conversation behaviour, tone, sequencing or what Claude should say.

Contract: `facts_for(tool_name, structured, is_error, arguments)` returns a
factual string or None. It reads only structured values, never a guidance
string, so shared guidance text cannot leak through it.
"""

from __future__ import annotations

from typing import Any, Callable

# ---------------------------------------------------------------------------
# Onboarding explanations (factual content replacing the ChatGPT scripts)
# ---------------------------------------------------------------------------

_KEYWORD_EDUCATION = (
    "How Priority Guardian tracks time: it scans Google Calendar event titles for the "
    "keywords P1, P2 and P3 and counts each matching event's duration toward the priority "
    "that has that keyword. Matching ignores case and position, so 'P1: Sales calls', "
    "'Sales calls P1' and 'p1 client meeting' all count toward P1. Tracked hours for the "
    "current week appear in the dashboard progress bar once events with keywords exist."
)

_FIRST_WEEKLY_REPORT = (
    "This phase returns the current week's tracking data; render_weekly_report displays "
    "it as a chart. Non-priority ('other') time is total calendar hours minus the hours "
    "matched to P1, P2 and P3. Events can be grouped into categories based on their titles "
    "and descriptions (semantic grouping). End-to-end deliverables apply only to deadline "
    "priorities: they are the major pieces of work toward the deadline, are added in the "
    "dashboard, and progress is shown as deliverables completed and days to the deadline."
)

_REFLECTION_SETUP = (
    "Progress is visible in two places: the dashboard progress bar (current week, updated "
    "as events occur) and the weekly report (saved each week, which enables week-over-week "
    "comparison; get_patterns detects patterns once at least 4 completed weeks exist). The "
    "weekly report is available on request at any time. This phase completes onboarding."
)

_PAST_WEEK_NO_BREAKDOWN = (
    "Event-level calendar data is available only for the current week, so a breakdown "
    "is not available for a past week."
)


def _data(structured: dict) -> dict:
    d = structured.get("data")
    return d if isinstance(d, dict) else {}


def _guidance_dict(structured: dict) -> dict:
    """Structured (non-text) fields only — never read an 'instruction' string."""
    g = structured.get("assistant_guidance")
    return g if isinstance(g, dict) else {}


def _error_code(structured: dict) -> str | None:
    err = structured.get("error")
    if isinstance(err, dict):
        return err.get("code")
    if isinstance(err, str):
        return err
    return None


# ---------------------------------------------------------------------------
# Per-tool fact builders
# ---------------------------------------------------------------------------

def _get_priorities(s: dict, is_error: bool, args: dict) -> str | None:
    if is_error:
        return None
    data = _data(s)
    parts = []
    if data.get("priorities"):
        parts.append("The dashboard widget displays these priorities.")
    else:
        parts.append("The user has no priorities yet. create_priority creates one (up to 3).")
    if not data.get("google_connected"):
        parts.append("Google Calendar is not connected; the connection is made from the dashboard.")
    return " ".join(parts)


_CREATE_PRIORITY_ERRORS = {
    "MAX_PRIORITIES_REACHED": (
        "The user already has 3 active priorities, which is the maximum. An existing priority "
        "has to be retired or deleted in the dashboard before another can be created."
    ),
    "KEYWORD_CONFLICT": (
        "The requested calendar keyword is already in use. When calendar_keyword is omitted, "
        "the server assigns the next available keyword."
    ),
    "VALIDATION_ERROR": "One or more fields are missing or invalid for this priority type.",
}


def _create_priority(s: dict, is_error: bool, args: dict) -> str | None:
    if is_error:
        code = _error_code(s)
        if code in _CREATE_PRIORITY_ERRORS:
            return _CREATE_PRIORITY_ERRORS[code]
        # Claude-side validation errors carry their own factual content text.
        return None
    g = _guidance_dict(s)
    data = _data(s)
    priorities = data.get("priorities") or []
    parts = []
    # Keyword of the just-created priority comes from the summary text; restate the rule.
    parts.append(
        "Calendar events whose titles contain the priority's keyword count toward it."
    )
    remaining = g.get("remaining_slots")
    if remaining == 0:
        parts.append("All 3 priority slots are in use.")
    elif isinstance(remaining, int):
        nxt = g.get("next_available_keyword")
        slot = f"Remaining priority slots: {remaining}"
        if nxt:
            slot += f" (next available keyword: {nxt})"
        parts.append(slot + ".")
    if priorities:
        parts.append("The dashboard widget displays the priorities; priorities can also be added and edited there.")
    if not data.get("google_connected"):
        parts.append("Google Calendar is not connected yet; the connection is made from the dashboard.")
    return " ".join(parts)


def _get_priority_events(s: dict, is_error: bool, args: dict) -> str | None:
    target = args.get("semantic_target") or "the priority"
    code = _error_code(s)
    if code == "priority_breakdown_unavailable":
        return _PAST_WEEK_NO_BREAKDOWN
    if code == "no_priorities":
        return "The user has no active priorities."
    if is_error:
        return None
    return (
        f"priorityEvents lists the current week's calendar events for {target}. "
        f"render_weekly_report accepts semantic_groupings (category, hours, event_count) "
        f"together with semantic_target='{target}' and displays them as a breakdown of "
        f"{target} in the chart."
    )


def _render_weekly_report(s: dict, is_error: bool, args: dict) -> str | None:
    code = _error_code(s)
    if code == "semantic_breakdown_unavailable":
        return _PAST_WEEK_NO_BREAKDOWN
    if code == "slice_validation_error":
        return "semantic_target does not match an active priority."
    if is_error:
        return None
    data = _data(s)
    if not data.get("priorities"):
        return "No priorities were tracked during this week."
    parts = []
    if data.get("isCurrentWeek"):
        parts.append("This report covers the current week, which is still in progress; totals change as the week continues.")
    else:
        parts.append(
            "This report covers a completed week. Event-level calendar data is not stored for "
            "past weeks, so breakdowns are not available for it."
        )
    other = (data.get("timeAllocation") or {}).get("otherHours")
    if isinstance(other, (int, float)):
        parts.append(f"Non-priority time: {float(other):.1f}h.")
    label = data.get("semanticTargetLabel")
    if args.get("semantic_groupings") and label:
        parts.append(f"The chart displays the breakdown for {label}.")
    elif data.get("isCurrentWeek") and data.get("otherEvents"):
        parts.append(
            "otherEvents lists this week's non-priority calendar events. render_weekly_report "
            "accepts semantic_groupings together with semantic_target='other' and displays "
            "them as a breakdown of non-priority time."
        )
    parts.append("The widget displays the report.")
    return " ".join(parts)


def _get_patterns(s: dict, is_error: bool, args: dict) -> str | None:
    if is_error:
        return None
    data = _data(s)
    reason = data.get("reason")
    if reason == "INSUFFICIENT_WEEKS":
        return (
            "Pattern detection requires at least 4 completed weeks of tracking data; "
            f"{data.get('weeks_available', 0)} are available."
        )
    if reason == "NO_PATTERNS":
        return "No patterns were detected in the tracking history."
    return "The detected patterns are listed in the data below."


def _onboarding_calendar_setup(s: dict, is_error: bool, args: dict) -> str | None:
    if is_error:
        return None
    g = _guidance_dict(s)
    action = g.get("action")
    if action == "KEYWORD_EDUCATION":
        pairs = [
            f"{p.get('name')} — {p.get('keyword')}"
            for p in (g.get("priorities") or [])
            if isinstance(p, dict) and p.get("keyword")
        ]
        text = _KEYWORD_EDUCATION
        if pairs:
            text += " The user's priorities and keywords: " + "; ".join(pairs) + "."
        return text + " Next phase: first_weekly_report."
    if action == "FIRST_WEEKLY_REPORT":
        return _FIRST_WEEKLY_REPORT + " Next phase: reflection_setup."
    if action == "REFLECTION_SETUP":
        return _REFLECTION_SETUP
    return None


_BUILDERS: dict[str, Callable[[dict, bool, dict], str | None]] = {
    "get_priorities": _get_priorities,
    "create_priority": _create_priority,
    "get_priority_events": _get_priority_events,
    "render_weekly_report": _render_weekly_report,
    "get_patterns": _get_patterns,
    "onboarding_calendar_setup": _onboarding_calendar_setup,
    # delete_my_priority_guardian_data and the app-only widget tools: their handler
    # summary text is already a complete factual statement — no added facts.
}


def facts_for(tool_name: str | None, structured: dict | None, is_error: bool,
              arguments: dict | None) -> str | None:
    if not tool_name or not isinstance(structured, dict):
        return None
    builder = _BUILDERS.get(tool_name)
    if builder is None:
        return None
    return builder(structured, bool(is_error), arguments or {})
