"""
Inc 09 §6.2 — full Claude /mcp request path.

Drives the REAL PG-Claude ASGI stack (server_dupl.create_app(): Origin →
Lifespan → BearerAuth → ContentType → FastMCP streamable HTTP → Claude
dispatcher → handler) with real JSON-RPC POSTs carrying RS256 bearer tokens.

Substituted, and nothing else:
  * the JWKS signing key (local RSA key injected into _jwks_cache — the
    issuer/audience/expiry/signature checks run for real), and
  * the backend HTTP boundary: every backend_* name in every shared tool
    module is replaced with a recorder that returns canned
    {"success","data"} responses and records (method, path, payload, user_id).

So these tests prove: authentication + scope at the MCP layer, that the user id
sent to the backend is the token's `sub` and nothing the caller supplies, and
the Claude-surface behaviour end to end. They do NOT exercise the backend's own
ownership queries — those are covered by the existing backend integration tests
listed in the Inc 09 report (test_pg_mutation_endpoints.py,
test_pg_goal_endpoints.py, test_pg_delete_data.py), which this round re-runs.
"""

from __future__ import annotations

import base64
import importlib
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import PyJWK
from starlette.testclient import TestClient

from tests.unit.mcp_pg import chatgpt_surface_snapshot as base


def _b64(n: int, length: int) -> str:
    return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()


_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PEM = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                          serialization.NoEncryption())
_nums = _KEY.public_key().public_numbers()
_JWK = PyJWK.from_dict({"kty": "RSA", "kid": "inc09-kid", "use": "sig", "alg": "RS256",
                        "n": _b64(_nums.n, 256), "e": _b64(_nums.e, 3)})

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


def _token(sub=USER_A, scope="pg.access", exp_offset=300) -> str:
    from mcp_server.priority_guardian_claude.mcp_auth_dupl import PG_AUDIENCE, PG_ISSUER
    now = int(time.time())
    return pyjwt.encode({"iss": PG_ISSUER, "aud": PG_AUDIENCE, "sub": sub, "scope": scope,
                         "jti": f"jti-{now}-{sub[:4]}", "iat": now - 60, "nbf": now - 60,
                         "exp": now + exp_offset},
                        _PEM, algorithm="RS256", headers={"kid": "inc09-kid"})


@pytest.fixture
def backend_calls():
    calls = []

    def recorder(method):
        async def fake(path, *args, **kwargs):
            payload = args[0] if method in ("post", "put") and args else None
            user_id = args[1] if method in ("post", "put") and len(args) > 1 else (args[0] if args else None)
            calls.append({"method": method, "path": path, "payload": payload, "user_id": user_id})
            return base._route(method, path)
        return fake

    patchers = []
    for mod_name in base._tool_modules():
        mod = importlib.import_module(mod_name)
        for m in ("get", "post", "put", "delete"):
            if hasattr(mod, f"backend_{m}"):
                patchers.append(patch.object(mod, f"backend_{m}", recorder(m)))
    base._STATE.clear()
    base._STATE.update({"calendar_connected": True})
    for p in patchers:
        p.start()
    yield calls
    for p in reversed(patchers):
        p.stop()


@pytest.fixture(autouse=True)
def _no_structlog_logger_caching():
    """Keep this file from poisoning later log-capture tests.

    Driving the real app uses the module-level structlog loggers in mcp_auth_dupl,
    server_dupl and the tool modules. If structlog is configured with
    cache_logger_on_first_use=True (another test or module may have done so), that
    first use caches them permanently, and later tests relying on
    structlog.testing.LogCapture (e.g. test_bearer_auth_parity correlation-id tests)
    then capture nothing. Found in the Inc 09 full-suite diff: running this file
    first turned those two tests red. Caching is disabled for the duration of this
    file's tests and the previous configuration restored afterwards.
    """
    import structlog
    saved = structlog.get_config()
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(**saved)


@pytest.fixture
def client():
    with patch("mcp_server.priority_guardian_claude.mcp_auth_dupl._jwks_cache") as cache:
        cache.fetch_jwks = AsyncMock(return_value=None)
        cache.get_signing_key = MagicMock(return_value=_JWK)
        cache.aclose = AsyncMock(return_value=None)  # awaited by the app shutdown hook
        from mcp_server.priority_guardian_claude.server_dupl import create_app
        with TestClient(create_app()) as c:
            yield c


def _rpc(client, method, params, token=None, req_id=1):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    resp = client.post("/mcp", headers=headers,
                       content=json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}))
    body = None
    if resp.status_code == 200:
        text = resp.text
        if text.lstrip().startswith("{"):
            body = json.loads(text)
        else:  # SSE framing
            for line in text.splitlines():
                if line.startswith("data:"):
                    body = json.loads(line[5:].strip())
    return resp, body


def _call(client, name, arguments, token):
    return _rpc(client, "tools/call", {"name": name, "arguments": arguments}, token=token)


def _text(body) -> str:
    return "\n".join(c.get("text", "") for c in body["result"]["content"])


# ---------------------------------------------------------------------------


def test_tools_list_over_the_wire_is_the_claude_surface(client, backend_calls):
    from mcp_server.priority_guardian_claude.tools_list_dupl import CLAUDE_CALLABLE_TOOL_NAMES
    resp, body = _rpc(client, "tools/list", {}, token=_token())
    assert resp.status_code == 200, resp.text
    names = {t["name"] for t in body["result"]["tools"]}
    assert names == set(CLAUDE_CALLABLE_TOOL_NAMES)
    assert "inspect_adapt" not in names and "record_widget_diagnostic" not in names


def test_create_priority_full_path_without_verbatim_fields(client, backend_calls):
    resp, body = _call(client, "create_priority",
                       {"name": "Launch feature X", "type": "deadline", "deadline": "2030-02-15"}, _token())
    assert resp.status_code == 200, resp.text
    result = body["result"]
    assert result.get("isError") in (None, False)
    assert "Created priority" in _text(body)
    posts = [c for c in backend_calls if c["method"] == "post" and c["path"] == "/api/priority-guardian/priorities"]
    assert len(posts) == 1
    assert posts[0]["user_id"] == USER_A
    assert not [k for k in posts[0]["payload"] if "verbatim" in k]
    assert result["_meta"]["ui"]["resourceUri"]


def test_widget_write_full_path_uses_token_subject(client, backend_calls):
    resp, body = _call(client, "update_goal", {"goal_id": "goal-1", "achieved": True}, _token(sub=USER_B))
    assert resp.status_code == 200, resp.text
    assert body["result"].get("isError") in (None, False)
    puts = [c for c in backend_calls if c["method"] == "put"]
    assert puts and puts[0]["path"] == "/api/priority-guardian/goals/goal-1"
    assert puts[0]["user_id"] == USER_B


def test_widget_delete_full_path(client, backend_calls):
    resp, body = _call(client, "delete_deliverable", {"deliverable_id": "del-2", "confirm": True}, _token())
    assert resp.status_code == 200, resp.text
    assert body["result"].get("isError") in (None, False)
    deletes = [c for c in backend_calls if c["method"] == "delete"]
    assert deletes and deletes[0]["path"] == "/api/priority-guardian/deliverables/del-2"
    assert deletes[0]["user_id"] == USER_A


def test_delete_my_data_full_path(client, backend_calls):
    resp, body = _call(client, "delete_my_priority_guardian_data", {}, _token())
    assert resp.status_code == 200, resp.text
    assert body["result"].get("isError") in (None, False)
    assert "has been deleted" in _text(body)
    posts = [c for c in backend_calls if c["path"] == "/api/priority-guardian/delete-data"]
    assert len(posts) == 1 and posts[0]["user_id"] == USER_A


def test_caller_cannot_choose_the_user_via_arguments_or_meta(client, backend_calls):
    """User identity comes only from the verified token: extra arguments or _meta naming
    another user change nothing about the backend call's user."""
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "Authorization": f"Bearer {_token(sub=USER_A)}"}
    payload = {"jsonrpc": "2.0", "id": 7, "method": "tools/call",
               "params": {"name": "update_goal",
                          "arguments": {"goal_id": "goal-1", "achieved": True, "user_id": USER_B},
                          "_meta": {"user_id": USER_B, "openai/subject": USER_B}}}
    resp = client.post("/mcp", headers=headers, content=json.dumps(payload))
    assert resp.status_code == 200, resp.text
    assert backend_calls and all(c["user_id"] == USER_A for c in backend_calls)


@pytest.mark.parametrize("name", ["inspect_adapt", "record_widget_diagnostic"])
def test_excluded_tools_rejected_over_the_wire(client, backend_calls, name):
    resp, body = _call(client, name, {}, _token())
    assert resp.status_code == 200
    assert body["result"]["isError"] is True
    assert _text(body) == f"Unknown tool: {name}"
    assert backend_calls == []


def test_expired_token_is_401_at_middleware(client, backend_calls):
    resp, _ = _call(client, "get_priorities", {}, _token(exp_offset=-120))
    assert resp.status_code == 401
    assert "WWW-Authenticate" in resp.headers
    assert backend_calls == []


def test_missing_token_is_401(client, backend_calls):
    resp, _ = _call(client, "get_priorities", {}, token=None)
    assert resp.status_code == 401
    assert backend_calls == []


def test_insufficient_scope_is_rejected_before_any_backend_call(client, backend_calls):
    resp, body = _call(client, "delete_priority", {"priority_id": "pri-deadline-1", "confirm": True},
                       _token(scope="clarity.write"))
    if resp.status_code == 200:
        assert body["result"]["isError"] is True
        assert "permission" in _text(body).lower()
    else:
        assert resp.status_code in (401, 403)
    assert backend_calls == []
