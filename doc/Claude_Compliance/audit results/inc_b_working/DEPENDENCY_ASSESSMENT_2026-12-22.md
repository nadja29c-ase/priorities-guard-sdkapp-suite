# Dependency assessment — starlette 0.36.3 and mcp 1.12.4 (Inc B, owner request 2026-12-22)

**Assessment only — nothing upgraded.** Facts from `poetry.lock`, `pyproject.toml`, PyPI metadata (JSON API) and
the published wheels (read, not executed), 2026-12-22. CVE descriptions are from the advisories as known to the
auditor; the fixed versions match the PyPI release line, but the advisory pages themselves were not re-fetched.

## 1. Shared lock — who is affected by any upgrade

One `poetry.lock` / `pyproject.toml` for every Render service: MindSort-Claude (**auto-deploys on every push to
`main`**), PG-Claude (live, approved), MindSort-OpenAI, PG-OpenAI, the shared backend (AS + persistence) and Celery
(manual deploys). Any upgrade reaches each service on its next deploy, whether or not that service needs it.

Current pins: `fastapi ^0.109.0` → 0.109.2 (requires `starlette <0.37,>=0.36.3`), `uvicorn ^0.27.0` → 0.27.1,
`mcp ^1.3.1` → 1.12.4, `pydantic` 2.12.4, `httpx` 0.27.2, `sse-starlette` 3.0.3, `pyjwt` 2.10.1.

## 2. starlette 0.36.3

| CVE | Affected feature | Fixed in |
|---|---|---|
| **CVE-2024-47874** | `multipart/form-data` parsing: parts **without a filename** are treated as text fields and buffered in memory **with no size limit** → memory exhaustion / slowdown (DoS) | starlette 0.40.0 |
| **CVE-2025-54121** | `multipart/form-data` parsing: a **file part larger than the spool size** is rolled over to disk **synchronously on the event loop** → the server blocks while writing (DoS) | starlette 0.47.2 |

Both are triggered only where the app **parses a form** (`request.form()` or FastAPI `Form(...)`/`File(...)`
parameters). The attacker chooses the `Content-Type`, so any form-parsing endpoint accepts a multipart body, even
one that expects `application/x-www-form-urlencoded`.

**Reachability (grep of `backend/`, `mcp_server/`, `shared/` for `Form(`, `.form()`, `UploadFile`, `File(`):**

| Service | Form parsing | Reachable? |
|---|---|---|
| **Shared backend** | `token_endpoint.py:62-68` (`/oauth/*/token`, `Form`), `revoke.py:33-34` (`/oauth/*/revoke`, `Form`), `consent_ui.py:115` (`request.form()`, consent POST) | **Yes — public, unauthenticated.** FastAPI parses `Form` parameters before the endpoint runs, so the token rate limiter (inside the endpoint) does not protect the parse; the limiter is also keyed on a client-supplied header (F25). Edge body limit (Cloudflare plan) not verified. |
| MindSort-Claude | none; OAuth proxy routes forward the raw body; MCP transport parses JSON | No |
| PG-Claude | none in `mcp_server/` | No |
| MindSort-OpenAI, PG-OpenAI | none in `mcp_server/` | No |
| Celery | no HTTP | No |

**Impact if exploited:** the shared backend is the authorization server *and* the persistence API for every app,
so a memory or event-loop DoS there takes down sign-in and saving/loading for PG and MindSort on both platforms.
No data exposure.

**Fix path:** starlette ≥ 0.47.2 (fixes both) requires **FastAPI ≥ 0.116.1** (0.115.3–0.115.x allow only up to
0.41–0.46; 0.116.1 allows `<0.48`). FastAPI 0.109 → 0.116 crosses behaviour changes that touch this codebase
(notably 0.110's change to exceptions in `yield` dependencies — `get_db` commits at the end of a `yield`
dependency). Needs a full backend regression run.

**Mitigation without an upgrade (small, backend only):** reject `multipart/form-data` and cap the body size
(e.g. 64 KB) on `/oauth/*/token`, `/oauth/*/revoke` and the consent POST in a middleware that runs *before*
parsing. OAuth clients send `application/x-www-form-urlencoded`, so nothing legitimate breaks.

## 3. mcp 1.12.4

- **Why the 400s:** 1.12.4 accepts `MCP-Protocol-Version` `2024-11-05`, `2025-03-26`, `2025-06-18` only; any other
  value on a non-initialize request → 400 (`streamable_http.py`). Claude's documentation references spec
  `2025-11-25`. The header value Claude actually sends was **never logged**, so the cause is strongly indicated,
  not proven.
- **First version that accepts `2025-11-25`: mcp 1.24.0** (released 2025-12-12): `LATEST_PROTOCOL_VERSION =
  "2025-11-25"`, `SUPPORTED_PROTOCOL_VERSIONS = ["2024-11-05","2025-03-26","2025-06-18","2025-11-25"]`, used by
  `server/streamable_http.py`. 1.22.0 and 1.23.0 do not. Latest 1.x: **1.30.0** (2026-09-07). The 2.x line
  (2.4.0) is a major rewrite (`mcp-types` split, `httpx2`, Python ≥ 3.11) — not recommended here.
- **Forced co-upgrades:** every mcp ≥ 1.23 requires **`uvicorn >= 0.31.1`** (we pin `^0.27.0`) and
  `pydantic >= 2.11` (have 2.12.4 ✔), `pyjwt[crypto] >= 2.10.1` (have ✔), `httpx >= 0.27.1` (have ✔). So the mcp
  upgrade also upgrades **uvicorn for every service** (it is the server process of all of them).
- **mcp ≥ 1.23 also fixes CVE-2025-66416** (DNS-rebinding protection), per the OAuth auditor — not re-verified.

**Risks of the upgrade, by service:**

| Risk | Where | Why |
|---|---|---|
| Private SDK API | all 4 MCP servers (+ sharpen) | every server registers handlers via `mcp._mcp_server.list_tools/list_resources/list_resource_templates` and replaces `request_handlers[CallToolRequest/ReadResourceRequest]` (mindsort_claude/server_dupl.py:568-585, priority_guardian_claude/server_dupl.py:822-838, clarity/server.py:266-292, priority_guardian/server.py:667-681, sharpen/server.py:118-127); 18 minor versions of internal change |
| Host/Origin validation defaults | all 4 MCP servers | the DNS-rebinding fix adds transport-security settings; wrong defaults → requests rejected with the production Host header. Must be tested |
| Protocol negotiation | all 4 MCP servers, both hosts | servers start negotiating `2025-11-25` with Claude **and ChatGPT**; any spec change in that version reaches live PG-Claude and the ChatGPT apps |
| MCP Apps widgets | 4 widgets | handshake behaviour depends on host + SDK; the PG ChatGPT outage this month was a handshake issue |
| uvicorn 0.27 → ≥ 0.31 | every service incl. backend | server, proxy-header and access-log behaviour; start commands unchanged but not proven |
| Tests patching SDK internals | test suite | e.g. 400-path and middleware tests |
| Auto-deploy | MindSort-Claude | the push that lands the lock change deploys it immediately |

## 4. Recommendation

| | starlette / FastAPI | mcp (+ uvicorn) |
|---|---|---|
| **Urgency** | **Medium–high** for the backend (public, unauthenticated DoS of the AS shared by all apps); not reachable on MCP servers | **High for Claude health**: 28 % of `POST /mcp` → 400 on MindSort-Claude (~39/92 not retried), same class on PG-Claude; directory health rules unknown |
| **Now (no upgrade)** | Backend middleware: reject multipart + cap body size on the three form endpoints | Log the incoming `MCP-Protocol-Version` on the MCP servers for ~1 day to prove the cause |
| **Scope of the upgrade** | FastAPI ≥ 0.116.1 + starlette ≥ 0.47.2 | mcp 1.24.0 minimum, preferably latest 1.30.x; uvicorn ≥ 0.31.1; stay on 1.x |
| **Separate increment?** | **Yes** — one "dependencies" increment, separate from Inc B, two rounds: (1) FastAPI/starlette, (2) mcp + uvicorn. Each round: full regression, staging or a controlled deploy order (auto-deploy on MindSort-Claude off for the duration), then manual tests: Claude sign-in + all tools on both Claude connectors, both ChatGPT apps, both widgets | same increment, round 2 |

Not verified: the advisories' exact texts (not re-fetched), Cloudflare plan body limit, the protocol version Claude
sends, behaviour of mcp 1.24–1.30 against our private-API overrides (no install/run done).
