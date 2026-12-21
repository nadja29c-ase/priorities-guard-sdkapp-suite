# Inc B Phase 1 — Auditor D: Production readiness (WS-C) + clean-up root causes (WS-D)

Auditor D, read-only. Date 2026-12-21 (UTC ~12:48 at log pull). Service srv-d90din3sq97s7399nbl0
(`priorities-guard-mindsort-claude-mcp`), live 30ed5ba. No repo file edited; this is the only file written.
Complete. Sections: (c) numbers, (b) findings R1–R19 and K1–K6, (a) files read, (d) not verified.

## (c) Numbers — POST /mcp request logs (Render request logs)

Query: `list_logs(resource=[srv-d90din3sq97s7399nbl0], type=[request], path=[/mcp], direction=forward, startTime=2026-11-22T00:00Z)`
paged 4x to endTime 2026-12-21T12:48:48Z; deduped on (timestamp ms, status, ms, bytes). Earliest retained row:
2026-12-09T14:57:42Z (retention). Only POST appears; 325 rows; all userAgent `Claude-User`.
Extracted fields only: timestamp, method, status, responseTimeMS, responseBytes, userAgent (no IPs, no bodies).

| Status | n | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| 200 | 163 | 8 | 112 | 289 |
| 202 | 65 | 6 | 9 | 48 |
| 400 | 92 | 8 | 155 | 388 |
| 401 | 5 | 5 | 9 | 9 |
| all | 325 | 7 | 112 | 388 |

400 rate (POST /mcp), split by deploy (3e083c4 live 12:17:24Z, 30ed5ba live 12:31:11Z):

| Window | total | 400 | rate |
|---|---|---|---|
| 2026-12-09 14:57Z → 2026-12-21 12:17:24Z (72e325f) | 256 | 82 | 32.0 % |
| 12:17:24Z → 12:31:11Z (3e083c4) | 33 | 6 | 18.2 % |
| 12:31:11Z → 12:48:48Z (30ed5ba) | 36 | 4 | 11.1 % |
| whole window | 325 | 92 | 28.3 % |

- All 92 × 400 are `responseBytes=326` and `userAgent="Claude-User"` → same constant-size signature that
  doc/pg_doc/INVESTIGATION_PG_CLAUDE_MCP_400_2026-12-17.md:42-48 attributes (high confidence, not proven) to the
  SDK's MCP-Protocol-Version rejection (path H1).
- The post-12:17 windows are small (69 requests, test traffic of the Inc A retest) → the lower rate is NOT
  evidence of a fix (no transport/SDK change in 72e325f..30ed5ba was in scope of Inc A; rate depends on how
  many fresh connection cycles happen).
- What follows each 400 (next request): 200 within ≤5 s: 39; 202 ≤5 s: 12; another 400 later (>5 s): 36;
  400 ≤5 s: 2; 401 >5 s: 1; 200 >5 s: 1; none (last row): 1. → ~51 of 92 fit the "400 then re-initialize"
  pattern; ~39 are isolated 400s with no immediate retry. This contradicts the PG investigation's "every 400
  is followed by a successful retry" (INVESTIGATION…:59) for MindSort-Claude. Meaning not verified (could be
  Claude probe/reconnect calls whose retry falls >5 s later).
- Per UTC day (200/202/400/401): 12-09 6/2/5; 12-10 9/5/5; 12-11 4/2/2; 12-12 4/1/1; 12-17 28/13/21;
  12-18 10/4/5; 12-19 4/2/2/2; 12-20 29/13/30; 12-21 69/23/21/3.
- Cross-check, Render metrics `http_request_count` by statusCode, path /mcp, 2026-11-22→now, 1-day buckets:
  200=94, 202=42, 400=71, 401=2 (metrics series starts 12-10; buckets are offset vs UTC days and the
  12-21 bucket was partial) — same order of magnitude (34 % 400).

## (c) Numbers — tool latency (`tool.timing`)

Event located in code: mcp_server/mindsort_claude/handlers/tools_dupl.py:192-197
`logger.info("tool.timing", tool_name=…, auth_ms=…, tool_ms=…, total_ms=…, user_id=…)` — emitted only on the
success path (after adapt); early returns (unknown tool :63, 401 :85, 403 :98, exception :124, bad type :139)
emit their own event without timing totals.
Query: `list_logs(type=[app], text=["tool.timing"], startTime=2026-11-22, direction=forward, limit=100)` →
hasMore=false, **11 events total**, all on 2026-12-21 11:28–12:37Z, one pseudonymous user (Inc A retest).
App logs are retained from 2026-12-07 (earliest app line 2026-12-07T18:02Z), so there were no tool calls
on this service 12-07 → 12-21 11:28 (the 12-09..12-20 POST /mcp traffic is connect/list cycles only).

| tool | n | p50 total_ms | p95/max total_ms | auth_ms range |
|---|---|---|---|---|
| organize_thoughts | 3 | 94.0 | 142.1 | 0.4–0.5 |
| start_prioritization_flow | 4 | 116.0 | 169.7 | 0.5–1.4 |
| load_saved_board | 3 | 73.2 | 164.5 | 0.6–0.7 |
| delete_my_data | 1 | 77.8 | 77.8 | 0.6 |
| edit_board | 0 | — | — | — |
| read_board_before_editing | 0 | — | — | — |

(nearest-rank percentiles; n is far too small for a real p95 — "p95" = max here.) tool_ms ≈ total_ms;
the time is the backend round trip (persist/get). Render request log for the same calls: 76–181 ms.
Error-event query (`text=[tool.dispatch.unexpected_error, tool.dispatch.unauthorized, tool.dispatch.forbidden,
clarity.persist.error|failed|validation_failed, clarity.retrieve.error|failed, jwks.fetch.error|failed,
tool.dispatch.unknown, clarity.persist.success]`) → only 7 × clarity.persist.success, zero error events.
Every 400 is accompanied by an ERROR `Error in message router streamable_http.py:880` + rich traceback
(e.g. 2026-12-09T14:57:42Z … 2026-12-19T04:59Z, 40 shown on the first page alone) → log noise at ERROR level.

## (c) Numbers — capacity snapshot (Render)

`get_service(srv-d90din3sq97s7399nbl0)`: plan `starter`, `numInstances: 1`, region frankfurt, `healthCheckPath: ""`,
`autoDeploy: yes`, `autoDeployTrigger: commit`, `branch: main`, start command
`uvicorn mcp_server.mindsort_claude.server_dupl:create_app --factory --host 0.0.0.0 --port $PORT` (no `--workers`,
no `--limit-concurrency`, no `--timeout-keep-alive` → 1 process, 1 event loop).
`get_metrics` 2026-12-14T12Z→now, 12 h buckets: cpu_limit 0.5, cpu_usage (MAX agg) ≈0.0013–0.0014 CPU,
memory_limit 536,870,900 B (512 MiB), memory_usage 83.5–93.5 MB (~17 %), instance_count 1 throughout.
Largest single POST /mcp response in window: 526,830 B (2026-12-21T12:32:43Z, p50 latency 23 ms — consistent
with a widget resource read; not opened).

## (b) Findings — PART 1 readiness (Workstream C)

| ID | Requirement / source | Evidence | Verdict | Proposed fix (describe only) | Owner decision? | ChatGPT impact |
|---|---|---|---|---|---|---|
| R1 | Scalability doc fit (doc/inc_b_inputs/Scalability_and_TAM_Priority_Guard_Suite.md, read in full) | Doc is written for PG/"Focused" on ChatGPT (L7-9 "OpenAI weekly users", L55 "Featured in ChatGPT App Directory", L91-268 Google Calendar quotas, L151 "How Focused uses the API"). It has **no MindSort and no Claude scenario**. Architecture it assumes: "FastAPI + PostgreSQL + Redis + Celery worker" (L30), PgBouncer at baseline (L47, L332), "MCP servers scale independently of backend. Backend remains the only stateful component." (L89). | FINDING (doc not applicable as-is) | Owner/PO to write a MindSort-Claude sizing note: Claude-directory reach assumption, DAU, tool calls/DAU, payload sizes. | Yes — the numbers are business assumptions, not derivable from code. | Doc's ChatGPT scenarios also cover MindSort-OpenAI implicitly; same gap. |
| R2 | Conservative scenario ≈2 req/s peak (doc L27) vs MindSort-Claude capacity | Starter 0.5 CPU / 512 MiB, 1 instance, 1 uvicorn worker; observed CPU ≈0.0014, mem ~92 MB. Tool latency p50 73–116 ms, dominated by one backend round trip (persistence.py:75-82, 154-160). Observed load: 325 POST /mcp in 12 days. **Assumption** (not load-tested, per rules): one async worker handles I/O-bound tool calls concurrently; ~2 req/s at ~0.1–0.2 s each needs <1 concurrent slot on average → conservative scenario fits with large headroom. Baseline (≈15 req/s, L43) is plausible on one starter worker for I/O-bound calls but CPU-bound work (pydantic validation, JSON of up to 40 k-char projections, 0.5 MB widget reads) is untested. | PASS (conservative) / NOT VERIFIED (baseline+) | Before Baseline: measure under a controlled load test (separate briefing), consider `standard` plan or 2 instances (stateless_http=True at server_dupl.py:565 makes horizontal scaling possible). | Yes — plan/cost decision. | None directly; MindSort-OpenAI is a separate service. |
| R3 | Single instance, no health check | `numInstances: 1`, `healthCheckPath: ""` while the app serves `/health` (server_dupl.py:624-630). Render therefore cannot gate a deploy on readiness or restart on a hung process; every deploy is a single-instance swap. `autoDeploy: yes` on every commit to `main`. | FINDING | Set Render health check path to `/health` (config change, no code). Keep in mind auto-deploy on any `main` commit redeploys MindSort-Claude (incl. commits touching other apps, since poetry.lock is shared). | Yes — Render config change is a prod change. | Same pattern to check on MindSort-OpenAI service (not inspected). |
| R4 | DB pooling (doc L47 PgBouncer) | backend/core/database.py:22-28 `pool_size=10, max_overflow=20, pool_pre_ping=True`; no `pool_timeout`, no `statement_timeout`/`command_timeout` → a slow query waits up to SQLAlchemy default pool_timeout 30 s, longer than the MCP side's 8 s cap. Backend is shared by all apps (not inspected on Render). No PgBouncer. | PASS for current scale / FINDING (no DB-side timeout) | Add `pool_timeout` ≤ 8 s and a statement timeout on the backend engine so the backend fails before the MCP's 8 s cap. | Yes — backend is shared with PG + MindSort-OpenAI. | Affects all apps (shared backend). |
| R5 | HTTP client reuse + timeouts | mcp_server/clarity/http_client.py:15,30 module-level `httpx.AsyncClient(timeout=10.0)` reused; persistence.py:21,75-82 wraps each call in `asyncio.wait_for(timeout=8.0)`; JWKS client separate `httpx.AsyncClient(timeout=JWKS_FETCH_TIMEOUT_SECONDS)` (mcp_auth.py:66; MindSort-Claude config.py:248-251 default 5 s); OAuth proxy client timeout 30 s (server_dupl.py:643-647). httpx default pool limits (not configured). | PASS | — | No | Shared code (clarity) — same for MindSort-OpenAI. |
| R6 | JWKS cache | mcp_auth.py:52-141: TTL 24 h (config.py:238-241), max stale 7 d (243-246), double-checked lock, stale-cache fallback on fetch error (136-138), fail-closed when no cache (141). Logs: `jwks.fetch.success keys_count=1` 2026-12-09/10/12 etc., otherwise `jwks.cache.hit`. | PASS | — | No | Shared. |
| R7 | Payload bounds | organize_thoughts: ≤10 clusters (organize_thoughts.py:318), tags maxItems 3 (:139,:153); **no maxItems on thought_items and no maxLength on item text in organize_thoughts schema** (:113-116, :128-132), whereas edit_board caps 500 chars (board_utils.py:36, edit_board.py:790) and ≤3 additions (edit_board.py:1021). /mcp has no body-size limit ("NOT PORTED: PG's P1-b body-size guard … MindSort defines no such limit", server_dupl.py:297-302). Output side bounded: 40 k-char projection (response_adapter_dupl.py:31), 120-char names (:36). | FINDING (input side unbounded) | Add item-count/length bounds to organize_thoughts schema + validation, and the body-size guard already logged as "a separate increment" (server_dupl.py:301-302). | Yes — affects tool schema (review-visible). | organize_thoughts schema is shared clarity code → also MindSort-OpenAI. |
| R8 | Behaviour at doc scale beyond Baseline | Single starter instance, no autoscaling, no rate limiting (owner: covered by OAuth/security auditor). Doc's own High-Growth plan (L66-76) calls for multi-region, replicas, Prometheus — none present. | N/A for submission (scale is hypothetical) | Revisit when usage data exists. | No (informational) | — |
| R9 | Latency baseline | See (c): POST /mcp p50 7 ms / p95 112 ms / max 388 ms (n=325); tool.timing p50 73–116 ms, max 169.7 ms (n=11). | PASS (small sample) | Keep tool.timing; n=11 is not a baseline — re-measure after directory traffic. | No | — |
| R10 | Protocol-version 400s (326 B) | See (c): 92/325 = 28.3 % of POST /mcp are 400, all 326 B, all `Claude-User`; pre-Inc-A 32.0 % (82/256), 3e083c4 18.2 % (6/33), 30ed5ba 11.1 % (4/36). Each 400 also logs an ERROR traceback (`Error in message router streamable_http.py:880`). ~39 of 92 are isolated (no 200/202 within 5 s after). | FINDING (pre-existing, not Inc A) | Per INVESTIGATION…:66-76: (1) log the incoming MCP-Protocol-Version for a day; (2) upgrade `mcp` (shared poetry.lock → all services). SDK version detail is the transport auditor's scope. | Yes — cross-service dependency upgrade. | `mcp` upgrade touches MindSort-OpenAI + PG-OpenAI too. |
| R11 | Directory health-badge risk | submission.raw.md (2026-12-21, read in full) L188 only says the listing page covers "the server health and usage metrics you get after publication"; verification.raw.md (read in full) defines Verified/Community/Custom labels only — **neither gives a threshold or says how 4xx are counted**. 2026-12-21/publish.raw.md:79,125 "dashboard … shows the server's health and usage by tool". The "~5 %" threshold in INVESTIGATION…:63 is unsourced in the captured docs. | NOT VERIFIED (rule unknown) / risk real if 4xx count | Capture `managing-your-listing` / `after-publishing` pages (not in sources_raw/2026-12-21) before resubmission; if health counts 4xx, 28 % is far above any plausible threshold. | Yes — whether to fix before resubmission. | n/a |
| R12 | Backend down / timeout — **read-modify-write tools** | persistence.get_cluster returns sentinel `{"status": "error"}` on 5xx/timeout/exception (persistence.py:137,194,200). load_saved_board.py:95-96 and read_board_before_editing.py:103-108 check it ("Unable to … right now. Please try again"). **edit_board.py:962-972 and start_prioritization_flow.py:580-592 do NOT**: `if not cluster_record` is False for the truthy sentinel, then `cluster_data` is missing → `clusters_data == []` → returns `ERROR_NO_BOARD = "No board found. Create one with organize_thoughts first."` (edit_board.py:59). | **FINDING (untruthful, data-loss-adjacent)** | Check the error sentinel in both tools exactly as load_saved_board does, returning a "temporarily unavailable, try again" error. Add a test per tool for the sentinel. | Yes — code change to shared clarity tools; found-a-bug → STOP & report (RULE 0a). | **Shared clarity code: identical behaviour on MindSort-OpenAI.** Risk: during a backend blip Claude is told no board exists and is steered to organize_thoughts, which overwrites the board (organize_thoughts.py:8) once the backend recovers. |
| R13 | Backend down — write tools | organize_thoughts.py:519-575, edit_board.py:1078-1132, start_prioritization_flow.py:647-~690: persist None or exception → isError + "could not be saved" + guidance "Do NOT imply the board was updated". persist_cluster never raises (persistence.py:118-122). | PASS (truthful) | — | No | Shared. |
| R14 | Partial save | organize_thoughts: single POST, nothing persisted on failure. edit_board: ops applied in memory fail-fast (edit_board.py:1036-1056), persist only after all succeed (1078+) → atomic; no half-save. But the failure text "Operation {i+1} ({op}) failed: {error}" (1049-1053) does not say that earlier ops were NOT applied. Backend side: whether `POST /api/clarity/clusters` replaces in one transaction relies on get_db commit-at-end (database.py:47-55). | PASS (atomic) / minor FINDING (message ambiguity) | Say "no changes were saved" in the fail-fast message. | Optional | Shared. |
| R15 | JWKS fetch failure | Middleware: non-PyJWT exception → **503** `server_error`, no challenge (server_dupl.py:364-382) — avoids re-auth loop. Dispatch path: generic exception → UnauthorizedError (mcp_auth.py:677-679) → "Authentication required. Please connect your account." (tools_dupl.py:83-95), but only reachable if JWKS fails between middleware and dispatch on the same request (cache already warmed by middleware). No `jwks.fetch.error` in retained logs. | PASS | — | No | PG/OpenAI variants not checked. |
| R16 | Malformed input / unknown tool / handler crash | Unknown tool → isError "Unknown tool" (tools_dupl.py:61-72); handler exception → logged `tool.dispatch.unexpected_error` + "Something went wrong. Please try again later." (:121-134); wrong return type guarded (:138-150). Malformed JSON-RPC handled by SDK (400, see INVESTIGATION H2/H3). | PASS | — | No | — |
| R17 | Observability | Per call: `tool.dispatch.executing`, `tool.timing`, `clarity.persist.success`/`clarity.retrieve.success`, `http.request` (server_dupl.py:41-116) — sufficient to correlate (correlation_id on persistence lines; user_id is a pseudonymous UUID). Gaps: tool.timing absent on error paths; the R12 case would log nothing at warning level in edit_board/start_prioritization_flow (sentinel silently treated as no board). Content: persistence failure logs include `response=response.text[:200]` (persistence.py:90,103,109,115,187,193,260,268,275) — a FastAPI 422 body echoes the failing `input`, which can contain board text. Not observed in retained logs (no failures). Data/logging owned by another auditor — flagged only. | PASS with FINDING | Log status + error type only, not response body. | Yes (logging policy) | Shared clarity code. |
| R18 | ERROR-level noise | Every SDK 400 emits ERROR `Error in message router` + traceback (≥40 on the first page of the app-log query). Real errors would be buried. | FINDING (ops) | Resolves with R10; otherwise filter in log alerting. | No | Same on other MCP services per INVESTIGATION. |
| R19 | DEBUG logging in production | Retained app logs contain `[debug] jwks.cache.hit` / `jwks.fetch.start` lines on this service (e.g. 2026-12-09T14:57:42Z). DUPL sweep doc L139 records the same for PG-Claude. Volume/noise, and any debug event with arguments emits in prod (tools_dupl.py:54-56 logs argument *keys* only — OK). | FINDING (minor) | Set LOG_LEVEL=INFO on the service. | Yes (env change) | — |

Rate limiting on /mcp (item 6): owner/coordinator assigned to the OAuth/transport auditor — not re-investigated here.

## (b) Findings — PART 2 clean-up root causes (Workstream D)

pytest runs (sequential, never concurrent; all with `-p no:cacheprovider --maxfail=100000`):
1. `--collect-only -q mcp_server/clarity/tests/test_www_authenticate.py` → `ImportError: cannot import name 'build_unauthorized_error'` … `Interrupted: 1 error during collection`.
2. the 3 shim tests by node id → `2 failed, 1 skipped`.
3. `--continue-on-collection-errors -q -rfE tests/unit/mcp_claude_mindsort tests/unit/mcp_clarity mcp_server/clarity/tests mcp_server/mindsort_claude tests/integration/clarity` → **97 failed, 822 passed, 1 skipped, 1 deselected, 1 xfailed, 1 error in 28.20s** (log: scratchpad/incb/pytest_mindsort.log).
4. `-q -rfE tests/unit/mcp_clarity` alone → **71 failed, 434 passed** (log: scratchpad/incb/pytest_clarity_alone.log).

| ID | Item | Evidence | Verdict | Proposed fix (describe only) | Owner decision? | ChatGPT impact |
|---|---|---|---|---|---|---|
| K1 | `mcp_server/clarity/tests/test_www_authenticate.py` imports `build_unauthorized_error`, `build_forbidden_error` (L2-6) | File created once in 75f90d7 (2025-12-25, "Fix OAuth www_authenticate format + hardening"), never edited since (`git log --follow`). Functions renamed in **61a134a (2026-02-09)** "Fix auth error response format for ChatGPT OAuth re-auth": "Rename to build_unauthorized_meta() and build_forbidden_meta() … Return flat dict … RFC 7235 Bearer challenge string" — the test was not updated → red since 2026-02-09. Current functions: mcp_auth.py:496-535 (forbidden takes **no** `required_scopes` arg and emits **no** `scope=` — the old test's two 403-scope assertions L38-39, L47 describe behaviour deliberately removed). Coverage of the replacement: tests/unit/mcp_clarity/test_auth.py `TestMetaBuilders` L511-560 (`'error="invalid_token"'` L529, `resource_metadata=` L527, `'error="insufficient_scope"'` L555, resource-metadata URL tests L531/L557). HTTP-level 401 + WWW-Authenticate on MindSort-Claude: tests/unit/mcp_claude_mindsort/test_bearer_auth_validation.py:205-213 `assert cap.status == 401` / `assert cap.headers["www-authenticate"] == WWW_AUTH` (WWW_AUTH L134-135 incl. `scope="clarity.write"`), also L225, L270, L294; test_scaffold.py:150. **Side effect:** because testpaths include `mcp_server` (pytest.ini), this collection error makes a bare `pytest` session stop at collection ("Interrupted: 1 error during collection", run 1) unless `--continue-on-collection-errors` is passed — i.e. the documented baseline command in testing_baseline L127 cannot run any test today (inferred from pytest semantics + run 1; a full bare run was not executed). | FINDING | **Delete** the file (obsolete API; behaviour covered by the tests named). Do not port: its 403-`scope=` assertions describe a contract removed on purpose in 61a134a. | Yes — deleting a test file. | Shared clarity test; no runtime impact. |
| K2 | `TOOL_SCOPES["save_board"]` with no tool | mcp_server/mindsort_claude/config.py:510 and mcp_server/clarity/config.py:294. Added with the tool in **9216485** (2025-12-17, "Increment 12: Board Persistence (Explicit Save)", diff L778 `+ "save_board": ["clarity.write"]`). Tool deregistered in **c93fd4e** (2026-03-26, "Migrate to DB-only model with auto-persist (Increment 06)": "Remove save_board tool registration"), file deleted **f7134ec** (2026-03-27 "Delete deprecated save_board.py"); scope entry left behind, then copied into the MindSort-Claude config at creation **5ae514b** (2026-06-28). References: only tests/comments that call it a tombstone (test_bearer_auth_validation.py:374, test_scaffold.py:305), backend/apps/clarity/db_models.py:33 docstring ("explicitly saved board via `save_board` tool" — stale), and stale integration tests importing the deleted module (tests/integration/clarity/test_edit_board_operations.py:242,272 → `ModuleNotFoundError`; test_edit_board.py:5 docstring). Runtime: inert — `get_tool("save_board")` is None → "Unknown tool" before scope enforcement (tools_dupl.py:61-72). | FINDING (dead config) | Remove the key from both configs; fix the db_models docstring; delete/rewrite `TestAddThenSavePersists`. | Yes — touches shared clarity config. | Same tombstone in clarity config (ChatGPT). |
| K3a | `test_fixture_rebound_list_matches_shim` | Run 2: `ast.literal_eval(result.stdout.strip())` (test_scaffold.py:1405) → `SyntaxError`. Reproduced the subprocess: stdout line 1 = `… [info ] clarity.config.oauth_resolved env=dev jwks_url=…`, line 2 = the tuple repr. Log line emitted at import by mcp_server/clarity/config.py:361, introduced **178e770** (2026-07-05, "inc_94 … startup logging") — one day after the testing baseline. | FINDING (test inoperative, not product) | Parse only the last stdout line, or emit the repr behind a delimiter / to a file, or follow `test_discovery.py TestConfigGuards` (stderr substrings) as DUPL sweep L439-444 already proposes. | Yes — keep (fix), not obsolete: it guards REBOUND_GLOBALS drift (mcp_auth_dupl.py:77-91), and Inc A-era A22 work edited exactly that block. | none |
| K3b | `test_shim_assignments_match_rebound_globals` | Run 2: same SyntaxError at test_scaffold.py:1546, same cause. AST half is fine (current shim has exactly 10 `_shared.X =` lines, L93-102, matching the 10-name tuple L80-91 — checked by reading). | FINDING | Same fix as K3a. | Same | none |
| K3c | `test_fixture_restores_to_true_originals` | Run 2 (isolated): **SKIPPED** by its own guard (test_scaffold.py:1445 "Vacuous proof … never imported"). Run 3 (module + other suites): **FAILED** with the **same** `File "<unknown>", line 1 … SyntaxError` — the guard passes once the shim is imported, then the identical `ast.literal_eval(result.stdout.strip())` fails. This contradicts DUPL sweep L431-435 ("a different failure mode … should be diagnosed on its own rather than assumed to share a cause"): it **does** share the cause. | FINDING | Same fix; afterwards it becomes a real proof. | Same | none |
| K3d | Shim pollution is live outside the module | Run 3 only: tests/unit/mcp_clarity/test_auth.py `TestMetaBuilders::test_unauthorized_meta_resource_metadata_url` and `test_forbidden_meta_resource_metadata_url` FAIL (`'http://localhost:8002/…' in 'Bearer resource_metadata="http://localhost:8003/…"'`); in run 4 (clarity alone) they pass (71 vs 73 failures). Exactly the hazard documented at mcp_auth_dupl.py:8-23; the restore fixture does not cover other test modules. | FINDING (order-dependent tests) | Run mcp_claude_mindsort in its own session or make the restore fixture session/global (mcp_auth_dupl.py:21-23 already names the options). | Yes | Clarity tests flap depending on collection order. |
| K4 | MindSort entries in the documented known-red set | doc/testing_baseline_2026-07-04.md (read in full; **working tree has +41 uncommitted owner lines**, the 2026-08-24 amendment, `git diff --stat`: 41 insertions): the "Included but known-red" table (L55-62) and the 2026-08-24 table list **no** MindSort/clarity test. The only clarity mention is the 5-file "invisible" list L101-105. The shim trio is documented only in the DUPL sweep ticket (L399-450). Measured now: see table below. | FINDING (undocumented red) | Add a MindSort row set to the baseline (owner-approved doc edit). | Yes | Shared clarity tests = ChatGPT MindSort coverage too. |
| K5 | DUPL divergence — Inc A-touched files (`git diff --name-only 72e325f 30ed5ba -- mcp_server/mindsort_claude`: claude_result_facts_dupl.py, handlers/tools_dupl.py, response_adapter_dupl.py, tools_list_dupl.py) | see K5 detail below | mostly PASS (annotated); 2 unannotated | — | No (informational) except K5-3 | — |
| K6 | Stale docs | see list below | FINDING | Owner-approved doc edits | Yes (doc process) | — |

### K4 detail — MindSort/clarity red tests, measured 2026-12-21 (runs 3/4)

| Area | Fails | Cause (from first `E` line + code) | Category |
|---|---:|---|---|
| mcp_server/clarity/tests/test_www_authenticate.py | 1 collection error | K1 | obsolete API |
| tests/unit/mcp_claude_mindsort/test_scaffold.py (shim trio) | 3 (2 isolated + 1 skip) | K3 | test harness (stdout parse) |
| tests/unit/mcp_clarity/test_auth.py | 2 (only with shim imported) | K3d | test pollution |
| tests/unit/mcp_clarity/test_persistence.py | 9 | expect `None` on error, code returns sentinel `{"status":"error"}` (persistence.py:137,194,200) | stale test (contract changed) |
| tests/unit/mcp_clarity/test_edit_board.py | 12 | test last changed e2409d0 (2025-12-22), passes the board as arguments; tool fetches from DB since c93fd4e → unpatched `get_cluster` hits localhost → sentinel → **"No board found…"** (this is the R12 defect reproduced: e.g. `assert 'Operation 1' in 'No board found. Create one with organize_thoughts first.'`) | stale test; **also exhibits R12** |
| tests/unit/mcp_clarity/test_read_board_before_editing.py | 10 | asserts `result.meta is None` but tool returns `_meta={saved_board_hash,…}` (read_board_before_editing.py:140-142,192-196); `KeyError 'saved_board_hash'` in structuredContent; mocks raise instead of returning sentinel | stale test |
| tests/unit/mcp_clarity/test_tool_logic.py | 16 | pydantic ValidationError on ClusterInput/SubclusterInput fixtures; `thoughts_exhausted` not in output; provenance gate (`MINDSORT MODE STILL BINDING`) | stale test (schema/gate changes) |
| tests/unit/mcp_clarity/test_load_saved_board.py, test_increment10_contract.py | 6 + 6 | `KeyError 'last_updated'`, output-schema key sets changed | stale test |
| tests/unit/mcp_clarity/test_delete_my_data.py | 5 | input schema has no `confirm` (`assert 'confirm' in {}`); TextContent validation; `'deleted' == 'no_data'` | stale test |
| tests/unit/mcp_clarity/test_request_logging.py, test_health_endpoints.py, test_head_mcp.py | 3 + 1 + 1 | `'mindsort-mcp' == 'clarity-mcp'` — service renamed in bcf332b (2026-03-24, "Rename Clarity to MindSort AI"; clarity/server.py:196,400,420) | stale test (rename) |
| tests/unit/mcp_clarity/test_start_prioritization_flow.py | 2 | `IndexError: list index out of range` on content | stale test (not individually traced) |
| tests/integration/clarity/test_clusters_persistence.py | 7 | `'thoughts_exhausted' is an invalid keyword argument for ClarityCluster`; `KeyError 'boards'`; `201 == 422` | stale test (model change) |
| tests/integration/clarity/test_edit_board.py | 7 | same pre-DB-only argument shape as unit test_edit_board | stale test |
| tests/integration/clarity/test_edit_board_operations.py | 6 | 5 × isError (same as above) + 1 × `ModuleNotFoundError mcp_server.clarity.tools.save_board` | stale test / obsolete (K2) |
| tests/integration/clarity/test_request_logging_integration.py | 1 | service rename | stale test |

No failure in these suites pointed to a production defect other than R12 (which the edit_board tests stumble into rather than assert).
Not run: tests/integration/oauth_clarity, tests/integration/test_clarity_oauth.py, tests/integration/mcp_claude_mindsort (time/scope; one process at a time).

### K5 detail — Inc A `_dupl` files vs their named sources

- **K5-1 handlers/tools_dupl.py vs mcp_server/clarity/handlers/tools.py** (full `diff` run):
  annotated/intended: imports from mindsort_claude shim; adapter call + Widget-0b URI injection (tools_dupl.py:152-185, commented); Inc A change is one line, `adapt_tool_result(result, tool_name=name, arguments=arguments)` (:164).
  **Unannotated:** source logs `logger.info("mcp.request.tools_call", tool_name=name)` ("Distinct from tool.dispatch.* events for consistency with resources logging", clarity/handlers/tools.py:40-43); the dupl drops it with no comment. Low impact (tool.dispatch.executing still logs), but it is the "not every divergence is documented" the file header warns about. Also: early-return error results (unknown tool / 401 / 403 / exception / bad type, :61-150) bypass `adapt_tool_result` — static strings, no guidance, so benign; not annotated.
- **K5-2 claude_result_facts_dupl.py vs mcp_server/priority_guardian_claude/claude_result_facts.py** (AST symbol compare): only `facts_for` shared and **byte-identical**; PG-only 14 symbols (PG tools), MindSort-only 15 symbols (MindSort tools) — consistent with header "Copied … and adjusted for MindSort's result fields" (L2-4). **Unannotated duplication of shared constants:** `_MAX_PRIORITIES = 3` (L36) duplicates `board_utils.MAX_PRIORITIES = 3` (board_utils.py:22) and `_CRITERION_CATEGORIES = ("blocker","goal-aligned","relief")` (L35) duplicates the enum text in start_prioritization_flow.py:79,125 — silent drift risk if the shared values change. Fix: import `MAX_PRIORITIES` from board_utils.
- **K5-3 response_adapter_dupl.py and tools_list_dupl.py** name **no source** (headers L3-5: "NOT COMPARED … Unswept is not the same as clean"). Inc A changes are annotated inline (dated comments, e.g. tools_list_dupl "Inc A D4 (2026-12-20)", "Inc A review (2026-12-21)"; adapter "Inc A D3"). Residual naming staleness: the facts budget still uses `MAX_GUIDANCE_CHARS` (adapter ~L615 `_clip(…, MAX_GUIDANCE_CHARS)`) though guidance is no longer forwarded. Decision point: whether to name a comparison source for these two (PG-Claude's own response_adapter_dupl/tools_list_dupl) so a sweep can cover them.
- **Sweep coverage gap:** claude_result_facts_dupl.py was created in Inc A (+242 lines) after the 2026-08-09 sweep → the sweep's "mindsort_claude/ (7 files)" (DUPL L13) is now 8; this file is unswept.

### K6 detail — concrete stale statements

doc/structural_guideline_claude_vs_openai_MindSortAI.md (read in full, 435 lines):
- L4 "model-visible channel facts-based since Inc A, `c227427`" — deployed commits are 3e083c4 (12:17Z) and 30ed5ba (12:31Z); c227427 was never the live commit. L6 "Last updated: June 2026" contradicts L4-5.
- L71-78 tree names `server.py`, `handlers/tools.py`, `handlers/resources.py`, `registry.py / tools_list.py` — actual: server_dupl.py, handlers/tools_dupl.py, handlers/resources_dupl.py, tools_list_dupl.py, plus mcp_auth_dupl.py, discovery_dupl.py, response_adapter_dupl.py, claude_result_facts_dupl.py.
- L82 "UNTOUCHED during review" — superseded by its own L193 (2026-12-20).
- L138 chokepoint `mindsort_claude/handlers/tools.py` → tools_dupl.py.
- L142-145 "compact … names + item counts, bounded by MAX_PROJECTION_ITEMS=10 … Do NOT surface full clusters array" — read_board_before_editing now gets the full-text projection (response_adapter_dupl.py:55-57 `_FULL_TEXT_TOOLS = {"read_board_before_editing"}`, budget 40 000 chars L31; L18 "It must NOT bound the full-text path").
- L249-250 "None of these touch `clarity/` … none risk the OpenAI review" — Inc A touched clarity (L193).
- L254 "§8.1 `title` … currently missing (rejection blocker)", L307 "§8.3 Origin … currently absent", L320 "§8.4 … not in MindSort today" — all implemented (tools_list_dupl.py `_TITLE_OVERRIDES`/`_derive_title`; server_dupl.py:119 OriginValidationMiddleware; :259 BearerAuthMiddleware).
- L390-391 "MindSort privacy policy … currently missing" — status not verified here; privacy drafts exist in doc/inc_b_inputs/ (untracked). Needs owner update.
- L399-404 "2-line header" convention — actual headers carry the multi-line "NOT A COPY"/"NOT COMPARED" warnings (tools_dupl.py:1-10, response_adapter_dupl.py:1-5).
- L429 "`clarity/` is in review" — superseded (L193). L428 drift note (`delete_my_data.py` docstring `arguments: { confirm: bool }`) is **still true** (delete_my_data.py:59).

doc/testing_baseline_2026-07-04.md (read in full; working tree differs from HEAD by the uncommitted 2026-08-24 amendment, +41 lines):
- L3-4 counts (already flagged by its own amendment).
- L5 "Re-baseline post-submission (MindSort Claude submission is the priority)" — stale tag.
- L55-62 known-red table: no MindSort/clarity rows although ≥71 clarity unit + 21 clarity integration + 3 shim tests fail (K4).
- L101-105 lists test_www_authenticate.py as merely "invisible" to `pytest tests/` — it is a collection **error** that aborts a bare run (K1).
- L127 documented command `poetry run pytest -v --tb=short` still has no `--maxfail` override (L15-21 say it stops at 5) and no `--continue-on-collection-errors` (K1).
- L141 "Triage the 3 untriaged core/oauth tests" vs L63 "Triaged (core/oauth, 5 tests)".
- L184-187 History omits 2026-08-06/08-22 entries made in the body.

doc/README.md (read L1-60 and L195-222; MindSort mentions only L17, L217):
- L12 "`Claude_Compliance/` … exactly three things, no overlap" and L43-49 "15 files → 3" — HEAD tracks 7 top-level files there (incl. MINDSORT_CLAUDE_COMPLIANCE_ASSESSMENT.md, MINDSORT_CLAUDE_UI_UX_DESIGN_AUDIT.md, PG_CLAUDE_*.md, MCP_TOOLDESCR_COMPLIANCE.md) + `audit results/` + `sources_raw/` (`git ls-files doc/Claude_Compliance`); the working tree deletes 4 of them (uncommitted).
- L17 `clarity_doc/` — product renamed MindSort AI (bcf332b); folder name kept; no pointer to the MindSort-Claude docs (structural guideline lives at doc/ root).

doc/DUPL_DIVERGENCE_SWEEP_2026-08-09.md (read in full, 450 lines):
- L12-13 "mindsort_claude/ (7 files) … 15 files" — now 8 MindSort `_dupl` files (claude_result_facts_dupl.py added in Inc A, unswept).
- L73 MindSort server_dupl row (7 dropped) predates the A22/A22a BearerAuthMiddleware port (server_dupl.py:259-402); counts no longer describe the file.
- L413, L431-435 third shim test "different failure mode" — wrong; same literal_eval SyntaxError once the guard passes (K3c).
- L399-409 ticket "Repair before the next shim/auth change" — not repaired; still red today (run 2).

## (a) Files read

**In full:** doc/inc_b_inputs/Scalability_and_TAM_Priority_Guard_Suite.md (340 L); doc/pg_doc/INVESTIGATION_PG_CLAUDE_MCP_400_2026-12-17.md (86);
doc/Claude_Compliance/sources_raw/2026-12-21/submission.raw.md (198) and verification.raw.md (72); mcp_server/mindsort_claude/handlers/tools_dupl.py (199);
mcp_server/clarity/http_client.py (39); mcp_server/clarity/persistence.py (282); backend/core/database.py (63); mcp_server/mindsort_claude/mcp_auth_dupl.py (124);
mcp_server/clarity/tests/test_www_authenticate.py (47); doc/testing_baseline_2026-07-04.md (working-tree copy, 187, incl. uncommitted +41);
doc/structural_guideline_claude_vs_openai_MindSortAI.md (435); doc/DUPL_DIVERGENCE_SWEEP_2026-08-09.md (450).

**Partially (honest list — NOT read in full):** mcp_server/clarity/mcp_auth.py (679 L; grep of JWKS/except/raise + L496-537 — OAuth is another auditor's scope);
mcp_server/mindsort_claude/server_dupl.py (895; L286-404, L615-712 + symbol grep); mcp_server/mindsort_claude/config.py (562; L230-260, L500-520 + grep);
mcp_server/clarity/tools/edit_board.py (1184; L955-1140 + grep); organize_thoughts.py (616; L95-175, L300-330 + grep); start_prioritization_flow.py (804; L575-600 + grep);
read_board_before_editing.py (214; L97-110, L136-196); load_saved_board.py (209; L80-100); delete_my_data.py (grep); board_utils.py (grep);
backend/apps/clarity/routers/clusters_router.py (347; grep only — no timeout/size-limit tokens found); response_adapter_dupl.py (647; L1-60 + Inc A diff + grep);
tools_list_dupl.py (337; header + Inc A diff + grep); claude_result_facts_dupl.py (242; L1-40, L197-222 + AST symbol compare);
tests/unit/mcp_claude_mindsort/test_scaffold.py (2955; L1370-1560 + grep); tests/unit/mcp_clarity/test_auth.py (grep); test_bearer_auth_validation.py (L130-136, L200-215, L368-380);
doc/README.md (222; L1-60, L195-222 + MindSort grep). Not read: the three privacy/terms drafts in doc/inc_b_inputs (out of this auditor's scope).

## (d) Not verified, and why

- Directory health-badge rule (threshold, whether 4xx count, window) — not in the captured 2026-12-21 sources; `managing-your-listing`/`after-publishing` pages not captured.
- Root cause of the 400s on MindSort-Claude specifically (header not logged) — inferred from the PG investigation's constant-326-byte signature; protocol/SDK detail is the transport auditor's.
- Meaning of the ~39 isolated 400s with no retry within 5 s.
- Baseline-and-above capacity (≈15 req/s) — no load test permitted; R2 is an assumption.
- Backend Render service plan/instances and DB max_connections (shared backend not inspected).
- Whether a bare `pytest` currently aborts at collection for the whole suite — inferred (pytest semantics + run 1); full bare run not executed.
- tests/integration/mcp_claude_mindsort, tests/integration/oauth_clarity, tests/integration/test_clarity_oauth.py — not run.
- R12 was confirmed by code reading and by the unit-test reproduction (unpatched get_cluster → "No board found"), not by a production event (no backend error in retained logs).
- Render metric bucket alignment (metrics show 12-10..12-21 buckets vs request logs 12-09..12-21) — the request-log counts are authoritative here.
