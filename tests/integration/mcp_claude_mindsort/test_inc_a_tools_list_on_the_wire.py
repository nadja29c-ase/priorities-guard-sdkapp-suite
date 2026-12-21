"""
Inc A §6.2 — authenticated tools/list against the running MindSort-Claude server.

Drives the REAL ASGI stack (mindsort_claude.server_dupl.create_app(): middleware →
FastMCP streamable HTTP, stateless → list_tools_for_claude) with a real RS256 bearer
token. Only the JWKS signing key is substituted (local key injected into
clarity.mcp_auth._jwks_cache, which the MindSort-Claude shim validates against);
issuer/audience/expiry/signature checks run for real.

Proves: the descriptions and schemas served on the wire equal the source
(list_tools_for_claude), and pass the D1 verbatim grep on the wire.
Does NOT prove: what claude.ai shows the model (the host adds its own text to widget
tools — recorded in the audit; Inc A D4).
"""

from __future__ import annotations

import base64
import json
import re
import time
from unittest.mock import AsyncMock, MagicMock, patch

import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import PyJWK
from starlette.testclient import TestClient


def _b64(n: int, length: int) -> str:
    return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()


_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PEM = _KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                          serialization.NoEncryption())
_n = _KEY.public_key().public_numbers()
_JWK = PyJWK.from_dict({"kty": "RSA", "kid": "inca-kid", "use": "sig", "alg": "RS256",
                        "n": _b64(_n.n, 256), "e": _b64(_n.e, 3)})

VERBATIM_PATTERNS = [r"_verbatim", r"verbatim", r"exact words", r"do not paraphrase",
                     r"user'?s own words", r"preserve the user'?s wording", r"copy-?paste", r"\bexact\b"]


def _token() -> str:
    import mcp_server.clarity.mcp_auth as shared  # rebound by the MindSort-Claude shim
    import mcp_server.mindsort_claude.mcp_auth_dupl  # noqa: F401 — performs the rebinding
    now = int(time.time())
    return pyjwt.encode({"iss": shared.CLARITY_ISSUER, "aud": shared.CLARITY_AUDIENCE,
                         "sub": "11111111-1111-4111-8111-111111111111", "scope": "clarity.write",
                         "jti": f"jti-{now}", "iat": now - 60, "nbf": now - 60, "exp": now + 300},
                        _PEM, algorithm="RS256", headers={"kid": "inca-kid"})


@pytest.fixture(autouse=True)
def _no_structlog_logger_caching():
    """Same guard as the PG integration file: do not poison later LogCapture tests."""
    import structlog
    saved = structlog.get_config()
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(**saved)


@pytest.fixture
def client():
    with patch("mcp_server.clarity.mcp_auth._jwks_cache") as cache:
        cache.fetch_jwks = AsyncMock(return_value=None)
        cache.get_signing_key = MagicMock(return_value=_JWK)
        cache.aclose = AsyncMock(return_value=None)
        from mcp_server.mindsort_claude.server_dupl import create_app
        with TestClient(create_app()) as c:
            yield c


def _rpc(client, method, params, token):
    r = client.post("/mcp", headers={"Content-Type": "application/json",
                                     "Accept": "application/json, text/event-stream",
                                     "Authorization": f"Bearer {token}"},
                    content=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))
    body = None
    if r.status_code == 200:
        t = r.text
        if t.lstrip().startswith("{"):
            body = json.loads(t)
        else:
            for line in t.splitlines():
                if line.startswith("data:"):
                    body = json.loads(line[5:].strip())
    return r, body


def test_tools_list_on_the_wire_matches_source_and_passes_d1(client):
    """Would still pass: drift in a field the comparison ignores (only name,
    description, inputSchema and annotations are compared)."""
    import asyncio
    from mcp_server.mindsort_claude.tools_list_dupl import list_tools_for_claude

    resp, body = _rpc(client, "tools/list", {}, _token())
    assert resp.status_code == 200, resp.text
    wire = {t["name"]: t for t in body["result"]["tools"]}
    source = {t.name: t.model_dump(mode="json", by_alias=True, exclude_none=True)
              for t in asyncio.run(list_tools_for_claude())}
    assert set(wire) == set(source) == {
        "organize_thoughts", "load_saved_board", "read_board_before_editing",
        "start_prioritization_flow", "edit_board", "delete_my_data"}
    for name, t in wire.items():
        assert t["description"] == source[name]["description"], name
        assert t["inputSchema"] == source[name]["inputSchema"], name
        assert t.get("annotations") == source[name].get("annotations"), name
    blob = json.dumps(body, ensure_ascii=False)
    hits = [p for p in VERBATIM_PATTERNS if re.search(p, blob, re.IGNORECASE)]
    assert not hits, hits


def test_unauthenticated_tools_list_is_401(client):
    r = client.post("/mcp", headers={"Content-Type": "application/json",
                                     "Accept": "application/json, text/event-stream"},
                    content=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}))
    assert r.status_code == 401
