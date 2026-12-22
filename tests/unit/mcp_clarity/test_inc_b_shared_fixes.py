"""
Inc B Phase 2, round M1 — shared MindSort (clarity) fixes. Owner decisions 2026-12-21/22.

F03  board content never reaches a log line (counts, lengths, codes, types only)
F04  edit_board set_priority keeps an existing criterion when re-ranking
D-2  backend outage is reported as an outage, never as "no board"
F07  support address is mindsort@priority-guard.com

Each test names the bug that would still pass it.
"""

from __future__ import annotations

import pathlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

CANARY = "ZQXCANARY-boardtext-7731"
ROOT = pathlib.Path(__file__).resolve().parents[3]


def _recorder():
    """A logger stand-in that records every call (bind() returns itself)."""
    rec = MagicMock()
    rec.bind.return_value = rec
    return rec


def _logged(rec) -> str:
    calls = []
    for m in ("debug", "info", "warning", "error", "exception", "critical"):
        calls += [(m, c.args, c.kwargs) for c in getattr(rec, m).call_args_list]
    return repr(calls)


def _board(name="Work", items=("alpha item", "beta item"), priority=None):
    c = {"cluster_name": name, "thought_items": list(items), "subclusters": [], "tags": []}
    if priority:
        c["priority"] = priority
    return {"cluster_data": {"clusters": [c]}, "content_hash": "h"}


# ---------------------------------------------------------------------------
# F03 — no board content in logs
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_organize_thoughts_logs_no_board_content():
    """Covers the single-item repair (item + cluster name were logged), the pydantic
    validation path (errors carry input values and names) and a persist exception whose
    message carries content.

    Would still pass: content logged by a code path not exercised here."""
    from mcp_server.clarity.tools import organize_thoughts as ot
    rec = _recorder()
    args = {
        "user_confirmed_no_more_thoughts": True,
        "thoughts_exhausted": True,
        "clusters": [
            {"cluster_name": f"{CANARY} single", "thought_items": [f"{CANARY} lonely item"]},
            {"cluster_name": f"{CANARY} sub-host", "subclusters": [
                {"subcluster_name": f"{CANARY} tiny", "thought_items": [f"{CANARY} only one"]}]},
            {"cluster_name": "Fine", "thought_items": ["a", "b"]},
        ],
    }
    with patch.object(ot, "logger", rec), \
         patch.object(ot, "persist_cluster", AsyncMock(side_effect=RuntimeError(f"boom {CANARY}"))):
        await ot.handle("u1", "c1", args)
        # second call: valid input, persist raises with content in the message
        await ot.handle("u1", "c1", {
            "user_confirmed_no_more_thoughts": True, "thoughts_exhausted": True,
            "clusters": [{"cluster_name": f"{CANARY} ok", "thought_items": [f"{CANARY} x", "y"]}],
        })
    assert CANARY not in _logged(rec)
    events = [c.args[0] for m in ("info", "warning", "error") for c in getattr(rec, m).call_args_list]
    assert "organize_thoughts.repair_single_item_cluster" in events  # path really ran
    assert "organize_thoughts.persist_failed" in events


@pytest.mark.asyncio
async def test_start_prioritization_flow_logs_no_board_content():
    """Covers priority_parse_failed (pydantic input incl. reason), validation_error
    (formatted message embeds the parent name) and persist exceptions.

    Would still pass: a new ERROR_* template whose code leaks — codes come from names."""
    from mcp_server.clarity.tools import start_prioritization_flow as spf
    rec = _recorder()
    with patch.object(spf, "logger", rec), \
         patch.object(spf, "get_cluster", AsyncMock(return_value=_board())), \
         patch.object(spf, "persist_cluster", AsyncMock(side_effect=RuntimeError(f"boom {CANARY}"))):
        # parse failure: invalid rank, canary in reason
        await spf.handle("u1", "c1", {"priorities": [{"name": "Work", "rank": "P9", "reason": f"{CANARY} why"}]})
        # validation error: unknown parent name
        await spf.handle("u1", "c1", {"priorities": [
            {"item_index": 0, "parent_name": f"{CANARY} nowhere", "rank": "P1", "reason": "blocker"}]})
        # persist exception
        await spf.handle("u1", "c1", {"priorities": [{"name": "Work", "rank": "P1", "reason": f"{CANARY} r"}]})
    blob = _logged(rec)
    assert CANARY not in blob
    assert "error_code" in blob and "invalid_parent" in blob   # the code, not the message


@pytest.mark.asyncio
async def test_edit_board_logs_no_board_content():
    """Covers validation_failed (pydantic input), operation_failed (ERROR_CLUSTER_NOT_FOUND
    embeds the target name, ERROR_ITEM_TEXT_NOT_FOUND the item text) and persist exceptions.

    Would still pass: content in the user-facing error text (that is model-visible by
    design and is bounded/escaped by the Claude adapter)."""
    from mcp_server.clarity.tools import edit_board as eb
    rec = _recorder()
    with patch.object(eb, "logger", rec), \
         patch.object(eb, "get_cluster", AsyncMock(return_value=_board())), \
         patch.object(eb, "persist_cluster", AsyncMock(side_effect=RuntimeError(f"boom {CANARY}"))):
        await eb.handle("u1", "c1", {"operation": "set_priority", "item_index": f"{CANARY}", "rank": "P1"})
        await eb.handle("u1", "c1", {"operation": "rename_cluster", "target_name": f"{CANARY} missing", "new_name": "x"})
        await eb.handle("u1", "c1", {"operation": "set_priority", "text": f"{CANARY} no such item", "rank": "P1"})
        await eb.handle("u1", "c1", {"operation": "rename_cluster", "target_name": "Work", "new_name": f"{CANARY} new"})
    blob = _logged(rec)
    assert CANARY not in blob
    assert "cluster_not_found" in blob and "item_text_not_found" in blob


@pytest.mark.asyncio
async def test_persistence_logs_no_response_body_or_exception_text():
    """Backend error bodies (a FastAPI 422 echoes input) and exception messages are logged
    as byte counts / types only.

    Would still pass: a body logged by the backend itself (separate service)."""
    from mcp_server.clarity import persistence as p
    rec = _recorder()
    resp = MagicMock(status_code=500, text=f"detail {CANARY}", content=f"detail {CANARY}".encode())
    client = MagicMock()
    client.get = AsyncMock(return_value=resp)
    client.post = AsyncMock(return_value=resp)
    client.request = AsyncMock(return_value=resp)
    with patch.object(p, "logger", rec), patch.object(p, "get_http_client", return_value=client):
        await p.get_cluster("u1", "c1")
        await p.persist_cluster(user_id="u1", cluster_data={"clusters": []}, thoughts_exhausted=False,
                                correctly_clustered=None, correlation_id="c1", content_hash="h")
        await p.delete_cluster("u1", "c1")
        client.get = AsyncMock(side_effect=RuntimeError(f"exc {CANARY}"))
        await p.get_cluster("u1", "c1")
    blob = _logged(rec)
    assert CANARY not in blob
    assert "response_bytes" in blob


def test_log_safety_helpers_never_return_input():
    """Would still pass: a caller that bypasses the helpers."""
    from pydantic import BaseModel, ValidationError
    from mcp_server.clarity.log_safety import validation_error_summary, error_code, build_error_codes

    class M(BaseModel):
        n: int

    try:
        M.model_validate({"n": CANARY, CANARY: 1})
    except ValidationError as e:
        assert CANARY not in repr(validation_error_summary(e))
    codes = build_error_codes({"ERROR_X": "Cluster '{name}' not found."})
    assert error_code(f"Cluster '{CANARY}' not found.", codes) == "error_x"
    assert error_code(f"free text {CANARY}", codes) == "unclassified"


# ---------------------------------------------------------------------------
# F04 — re-ranking keeps the criterion; a new target records none (D-1)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_edit_board_rerank_keeps_existing_reason():
    """Would still pass: a criterion lost through organize_thoughts (full replace)."""
    from mcp_server.clarity.tools import edit_board as eb
    board = _board(priority={"rank": "P1", "reason": "blocker"})
    persist = AsyncMock(return_value="cid")
    with patch.object(eb, "get_cluster", AsyncMock(return_value=board)), \
         patch.object(eb, "persist_cluster", persist):
        r = await eb.handle("u1", "c1", {"operation": "set_priority", "target_name": "Work", "rank": "P2"})
    assert not r.isError
    saved = persist.call_args.kwargs["cluster_data"]["clusters"][0]["priority"]
    assert saved == {"rank": "P2", "reason": "blocker"}


@pytest.mark.asyncio
async def test_edit_board_new_target_records_no_criterion():
    """D-1: set_priority on a target without a priority stores no reason (criteria come
    from start_prioritization_flow). Would still pass: a schema that adds a reason field."""
    from mcp_server.clarity.tools import edit_board as eb
    persist = AsyncMock(return_value="cid")
    with patch.object(eb, "get_cluster", AsyncMock(return_value=_board())), \
         patch.object(eb, "persist_cluster", persist):
        r = await eb.handle("u1", "c1", {"operation": "set_priority", "item_index": 1,
                                         "parent_name": "Work", "rank": "P3"})
    assert not r.isError
    item = persist.call_args.kwargs["cluster_data"]["clusters"][0]["thought_items"][1]
    assert item["priority"] == {"rank": "P3", "reason": None}


# ---------------------------------------------------------------------------
# D-2 — outage is an outage
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("tool,args", [
    ("edit_board", {"operation": "set_priority", "target_name": "Work", "rank": "P1"}),
    ("start_prioritization_flow", {"priorities": [{"name": "Work", "rank": "P1", "reason": "blocker"}]}),
])
async def test_backend_outage_is_not_reported_as_no_board(tool, args):
    """The persistence error sentinel must never become "No board found … organize_thoughts".

    Would still pass: an outage between the read and the write (persist failure path,
    covered by the existing persist_failed tests)."""
    import importlib
    mod = importlib.import_module(f"mcp_server.clarity.tools.{tool}")
    persist = AsyncMock(return_value="cid")
    with patch.object(mod, "get_cluster", AsyncMock(return_value={"status": "error"})), \
         patch.object(mod, "persist_cluster", persist):
        r = await mod.handle("u1", "c1", args)
    assert r.isError is True
    text = r.content[0].text
    assert "could not be loaded right now" in text
    assert "organize_thoughts" not in text and mod.ERROR_NO_BOARD not in text
    assert r.structuredContent["error"] == "backend_unavailable"
    assert r.structuredContent["state_modified"] is False
    persist.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("tool,args", [
    ("edit_board", {"operation": "set_priority", "target_name": "Work", "rank": "P1"}),
    ("start_prioritization_flow", {"priorities": [{"name": "Work", "rank": "P1", "reason": "blocker"}]}),
])
async def test_genuinely_no_board_still_says_no_board(tool, args):
    """Would still pass: an empty-but-existing board treated as no board (unchanged)."""
    import importlib
    mod = importlib.import_module(f"mcp_server.clarity.tools.{tool}")
    with patch.object(mod, "get_cluster", AsyncMock(return_value=None)):
        r = await mod.handle("u1", "c1", args)
    assert r.isError is True and mod.ERROR_NO_BOARD in r.content[0].text


# ---------------------------------------------------------------------------
# F07 — one support address
# ---------------------------------------------------------------------------

def test_no_clarity_support_address_in_shipped_code():
    """Would still pass: the old address in a doc or a historical briefing (kept as record)."""
    hits = []
    for base in ("mcp_server", "backend", "shared"):
        for f in (ROOT / base).rglob("*"):
            if f.suffix in {".py", ".ts", ".tsx", ".html"} and "node_modules" not in f.parts \
                    and "/tests/" not in str(f):
                if "clarity@priority-guard.com" in f.read_text(errors="ignore"):
                    hits.append(str(f.relative_to(ROOT)))
    assert hits == []


@pytest.mark.asyncio
async def test_delete_error_message_names_mindsort_address():
    """Would still pass: a different wrong address in another tool's text."""
    from mcp_server.clarity import persistence as p
    client = MagicMock()
    client.request = AsyncMock(side_effect=RuntimeError("down"))
    with patch.object(p, "get_http_client", return_value=client):
        r = await p.delete_cluster("u1", "c1")
    assert r["status"] == "error" and "mindsort@priority-guard.com" in r["message"]


# ---------------------------------------------------------------------------
# Replacement for the dead TestAddThenSavePersists (it imported the deleted
# save_board module). Since the DB-only migration, edit_board persists itself.
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_edit_board_add_thought_item_is_persisted():
    """add_thought_item → the board passed to persist_cluster contains the new item and
    keeps the existing ones.

    Would still pass: a backend that ignores the POST (backend round trip is the live
    persist test's job)."""
    from mcp_server.clarity.tools import edit_board as eb
    persist = AsyncMock(return_value="cid")
    with patch.object(eb, "get_cluster", AsyncMock(return_value=_board())), \
         patch.object(eb, "persist_cluster", persist):
        r = await eb.handle("u1", "c1", {"operation": "add_thought_item", "parent_name": "Work",
                                         "text": "new thought"})
    assert not r.isError
    saved = persist.call_args.kwargs["cluster_data"]["clusters"][0]["thought_items"]
    assert "new thought" in [i if isinstance(i, str) else i.get("text") for i in saved]
    assert {"alpha item", "beta item"} <= {i if isinstance(i, str) else i.get("text") for i in saved}


# ---------------------------------------------------------------------------
# D-17 / K1: the one assertion of the deleted mcp_server/clarity/tests/test_www_authenticate.py
# that no other test covered. Its other assertions are covered by test_auth.py
# TestMetaBuilders (format, resource_metadata URL, invalid_token, insufficient_scope);
# its 403 scope= assertions described behaviour removed on purpose in 61a134a.
# ---------------------------------------------------------------------------

def test_unauthorized_meta_carries_error_description():
    """Would still pass: an empty error_description value."""
    from mcp_server.clarity.mcp_auth import build_unauthorized_meta
    header = build_unauthorized_meta()["mcp/www_authenticate"][0]
    assert 'error="invalid_token"' in header and 'error_description="' in header


# ---------------------------------------------------------------------------
# D-3 — organize_thoughts input bounds
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@pytest.mark.parametrize("clusters,code", [
    ([{"cluster_name": "A", "thought_items": ["x" * 501, "ok"]}], "item_too_long"),
    ([{"cluster_name": "A", "subclusters": [{"subcluster_name": "s", "thought_items": ["y" * 501, "ok"]}]}], "item_too_long"),
    ([{"cluster_name": f"C{i}", "thought_items": [f"i{i}-{j}" for j in range(21)]} for i in range(10)], "too_many_items"),
])
async def test_organize_thoughts_rejects_oversized_input_before_saving(clusters, code):
    """Would still pass: an oversized edit_board addition (edit_board has its own 500 cap)."""
    from mcp_server.clarity.tools import organize_thoughts as ot
    persist = AsyncMock(return_value="cid")
    with patch.object(ot, "persist_cluster", persist):
        r = await ot.handle("u1", "c1", {"user_confirmed_no_more_thoughts": True,
                                         "thoughts_exhausted": True, "clusters": clusters})
    assert r.isError and r.structuredContent["error"] == code
    assert "No board was saved" in r.content[0].text
    persist.assert_not_called()


@pytest.mark.asyncio
async def test_organize_thoughts_accepts_exactly_the_limits():
    """Boundary: 200 items of 500 characters are accepted. Would still pass: a limit of 199."""
    from mcp_server.clarity.tools import organize_thoughts as ot
    clusters = [{"cluster_name": f"C{i}", "thought_items": ["z" * 500] * 20} for i in range(10)]
    persist = AsyncMock(return_value="cid")
    with patch.object(ot, "persist_cluster", persist):
        r = await ot.handle("u1", "c1", {"user_confirmed_no_more_thoughts": True,
                                         "thoughts_exhausted": True, "clusters": clusters})
    assert not r.isError
    persist.assert_called_once()


def test_organize_thoughts_schema_declares_item_max_length():
    """The schema states the bound Claude sees. Would still pass: a schema/server mismatch
    on the total count (count is stated in the description)."""
    from mcp_server.clarity.tools.organize_thoughts import INPUT_SCHEMA
    c = INPUT_SCHEMA["properties"]["clusters"]
    assert c["items"]["properties"]["thought_items"]["items"]["maxLength"] == 500
    assert c["items"]["properties"]["subclusters"]["items"]["properties"]["thought_items"]["items"]["maxLength"] == 500
    assert "At most 200 thought items" in c["description"]
