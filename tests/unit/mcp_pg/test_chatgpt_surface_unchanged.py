"""
Inc 09 acceptance rule: the published ChatGPT surface is byte-identical before
and after the PG-Claude resubmission work.

Compares the live capture (tools/list + 34 dispatched tool results through the
real ChatGPT dispatcher) against chatgpt_surface_baseline.json, captured at
83e22a0 before any Inc 09 change. See chatgpt_surface_snapshot.py.

What would still pass this test (stated per the briefing, §6.1):
- A ChatGPT change on a code path no case exercises (e.g. backend error
  branches other than those listed in CASES, timeout paths, the widget
  bundle, server middleware, OAuth/discovery). `coverage` in the baseline
  lists which cases are success vs. error paths.
- A change that only alters log output (logs are not part of the surface).
- A change in backend behaviour (the backend is faked here by design).
"""

import difflib

from tests.unit.mcp_pg.chatgpt_surface_snapshot import BASELINE_PATH, capture, serialize


def test_chatgpt_surface_is_byte_identical_to_baseline():
    expected = BASELINE_PATH.read_text(encoding="utf-8")
    actual = serialize(capture())
    if actual != expected:
        diff = "".join(difflib.unified_diff(
            expected.splitlines(keepends=True), actual.splitlines(keepends=True),
            fromfile="baseline (83e22a0)", tofile="current", n=2))
        raise AssertionError(
            "ChatGPT surface changed — Inc 09 must not alter the published app.\n"
            "Re-baselining is a reviewed decision, not a test fix.\n\n" + diff[:20000]
        )


def test_baseline_covers_every_registered_tool():
    """A tool added to the registry later must not silently escape the snapshot."""
    import json
    from mcp_server.priority_guardian.tools import TOOL_REGISTRY
    from tests.unit.mcp_pg.chatgpt_surface_snapshot import CASES

    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    listed = {t["name"] for t in baseline["list_tools"]}
    exercised = {tool for _, tool, _ in CASES}
    assert set(TOOL_REGISTRY) == listed
    assert set(TOOL_REGISTRY) <= exercised
