# (duplicate) — exists because Claude must not receive the shared tools' assistant_guidance.
# Copied from mcp_server/priority_guardian_claude/claude_result_facts.py (PG Inc 09, approved
# and live on Claude) and adjusted for MindSort's result fields. Maintain alongside;
# consolidate only on demonstrated churn.
"""
Claude-visible result facts — MindSort Inc A (D3).

WHY THIS EXISTS
The shared MindSort handlers (mcp_server/clarity/) attach an `assistant_guidance`
block to their results: conversational instructions for the ChatGPT model
(scripted lines, tone, "Do NOT call …", "Say EXACTLY this …"). Anthropic's
pre-submission checklist ("Describe what the tool does, and don't tell Claude how
to behave") and Directory Policy 2.A–2.G apply to what Claude sees, including tool
results. On Claude that guidance is NEVER forwarded (response_adapter_dupl.py).

This module states WORKFLOW-STATE FACTS instead, derived ONLY from structured,
non-free-text fields: counts, ranks, booleans, status values and error codes.
Never from a guidance string, and never from user-authored text (cluster names,
item text, free-text reasons) — so neither shared guidance nor board content can
reach the model through it. A priority's `reason` is shown only when it is one of
the three category values; other non-empty text is reported as "criterion recorded", and a
missing or empty reason as "no criterion recorded".

Facts describe state precisely enough for Claude to infer the next step (board
exists or not, collection complete or in progress, priorities set with their
criterion categories, outcome, error in plain terms, what the tools can do).
They contain no imperatives, sequencing commands, tone or "say this" content.

Contract: facts_for(tool_name, structured, is_error, arguments) -> str | None.
"""

from __future__ import annotations

from typing import Any, Callable

# DIVERGENCE (annotated Inc B, K5): hard-coded rather than imported. The facts text must
# not change silently when shared code changes; test_inc_a/test_inc_b pin both values
# against the shared schema text and board_utils.MAX_PRIORITIES.
_CRITERION_CATEGORIES = ("blocker", "goal-aligned", "relief")
_MAX_PRIORITIES = 3


# ---------------------------------------------------------------------------
# Board statistics — structure only, no names or item text
# ---------------------------------------------------------------------------

def _priority_of(node: Any) -> tuple[str, str] | None:
    """(rank, criterion label) for a node carrying a priority, else None."""
    if not isinstance(node, dict):
        return None
    pr = node.get("priority")
    if not isinstance(pr, dict):
        return None
    rank = pr.get("rank")
    if rank not in ("P1", "P2", "P3"):
        return None
    reason = pr.get("reason")
    # Inc B (F04): a priority without a reason (set through edit_board's set_priority on a
    # new target) has NO criterion — reporting it as "criterion recorded" was false.
    if reason in _CRITERION_CATEGORIES:
        label = reason
    elif isinstance(reason, str) and reason.strip():
        label = "criterion recorded"   # free text: present, never echoed
    else:
        label = "no criterion recorded"
    return rank, label


def _board_stats(clusters: Any) -> dict:
    stats = {"clusters": 0, "subclusters": 0, "items": 0, "priorities": []}
    if not isinstance(clusters, list):
        return stats
    for c in clusters:
        if not isinstance(c, dict):
            continue
        stats["clusters"] += 1
        p = _priority_of(c)
        if p:
            stats["priorities"].append(p)
        items = c.get("thought_items")
        if isinstance(items, list):
            stats["items"] += len(items)
            for it in items:
                p = _priority_of(it)
                if p:
                    stats["priorities"].append(p)
        subs = c.get("subclusters")
        if isinstance(subs, list):
            for s in subs:
                if not isinstance(s, dict):
                    continue
                stats["subclusters"] += 1
                p = _priority_of(s)
                if p:
                    stats["priorities"].append(p)
                sitems = s.get("thought_items")
                if isinstance(sitems, list):
                    stats["items"] += len(sitems)
                    for it in sitems:
                        p = _priority_of(it)
                        if p:
                            stats["priorities"].append(p)
    stats["priorities"].sort()
    return stats


def _board_sentence(stats: dict) -> str:
    sub = f", {stats['subclusters']} subclusters" if stats["subclusters"] else ""
    return f"{stats['clusters']} clusters{sub}, {stats['items']} thought items."


def _priorities_sentence(stats: dict) -> str:
    prios = stats["priorities"]
    if not prios:
        return "No priorities are set."
    listed = ", ".join(f"{rank} ({label})" for rank, label in prios)
    return f"Priorities set: {listed} — {len(prios)} of {_MAX_PRIORITIES}."


def _error(structured: dict) -> str | None:
    err = structured.get("error")
    return err if isinstance(err, str) else None


_STORAGE_ERROR = "The change was not saved because of a storage error; the saved board is unchanged."
_BACKEND_UNAVAILABLE = (
    "The saved board could not be loaded because of a temporary backend error, so nothing was "
    "changed. This is not the same as having no saved board."
)


# ---------------------------------------------------------------------------
# Per-tool builders
# ---------------------------------------------------------------------------

def _organize_thoughts(s: dict, is_error: bool, args: dict) -> str | None:
    code = _error(s)
    if code == "thoughts_not_confirmed":
        return (
            "No board was saved: user_confirmed_no_more_thoughts was false. A board is saved only "
            "when the user has confirmed that no additional thoughts remain."
        )
    if code == "too_many_clusters":
        return "No board was saved: the input had more than 10 top-level clusters (maximum 10)."
    if code == "too_many_items":
        return "No board was saved: the input had more than 200 thought items (maximum 200)."
    if code == "item_too_long":
        return "No board was saved: at least one thought item was longer than 500 characters (maximum 500)."
    if code == "persist_failed":
        return _STORAGE_ERROR
    if is_error:
        return "No board was saved: the clusters input was invalid."
    stats = _board_stats(s.get("clusters"))
    parts = [f"Board saved, replacing any previous board: {_board_sentence(stats)}"]
    if s.get("thoughts_exhausted"):
        parts.append(
            "Thought collection is marked complete. The widget displays the board. "
            "start_prioritization_flow records up to 3 priorities on it, each with the "
            "criterion the user chose for that priority."
        )
    else:
        parts.append(
            "Thought collection is marked in progress (thoughts_exhausted=false). The widget "
            "displays the board. A later organize_thoughts call with the complete merged thought "
            "set replaces this board."
        )
    return " ".join(parts)


def _board_state(s: dict) -> str | None:
    """Shared by load_saved_board / read_board_before_editing."""
    if s.get("has_history") is None:
        return None  # backend error — handler content text states it
    if not s.get("has_history"):
        return "No saved board exists for this user. organize_thoughts creates one."
    if s.get("is_empty_snapshot"):
        return "The saved board exists but is empty (0 clusters)."
    stats = _board_stats(s.get("clusters"))
    return f"Saved board: {_board_sentence(stats)} {_priorities_sentence(stats)}"


def _load_saved_board(s: dict, is_error: bool, args: dict) -> str | None:
    state = _board_state(s)
    if state and s.get("has_history") and not s.get("is_empty_snapshot"):
        state += " The widget displays the board."
    return state


def _read_board_before_editing(s: dict, is_error: bool, args: dict) -> str | None:
    return _board_state(s)


def _start_prioritization_flow(s: dict, is_error: bool, args: dict) -> str | None:
    code = _error(s)
    if code == "persist_failed":
        return _STORAGE_ERROR
    if code == "backend_unavailable":
        return _BACKEND_UNAVAILABLE
    if code:
        fields = s.get("invalid_fields")
        names = (
            ", ".join(f for f in fields if isinstance(f, str) and f.isidentifier())
            if isinstance(fields, list) else ""
        )
        modified = s.get("state_modified")
        tail = " The saved board was not changed." if modified is False else ""
        return f"The call was rejected ({code}{': ' + names if names else ''}).{tail}"
    if is_error:
        return None  # content-only validation errors carry their own factual text
    stats = _board_stats(s.get("clusters"))
    return (
        f"Priorities saved. {_priorities_sentence(stats)} Priorities not named in a call are "
        "kept unless their rank is assigned to another target in that call; an empty priorities "
        "list clears all priorities. The widget displays the board."
    )


def _edit_board(s: dict, is_error: bool, args: dict) -> str | None:
    code = _error(s)
    if code == "persist_failed":
        return _STORAGE_ERROR
    if code == "backend_unavailable":
        return _BACKEND_UNAVAILABLE
    if code == "too_many_additions":
        return (
            "No change was saved: edit_board accepts 1–3 item additions per call. Adding four or "
            "more thoughts uses read_board_before_editing followed by organize_thoughts with the "
            "complete merged thought set."
        )
    if is_error:
        return None
    stats = _board_stats(s.get("clusters"))
    return f"Board updated and saved: {_board_sentence(stats)} {_priorities_sentence(stats)} The widget displays the board."


def _delete_my_data(s: dict, is_error: bool, args: dict) -> str | None:
    status = s.get("status")
    if status == "deleted" and "deleted" in s:
        return (
            "The saved MindSort AI board was permanently deleted. This tool deletes MindSort AI "
            "board data only. Deleting the whole account (sign-in record and consent) is done "
            "on request by email to mindsort@priority-guard.com and handled within one month."
        )
    if status == "deleted":
        return "There was no saved MindSort AI board; MindSort AI board data is clear."
    return None  # error — handler content text states it


_BUILDERS: dict[str, Callable[[dict, bool, dict], str | None]] = {
    "organize_thoughts": _organize_thoughts,
    "load_saved_board": _load_saved_board,
    "read_board_before_editing": _read_board_before_editing,
    "start_prioritization_flow": _start_prioritization_flow,
    "edit_board": _edit_board,
    "delete_my_data": _delete_my_data,
}


def facts_for(tool_name: str | None, structured: dict | None, is_error: bool,
              arguments: dict | None) -> str | None:
    if not tool_name or not isinstance(structured, dict):
        return None
    builder = _BUILDERS.get(tool_name)
    if builder is None:
        return None
    return builder(structured, bool(is_error), arguments or {})
