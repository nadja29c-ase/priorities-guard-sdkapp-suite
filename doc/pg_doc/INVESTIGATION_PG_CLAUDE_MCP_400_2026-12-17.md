# Investigation: PG-Claude MCP `POST /mcp` → 400 + `ClosedResourceError` (2026-12-17)

**Type:** read-only root-cause analysis. No code, config or production changes.
**Service:** `priority-guardian-claude-mcp` (`srv-d6vbrt9r0fns73c6n080`), live `a6c4d89` since 20:08Z.
**Companion:** `doc/pg_doc/INVESTIGATION_PG_OPENAI_MCP_400_2026-11-03.md` (same signature on PG-OpenAI).

## 1. Verdict

**Not caused by Inc 09** — identical 400s ran all day on the previous deploy `e180686`.

**Root cause, high confidence (not 100% — the request header is not logged):** the Claude client
sends an `MCP-Protocol-Version` header newer than the server's MCP Python SDK accepts. `mcp` 1.12.4
(poetry.lock:1228-1229) supports only `2024-11-05`, `2025-03-26`, `2025-06-18`
(`mcp.shared.version.SUPPORTED_PROTOCOL_VERSIONS`). The SDK transport rejects any other version with
400 **before** our handlers (`streamable_http.py:706-723`, path H1 in the companion doc). The client
then re-initializes, the server negotiates `2025-06-18`, and the real requests succeed. In stateless
mode the per-request transport is terminated after the early 400 (`Terminating session: None`) and the
message router then reads the closed stream (`Error in message router` / `anyio.ClosedResourceError`,
`streamable_http.py:880`) — a consequence of the 400, not a second fault.

## 2. Evidence

**Request cycle (Render request + app logs, 20:15:34–35Z, user `e974b9ad`):**

| # | Status | Bytes | App log |
|---|---|---|---|
| 1 | **400** | **326** | `jwt.validation.success`, then no `Processing request` line → rejected inside the SDK transport |
| 2 | 200 | 528 | initialize |
| 3 | 202 | 194 | notification (`notifications/initialized`) |
| 4–6 | 200 | — | `ListPromptsRequest`, `ListToolsRequest`, `ListResourcesRequest` processed |

Authentication passed (the middleware answers 401, not 400; `jwt.validation.success` logged).

**Predates Inc 09:** Render request logs, `statusCode=400`, 2026-12-14 → 20:08Z: **17** × `POST /mcp`
400, `userAgent="Claude-User"`, every one `responseBytes=326`, from 12:05:51Z to 20:00:01Z on deploy
`e180686`. (Earliest retained log; older logs expired.)

**Which 400 path — discriminated by three facts:**

| SDK 400 path (1.12.4) | Local reproduction through the real `create_app()` stack | Fits production? |
|---|---|---|
| **H1** unsupported `MCP-Protocol-Version` | body 183 B, **identical length for any `YYYY-MM-DD` version** (`2025-11-25`, `2026-01-26`, `2026-07-28` all 183) | **yes** — constant size; retry-then-initialize pattern |
| H2 body not a valid JSON-RPC message | body 901 B | **no** — larger than 326 under any overhead |
| H3 malformed JSON | body 146–162 B, **varies** with where the JSON breaks (message embeds line/column/char) | **unlikely** — would not be byte-identical across 8 h and two clients |

1. **Constant size.** All 17 + 4 Claude 400s are exactly 326 B.
2. **Two different clients, same size.** PG-OpenAI's 400 at 13:17:24Z today (`userAgent="openai-mcp/1.0.0"`)
   is also exactly 326 B. A malformed-JSON error would differ between clients; the H1 message does not.
3. **Retry shape.** 400 is always the first request of a cycle and is followed by a successful
   `initialize` — what a client does when it is refused a newer protocol version and renegotiates.
   `initialize` is exempt from the header check.

**Byte arithmetic is NOT conclusive** and is not relied on: deriving Render's header overhead from the
202 predicts H1 = 379 B, from the 200 predicts H1 = 332 B (H3 358 / 311). Render's `responseBytes`
accounting is not documented; only the *constancy* and *cross-client identity* are used as evidence.

## 3. Impact

- **User-visible:** none observed — every 400 is followed by a successful retry in the same cycle.
- **Cost:** one extra round trip + re-initialize per connection cycle; one error-level traceback per
  cycle in logs.
- **Listing health:** 4 of 12 recent Claude requests were 400 (~33 %). If the directory health badge
  counts 4xx request errors (stated threshold ~5 %), this can mark the listing "Degraded".
  **Unverified** how Anthropic counts errors for the badge.

## 4. Fix shape — NOT applied, needs its own briefing

Root cause is the SDK's supported-version list, so the candidates are:

- **Upgrade `mcp`** to a release that supports the protocol version Claude sends. This changes
  `pyproject.toml` + `poetry.lock`, which **every** Render service in the repo shares
  (OPERATIONS_PREDEPLOY "Poetry Lock File Consistency") — PG-OpenAI, MindSort-OpenAI, MindSort-Claude,
  backend. Needs a cross-service test pass and deploy plan.
- **Confirm first (cheap, low risk):** log the incoming `MCP-Protocol-Version` header and the 400
  response body at the middleware for one day. That turns "high confidence" into confirmed and names
  the exact version to target. Also a code change → briefing.

Not recommended: stripping or rewriting the client's header in middleware — it would hide a real
version mismatch and make the server claim compatibility it does not have.

## 5. Not verified

- The actual `MCP-Protocol-Version` value Claude sends (not logged).
- Which `mcp` release first accepts it.
- How the directory health badge counts errors.
- Logs before 2026-12-17 12:05Z (retention).
