"""
Inc B (K3d): clarity tests always run against clarity's own auth globals.

Importing the MindSort-Claude shim (mcp_server/mindsort_claude/mcp_auth_dupl.py) rebinds
mcp_server.clarity.mcp_auth's globals process-wide, and one Claude test module does so at
collection time. Without this guard, clarity tests passed or failed depending on test
order. The true originals come from the root conftest (captured before collection).
"""

import copy

import pytest


@pytest.fixture(autouse=True)
def _clarity_globals_are_clarity_originals(clarity_true_originals):
    import mcp_server.clarity.mcp_auth as m
    import mcp_server.clarity.config as c
    true_auth, true_url = clarity_true_originals
    saved = {n: getattr(m, n) for n in true_auth}
    saved_url = c.MCP_SERVER_URL
    for n, v in true_auth.items():
        setattr(m, n, copy.deepcopy(v))
    c.MCP_SERVER_URL = true_url
    yield
    for n, v in saved.items():
        setattr(m, n, v)
    c.MCP_SERVER_URL = saved_url
