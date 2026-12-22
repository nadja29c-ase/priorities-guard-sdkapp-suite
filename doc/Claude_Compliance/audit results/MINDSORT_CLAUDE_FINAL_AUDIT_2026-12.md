# MindSort AI · Claude — Final audit (Inc B Phase 1)

**Date:** 2026-12-21 · **Branch:** `inc-b-mindsort-claude` · **Audited production version:** `30ed5ba`
(MindSort-Claude, Render `srv-d90din3sq97s7399nbl0`, live since 2026-12-21 12:31 UTC)
**Briefing:** `claude increments/MINDSORT AI_(former Clarity)/mindsort_v1.0_claude/inc_B_mindsort_claude_final_audit_and_submission_readiness.md`
**Replaces** (does not extend): `MINDSORT_CLAUDE_MCP_TOOL_AUDIT_2026-08-24.md`.
**Phase 1 = audit only. No code was changed.**

Evidence detail lives in the working reports committed next to this file
(`audit results/inc_b_working/`): `MAIN_notes.md` (main auditor), `A_widget.md`, `B_oauth_security.md`,
`C_data_retention.md`, `D_readiness_cleanup.md`, `tools_list_source_30ed5ba.json`. Every finding below
cites its source ID there (M = main, W = widget, O = OAuth/transport, D = data, R = readiness, K = clean-up).

---

## 1. Summary

- **The rejection reason is resolved.** Re-verified independently: no verbatim / "exact" / "own words" wording
  anywhere Claude can see (tools/list, every result path, widget UI copy and bundle); Guard D present;
  `assistant_guidance` never forwarded on Claude (F01).
- **New must-fix findings before resubmission** (owner decided the fix 2026-12-21, Phase 2): user content in logs
  (F03, high), lost/misreported priority criteria (F04), directive text in results (F05), user text outside
  `<board_data>` (F06), two support addresses (F07), smaller description inaccuracies (F08–F11).
- **New bug, decision needed:** during a backend outage `edit_board` and `start_prioritization_flow` tell Claude
  "No board found. Create one with organize_thoughts first" (F12; shared code).
- **Suite-wide:** none of the scheduled cleanup jobs run in production (F35). Decided by owner: risk accepted,
  separate increment, **not a blocker**. PG retention doc corrected (`92102c6`).
- **Biggest open submission risks:** privacy policy does not cover MindSort/Claude (F44, pending input);
  28 % of `POST /mcp` return 400 on protocol version (F21, `mcp` upgrade = shared lock).

## 2. Scope and method

Surfaces audited (briefing §3–§6): tools/list (source; wire via integration test; host paste pending), every
result path of all 6 tools, widget/resources, prompts/resources/server instructions, OAuth/discovery/transport
(read-only, ADR_005 lock), data minimisation and retention, production readiness, clean-up.
Main auditor read the Claude-visible core and verified every critical agent claim before recording it
(verification notes in `MAIN_notes.md`). Production access: Render logs/config read-only (counts only, no user
content copied), Better Stack source list, single unauthenticated HTTP probes. No load test, no authenticated
production call, no test login.

## 3. Canonical sources (re-fetched 2026-12-21)

Captured with curl to `doc/Claude_Compliance/sources_raw/2026-12-21/` (sha256 in `MANIFEST.json`, commit `0093ef0`).

| Page | vs 2026-12-17 | Relevance |
|---|---|---|
| Software Directory Policy, Directory Terms, app-tools, authentication, lazy-authentication, testing, transparent-theming, plugin checklist | identical | — |
| review-criteria, submission, publish | changed | **An approved Community connector is no longer listed automatically: the developer must select *Publish* in the portal.** Some submissions also get human review. Status at claude.ai/directory/manage. |
| design-guidelines | changed | Fullscreen request only "from a click or key press"; composer "can" stay visible. Widget already complies (W, §6 of A_widget). |
| instance-supersession | changed | Unloaded copies can reactivate; `ui.domain` origin "can be" shared. Widget runs no election — no impact. |
| cross-compatibility | 308 → `getting-started` | byte-identical content under new URL |
| verification | new capture | Community vs Verified labels; no health threshold stated |

Policy §1–§5 and the connector pre-submission checklist were read in full; both are unchanged apart from the
Publish step. **Canonical requirements doc:** A-rows re-verified against December bytes (O-report §c): confirmed
A1–A6, A8–A15, A17–A20, A22, A24; **changed** A7 (Anthropic IP range no longer in text), A16 (now imperative
"Never accept it in the URL"), A21 (contact `directory@anthropic.com`), A23 (`offline_access` only if AS metadata
lists it). APP/M/X rows still cite August raw line numbers → doc update in Phase 2 (F60).

## 4. Files read

**In full (union):**
- `mcp_server/mindsort_claude/`: `server_dupl.py`, `mcp_auth_dupl.py`, `discovery_dupl.py`, `config.py`,
  `handlers/tools_dupl.py`, `handlers/resources_dupl.py`, `tools_list_dupl.py`, `response_adapter_dupl.py`,
  `claude_result_facts_dupl.py`; widget `src/App.tsx`, `utils.ts`, `main.tsx`, `types.ts`, `main.css`,
  `mindsort-dashboard-claude.html` (entry), `package.json`, `vite.config.ts`.
- `mcp_server/clarity/`: `tools/__init__.py`, `base.py`, `organize_thoughts.py`, `start_prioritization_flow.py`,
  `edit_board.py`, `load_saved_board.py`, `read_board_before_editing.py`, `delete_my_data.py`; `tool_logic.py`,
  `persistence.py`, `http_client.py`, `mcp_auth.py`, `discovery.py`, `config.py`, `request_context.py`;
  `tests/test_www_authenticate.py`.
- Backend: `apps/clarity/` (all 4 files), `core/oauth_provider/` (all modules, services, validators, jwt),
  `core/routers/oauth_provider_router.py`, `core/rate_limit.py`, `core/middleware.py`, `core/models.py`,
  `core/logging.py`, `core/database.py`, `main.py`, `jobs/retention_cleanup.py`, `shared/logging.py`;
  alembic `i9d0…`, `j0e1…`, `k1f2…`, `f6a7…`, `w3x4…`, `s9t0…`.
- Docs: Directory Policy, review criteria, submission, verification, authentication, testing, app-tools,
  design-guidelines, getting-started, instance-supersession, transparent-theming (2026-12-21);
  canonical doc lines 1–479; ADR_003, ADR_005, ADR_006; `INVESTIGATION_PG_CLAUDE_MCP_400_2026-12-17.md`;
  `pg_data_retention_and_permission_surface.md`; `OPERATIONS_USERDATA_ERASURE.md`; retention CSV;
  `Scalability_and_TAM_Priority_Guard_Suite.md`; EN privacy draft; testing baseline (working-tree copy);
  MindSort structural guideline; `DUPL_DIVERGENCE_SWEEP_2026-08-09.md`.

**Not read in full — stated honestly:**
- `CLAUDE_COMPLIANCE_REQUIREMENTS_CANONICAL.md` lines 480–633 (grep only by two auditors).
- Served widget bundle `widgets/mindsort-dashboard-claude.html` (511 KB minified): string searches, every URL
  literal, git provenance — not line by line; byte-for-byte rebuild not done.
- `board_utils.py` lines 121–174; `backend/core/celery_app.py` beyond the schedule (main read constructor,
  config and schedule); `token_service.py`, `session_service.py`, `offboarding_service.py`, `authorize.py`
  (read fully by B; targeted by C); `backend/core/config.py` (40–180), `dependencies.py` (grep);
  ADR_007, ADR_008, Shared Backend Architecture doc, DE privacy draft, DE ToS (targeted sections);
  `submission`/`lazy-authentication` raw pages by B (grep; read fully by D/main).
- Not relevant to the Claude surface, not read: `mcp_server/clarity/server.py` and `clarity/widget-react/`
  (ChatGPT server and widget), `tools/diagnostic_widget.py` (registered but not callable on Claude — F20).

## 5. Findings register

End-state legend: **Fix (owner)** = owner decided the fix 2026-12-21, implemented in Phase 2 ·
**Decision** = open decision point (§6) · **Decided** = owner decision recorded · **Pending input** = needs an owner
input (§7) · **PASS** / **N/A**.

### 5.1 Claude-visible surface (Workstream A)

| ID | Finding | Evidence | Verdict | End state | ChatGPT impact |
|---|---|---|---|---|---|
| F01 | Inc A claims re-verified: no verbatim/"exact"/"own words" on any Claude surface; Guard D; guidance never forwarded; facts carry no names/item text | tools_list_source_30ed5ba.json; response_adapter_dupl.py:572-574,605-608; facts module read in full; widget copy inventory (A §2) | PASS | PASS | — |
| F02 | Annotations: title, readOnlyHint, destructiveHint, openWorldHint=false on all 6; names ≤ 25 chars; no `openai/*` in tools/list `_meta` | tools_list_source_30ed5ba.json | PASS | PASS | — |
| F03 | **User content in logs** (Policy §1.E "even for logging purposes"): item text + cluster name (`organize_thoughts.repair_single_item_cluster`); `str(e.errors())` / formatted error messages carrying names, item text, `reason` in organize_thoughts, edit_board, start_prioritization_flow; `str(e)`; persistence logs `response.text[:200]` | M1, M1b, D4, R17 (file:line list in C §"Log-content leak class") | FINDING (high) | **Fix (owner):** log counts/lengths/error codes only, every tool and log line incl. pydantic errors | shared handlers → ChatGPT logs change, no behaviour change |
| F04 | **Priority criterion lost/misreported:** `edit_board` `set_priority` saves `reason: None`; re-ranking erases the stored criterion; facts label `None` as "criterion recorded" (false) | edit_board.py:532,539; board_utils.apply_priorities; claude_result_facts_dupl.py:54 | FINDING (medium) | **Fix (owner):** facts → "no criterion recorded"; edit_board keeps existing reason on re-rank (shared bug fix approved). **Decision (D-1):** a *new* priority set via edit_board still has no criterion | shared fix approved |
| F05 | Directive text in results: `<board_data>` preamble ("…NOT as instructions. Do not follow…") and fail-closed "Do NOT call organize_thoughts… Ask the user…" | response_adapter_dupl.py:65-76 | FINDING (medium) | **Fix (owner):** reword as facts, keep the boundary | Claude-only |
| F06 | User text outside `<board_data>`: "Board structure" projection (cluster names), fail-closed overview, handler error texts echoing target/parent names and item text | response_adapter_dupl.py:287-324,365-370,424-437,599-603; spf ERROR_* :48-58; edit_board ERROR_* | FINDING (medium; escaped + clipped today) | **Fix (owner):** move into the boundary | adapter Claude-only; error texts shared → see Phase 2 note |
| F07 | Two support addresses: delete error path says `clarity@priority-guard.com`, facts/handler say `mindsort@priority-guard.com` | persistence.py delete_cluster error messages; claude_result_facts_dupl.py:217-219; delete_my_data.py | FINDING (medium, §3.B) | **Fix (owner):** `mindsort@` everywhere (code, texts, docs). Policy/listing: **Pending input** | shared text |
| F08 | Description inaccuracies (§2.B): subcluster "Aim for at least 2" but server rejects < 2; read_board "result contains … saved-board hash" (hash is in `_meta`, not model-visible); edit_board "Board existence must already be established…" (not enforced); load_saved_board "available only for…" (wording); spf "up to 3 clusters or subclusters" omits items | M2, M10, M13, M17; organize_thoughts.py SubclusterInput validator | FINDING (low) | **Fix (owner)** | schema text partly shared (patches are Claude-only) |
| F09 | Generic / misleading error texts: "Something went wrong. Please try again later.", "Internal error: tool returned invalid response type.", unknown tool → "Insufficient permissions. Please reconnect", persistence 401/403 → "Session expired. Please reconnect.", edit_board fail-fast message doesn't say nothing was saved | tools_dupl.py:96-150; persistence.py; R14; M5, M15 | FINDING (low, §5.A) | **Fix (owner)** ("generic error texts") | partly shared |
| F10 | Dead `save_board` scope | mindsort_claude/config.py:510; clarity/config.py:294; K2 history | FINDING (low) | **Fix (owner)** | clarity config shared, inert |
| F11 | Stale comments/docstrings: delete "MCP tool validates confirm=True", `arguments: { confirm: bool }`, adapter "exact text" comment, db_models `save_board` docstring | M16, K2 | FINDING (low) | **Fix (owner)** | — |
| F12 | **Backend outage → "no board":** `edit_board` and `start_prioritization_flow` miss persistence's `{"status":"error"}` sentinel and answer "No board found/available. Create one with organize_thoughts first" — steering Claude to the tool that overwrites the board | edit_board.py:962-972; start_prioritization_flow.py:580-592; persistence.py get_cluster | FINDING (medium-high; Rule 0a: reported, not fixed) | **Decision (D-2)** | shared, same on ChatGPT |
| F13 | Free-text `reason` stored verbatim (D10 minimisation concern) | spf schema; board_utils.py:227-229 | noted | **Decided** (2026-12-20): free text, non-empty, no enum unless tests show a flow problem | — |
| F14 | Unbounded input: no item count/length cap in organize_thoughts; no body-size guard on /mcp | R7, D15; server_dupl.py:297-302 | FINDING (low) | **Decision (D-3)** | schema shared |
| F15 | `thoughts_exhausted` / `correctly_clustered` sent to backend and discarded; spf/edit_board send `False` | D11, M12 | N/A (not stored) | **Decision (D-4, minor):** stop sending | shared |
| F16 | Widget copy: "Changes are saved automatically" in a read-only view; "Session expired" when no session expired | W9 (App.tsx:1812), W10 (App.tsx:796-799) | FINDING (low) | **Decision (D-5):** needs widget rebuild + version bump | Claude-only |
| F17 | Widget design: 5 font sizes vs 3-level scale; inline card actions/data points vs "≤ 2 actions, 4–5 data points" (judgement); `role="text"` invalid; ext-apps `^1.2.2` not exact-pinned | W22, W23, W24, W29 | FINDING (low) / judgement | **Decision (D-5)** | Claude-only |
| F18 | Widget: built from reviewed source, no external origins, CSP `connectDomains []`, `resourceDomains [assets.claude.ai]`, `ui.domain` format correct, fullscreen only on click, no model messages, no OpenAI APIs | A §1–§6 | PASS | PASS | — |
| F19 | Claude never receives an empty result: every branch has facts or handler text | M/W17 resolution | PASS | PASS | — |
| F20 | `_diagnostic_tiny_widget` in shared registry: not advertised, and rejected by Claude `TOOL_SCOPES` (fail-closed) | tools_list_dupl.py allowlist; mcp_auth.py:398 | PASS | PASS | — |
| F-P | Prompts / resources list / server instructions: one UI resource, no prompts, no server instructions advertised | resources_dupl.py; server_dupl.py | PASS | PASS | — |

### 5.2 OAuth, transport, security (read-only; ADR_005 lock)

| ID | Finding | Evidence | Verdict | End state | ChatGPT impact |
|---|---|---|---|---|---|
| F21 | **MCP-Protocol-Version 400s:** 92/325 `POST /mcp` = 28.3 % (12-09…12-21), all 326 B, `Claude-User`; ~39 not followed by a retry; each logs an ERROR traceback. `mcp` 1.12.4 accepts only ≤ 2025-06-18 | R10, R18, O23; poetry.lock:1228-1229 | FINDING (pre-existing) | **Decided by owner 2026-12-22: assess first, no upgrade.** Assessment: `inc_b_working/DEPENDENCY_ASSESSMENT_2026-12-22.md` (first accepting version mcp 1.24.0; forces uvicorn ≥ 0.31.1; recommendation: separate dependency increment) — awaiting owner decision on the recommendation | all services |
| F22 | starlette 0.36.3: CVE-2024-47874 (confident), CVE-2025-54121; cryptography/mcp CVEs likely, not verified | O32 | FINDING | **Decided by owner 2026-12-22: assess first, no upgrade.** Reachable only on the shared backend (`/oauth/*/token`, `/revoke`, consent POST); see assessment | all services |
| F23 | No 403 `insufficient_scope` at HTTP level (scope checked at dispatch → 200 + isError) | O3 | FINDING (low) | **Fix (owner 2026-12-22), Inc B Phase 2:** 403 + `insufficient_scope` when the scope is missing; test PG sign-in after deploy | Claude-only file |
| F24 | A18: consent screen shows no redirect hostname, no loopback warning | O7; authorize.py:788-797 | FINDING (spec) | **Fix (owner 2026-12-22), Inc B Phase 2:** show the redirect hostname on the consent screen (shared AS, approved although it affects PG); test PG sign-in after deploy | shared |
| F25 | Rate limiting: OAuth limits keyed on client-supplied first `X-Forwarded-For`, fail-open without Redis; none on `/mcp` | O28 | FINDING (medium/low) | **OAuth limits — Fix (owner 2026-12-22), Inc B Phase 2:** key on the IP Render records, not a client header (shared AS; test PG sign-in). **`/mcp` — Decided by owner: no rate limit for now.** Risk assessment: every `/mcp` request needs a valid bearer token (401 before any tool work), the Origin check applies, and the user is taken from the token's `sub`, so a token can only read/write its own board — **no cross-user access**. Residual risk: load from one valid token (Starter 0.5 CPU, backend writes, unbounded organize_thoughts payload F14) degrading availability for others; no data exposure | AS shared |
| F26 | Unused `/oauth/*` proxy on the MCP host forwards client XFF and logs response body hex (≤ 120 B of DCR response) | O29; server_dupl.py:636-771, :758, :763 | FINDING (low) | **Fix (owner 2026-12-22), Inc B Phase 2:** register proxy logs only status and length of the response (routes themselves: D-9 still open) | none |
| F27 | Backend logs authorization-code fragments (`code_prefix`, `success_url[:80]`) | O30; consent_ui.py:266-286 | FINDING (low) | **Fix (owner 2026-12-22):** consent step logs only the redirect hostname. Shared backend fix: **separate review hash, separate deploy, PG sign-in test after deploy** | shared AS |
| F28 | Config: `CLARITY_CLAUDE_INTERNAL_API_SECRET` dead (docs say "MUST be set"); persistence secret has no boot guard; two backend URL vars (wrong `CLARITY_BACKEND_URL` breaks save/load silently); hidden coupling to clarity prod guards | O24–O27 | FINDING | **Decision (D-10)** (briefing D2/D3) | clarity config shared |
| F29 | Unknown-`kid` forces JWKS refetch, no cooldown | O18 | FINDING (low) | **Decision (D-7)** | shared |
| F30 | CORS preflight lacks MCP headers; `HEAD /mcp` ACAO `*` (only matters for direct browser calls — unverified) | O20 | FINDING (low) | **Decision (D-7)** | none |
| F31 | DCR default scope `pg.access`; MindSort works only if Claude registers with `clarity.write` | O14 | NOT VERIFIED | evidence from prod DCR logs in Phase 2 | shared |
| F32 | CIMD not offered (recommended); extra audience `MCP_SERVER_URL` accepted | O13, O17 | note | **Decision (D-8)** | shared |
| F33 | TLS: GTS WE1, TLS 1.3, http→301; mindsort-mcp cert expires **2027-01-22** (auto-renew not verified) | O21 | PASS (watch) | Checked 2026-12-22 (owner request): both hosts are Render custom domains (CNAME `*.onrender.com`, Cloudflare edge), Google Trust Services 90-day certs; renewal evidenced on `www.priority-guard.com` (new cert 2026-12-13, same platform/issuer). `mindsort-mcp` cert 2026-10-24 → 2027-01-22, renewal expected ~30 days before expiry. Render custom-domain status page not readable via the available API — re-check the served cert in Phase 3 | — |
| F34 | PASS set: PKCE S256, 401 + WWW-Authenticate (resource_metadata, scope), resource/AS metadata, callbacks, invalid_grant, refresh rotation, content types, no token in URL, clientInfo unused, token validation, Origin 403, Streamable HTTP stateless, domain ownership | O1, O2, O4–O6, O8–O10, O12, O15–O17, O19, O22, O33 | PASS | PASS | — |
| — | OAuth path correction: MindSort-Claude uses the root AS (`www.priority-guard.com` → `/oauth/pg/*`, ADR_005 Shape #3), not `/oauth/mindsort` (that is MindSort-OpenAI, Shape #2). Live check 2026-12-22: PRM `authorization_servers: ["https://www.priority-guard.com"]`, AS metadata endpoints `/oauth/pg/*`. The wrong path came from the main auditor's agent briefing, not the Inc B briefing | B "Key live facts" | info | Docs corrected 2026-12-22: `CANONICAL_MCP_URLS.md`, MindSort structural guideline §8.5, Inc B briefing note | — |

### 5.3 Data, retention, GDPR (Workstream B)

| ID | Finding | Evidence | Verdict | End state |
|---|---|---|---|---|
| F35 | **No scheduled cleanup runs in production** (6-month inactivity, 90-day audit log, expired OAuth codes/tokens/sessions, Google idle revoke): beat routes to queue `focused`, worker consumes `celery` only, `backend/jobs/*` never imported. **Risk:** the privacy policy promises deletion that does not happen; affects live PG. **Ways to resolve before resubmission:** (1) make the jobs run (worker consumes `focused` + task modules registered, then evidence in logs), or (2) change the policy wording to promise only what runs | D3 (verified by main: celery_app.py:54-70,77-171; start command) | FINDING (critical, suite-wide) | **Decided by owner:** risk accepted, implementation later as a separate increment. **Not a blocker.** PG retention doc corrected `92102c6` |
| F36 | Inactivity rule keys on `created_at` + "no active consent"; MindSort consent never revoked → boards kept forever (or deleted at account age 6 months) | D2; retention_cleanup.py:241-255 | FINDING | covered by F35's separate increment (rule redesign) — confirm (§6 D-11) |
| F37 | Retention table has no `clarity_clusters` row; no MindSort retention/permission doc | D1 | FINDING | **Decided (Inc A decision 5):** must-fix → Phase 2 docs (draft rows in C §4, outline C §5). Where canonical lives: **Decision (D-12)** |
| F38 | MindSort-Claude has no logging configuration: structlog defaults, DEBUG in production, no scrub | D5, R19 (verified by main: config.py:519-522) | FINDING | **Decision (D-13)** (env `LOG_LEVEL` and/or configure logging) |
| F39 | Client IP + user agent logged (`http.request`, uvicorn access); drafts say "no IP". For Claude tool calls the IP is Anthropic's egress; end-user IPs only on browser-hit routes | D6 (verified + nuance by main) | FINDING | **Decision (D-13)** + **Pending input** (live policy) |
| F40 | Orphan boards: Claude reconnect from a new browser/after 30 days creates a new user; old board unreachable, even by `delete_my_data` | D7/R5; ADR_007 §4 | FINDING | **Decision (D-14)** |
| F41 | Account deletion: `delete_my_data` points users to mindsort@ for full deletion, but suite-wide deletion is "not implemented — do not attempt"; PG offboarding excludes MindSort | D9 | FINDING | **Decision (D-14)** + **Pending input** |
| F42 | Session lifetime: code 30 days vs DB default/docstring 730 days vs drafts "2 years" | D13 | FINDING (doc) | Phase 2 doc fix + **Pending input** (policy wording) |
| F43 | Processors: Better Stack (backend logs, EU, 3-day retention) and Anthropic (host) not in drafts; MindSort-Claude logs stay in Render (Frankfurt) | D14; Better Stack source list | — | **Pending input** (live policy) |
| F44 | **Privacy policy coverage:** EN/DE Drive drafts do not mention MindSort, Claude or Anthropic; DE ToS Annex B describes "Clarity" as ChatGPT-only with explicit save | D18 | FINDING | **Pending input:** live policy EN+DE (12 gaps with proposed EN/DE wording in C §6) |
| F45 | `delete_my_data` deletes the board row (+ audit row); no history table | D8 | PASS | PASS |
| F46 | Old docs contradict code (CSV, architecture doc, PG doc) — 14 items | D16, C §7 | FINDING | Phase 2 docs |

### 5.4 Production readiness (Workstream C)

| ID | Finding | Evidence | Verdict | End state |
|---|---|---|---|---|
| F47 | Scalability & TAM doc has no MindSort or Claude scenario | R1 | FINDING | **Pending input / Decision (D-15)**: owner sizing assumptions |
| F48 | Capacity: Starter 0.5 CPU/512 MiB, 1 instance, 1 worker; CPU ≈ 0.0014, ~92 MB; conservative scenario (≈ 2 req/s) fits; beyond untested | R2 | PASS (conservative) / NOT VERIFIED | **Decision (D-15)**: load-test target/volume |
| F49 | Render `healthCheckPath` empty although `/health` exists; single instance | R3 | FINDING | **Decision (D-16)** (Render config) |
| F50 | DB pool without `pool_timeout`/statement timeout (can exceed MCP 8 s cap) | R4 | FINDING | **Decision (D-16)** (shared backend) |
| F51 | Directory health rule unknown: captured pages give no threshold or 4xx counting | R11 | NOT VERIFIED | Phase 2: capture `managing-your-listing` page |
| F52 | Latency: `POST /mcp` p50 7 ms / p95 112 ms / max 388 ms (n=325); `tool.timing` n=11 only (p50 73–116 ms) | R9 | PASS (small sample) | re-measure after traffic |
| F53 | Resilience PASS: HTTP client reuse + timeouts, JWKS cache (fail-closed, 503 not 401), write tools truthful on persist failure, edit_board atomic, unknown tool/handler crash handled | R5, R6, R13–R16 | PASS | PASS (except F12, F09) |

### 5.5 Clean-up (Workstream D)

| ID | Finding | Evidence | End state |
|---|---|---|---|
| F54 | `test_www_authenticate.py` imports functions renamed in 61a134a (2026-02-09); behaviour covered by `test_auth.py TestMetaBuilders` and `test_bearer_auth_validation.py:205-213`; its collection error stops a bare `pytest` | K1 | **Decision (D-17)**: recommend delete |
| F55 | 3 shim tests fail: subprocess stdout now starts with a config log line (178e770) → `SyntaxError`; `test_fixture_restores_to_true_originals` shares the cause (corrects DUPL sweep L431-435) | K3 | **Decision (D-17)**: recommend fix (keep) |
| F56 | Order-dependent clarity tests (shim pollution) | K3d | **Decision (D-17)** |
| F57 | 97 failing MindSort/clarity tests (822 pass) not in the documented known-red set; all stale tests (renames, contract changes, deleted `save_board`) | K4 | Phase 2: update baseline doc (owner has 41 uncommitted lines in it — stash before any edit) |
| F58 | DUPL divergence, Inc A files: mostly annotated; unannotated — `tools_dupl` drops `mcp.request.tools_call` log; facts hard-codes `_MAX_PRIORITIES` and the categories; adapter/tools_list name no source | K5 | Phase 2: annotate |
| F59 | Stale docs (structural guideline, testing baseline, README, DUPL sweep) — line lists in D §K6 | K6 | Phase 2 docs |
| F60 | Canonical doc: APP/M/X rows cite August raw lines; A7/A16/A21/A23 changed text | §3 | Phase 2 doc update |
| F61 | Deployed `CLARITY_CLAUDE_MCP_RESOURCE_URL` == connector URL (mismatch breaks the widget, OAuth still works) | W3, O4 | **Pending input** (Render env / portal) |

## 6. Decision points (briefing §8) — recommendation and trade-off

| ID | Decision | Recommendation | Trade-off |
|---|---|---|---|
| D-1 | New priority via `edit_board` `set_priority` has no criterion | Describe in the Claude `edit_board` text that criteria are recorded through `start_prioritization_flow` and that `set_priority` on a new target records none; facts then say "no criterion recorded" truthfully. Alternative: add optional `reason` to edit_board | Text-only keeps the flow; a schema field changes a shared tool |
| D-2 | F12 backend-outage "no board" | Fix now: check the error sentinel in both tools exactly like `load_saved_board`, return "temporarily unavailable"; test per tool | Shared code, ChatGPT gets the same (correct) behaviour |
| D-3 | Input bounds (F14) + `/mcp` rate/body limit (F25 part) | Add item length (500, as edit_board) and count bounds in organize_thoughts; port PG's body-size guard | Schema is review-visible and shared; very long dumps rejected |
| D-4 | Stop sending discarded `thoughts_exhausted`/`correctly_clustered` | Defer (minor) | — |
| D-5 | Widget fixes (F16, F17) | Fix W9, W10, W24, pin ext-apps 1.7.4 in one rebuild; leave W22/W23 unless you want a redesign | Rebuild + `WIDGET_VERSION` bump = new resource URI |
| D-6 | `mcp` + fastapi/starlette upgrade (F21, F22) | First log the incoming `MCP-Protocol-Version` for a day; then upgrade with a cross-service test + staged deploy plan (separate briefing) | Shared lock → all services redeploy; 28 % 400s is a health-badge risk if 4xx count |
| D-7 | MCP-side auth hardening (F23, F29, F30) | 403 in middleware; refetch cooldown; CORS headers or drop CORS | Low risk, Claude-only except F29 |
| D-8 | Shared AS items (F24, F25 XFF, F27, F32) | Separate AS increment; F27 (stop logging code fragments) is a one-line low-risk change | ADR_005 lock, affects PG + ChatGPT |
| D-9 | Unused `/oauth/*` proxy on MCP host (F26) | Remove routes (or at least body-hex logging) | ADR_005 lists the surface |
| D-10 | Config (F28) | Remove the dead secret var + doc rows; add prod boot guard for persistence secret and an https/host check on `CLARITY_BACKEND_URL` | Config surface; clarity config shared |
| D-11 | Inactivity rule redesign (F36) | Fold into the F35 separate increment | — |
| D-12 | Canonical retention docs: Drive vs repo | Make the repo copy canonical; Drive PDF references it | Drive readers need a pointer |
| D-13 | Logging config + IP (F38, F39) | Set `LOG_LEVEL=INFO`, configure structlog JSON; keep IP only where needed and disclose it | Env change = deploy |
| D-14 | Orphan boards + account deletion (F40, F41) | Short term: accurate wording (what mindsort@ can do); later: MindSort-scoped account deletion | Implementation is backend work |
| D-15 | Sizing + load test (F47, F48) | Owner writes MindSort-Claude assumptions; load test against a staging copy, not production | Cost of a staging service |
| D-16 | Render health check, DB timeouts (F49, F50) | Set `/health`; add pool/statement timeouts | Prod config; shared backend |
| D-17 | Tests (F54–F56) | Delete `test_www_authenticate.py`; fix the 3 shim tests; isolate shim tests | Deleting a test file |

### 6.1 Owner decisions 2026-12-22 (all of D-1 … D-17)

| ID | Decision | Round |
|---|---|---|
| D-1 | Text only: new priorities go through `start_prioritization_flow`; `set_priority` on a new target records no criterion; facts say "no criterion recorded". Re-ranking keeps the existing reason | M1 |
| D-2 | Fix now; test each tool (`edit_board`, `start_prioritization_flow`) | M1 |
| D-3 | Item length 500 + count limit in organize_thoughts; PG's body-size guard on `/mcp` | M1 |
| D-4 | **Decided by owner: no fix for now** (booleans, no user text) | — |
| D-5 | W9, W10, W24 fixed, ext-apps pinned to 1.7.4, one rebuild. W22/W23 **decided by owner: unchanged** | M1 |
| D-6 | Now: backend guard (reject multipart + cap body size on `/oauth/*/token`, `/oauth/*/revoke`, consent POST) and `MCP-Protocol-Version` logging on the MCP servers. Later: separate dependency increment, two rounds (FastAPI/starlette, then mcp + uvicorn). Not a blocker | B2 (guard); M1 (MindSort-Claude logging) |
| D-7 | Yes: 403 `insufficient_scope`, JWKS refetch cooldown, CORS fix | M1 |
| D-8 | F27 done (`1a8e746`). F25 (rate-limit key on the Render-recorded IP) and F24 (redirect hostname on consent screen **including the warning for local/loopback addresses**, as the spec requires) in B2. **F32 decided by owner: not now** — CIMD and the extra accepted audience (`MCP_SERVER_URL`) go to a later authorization-server increment (extra audience: revisit when MindSort-OpenAI is active again). Note for that increment: every new Claude connection registers a new OAuth client (DCR), and with the cleanup jobs not running (F35) the client table only grows — handle together with the cleanup increment | B2 / later AS increment |
| D-9 | Remove the unused `/oauth/*` proxy routes on the MindSort-Claude host | M1 |
| D-10 | Yes, as recommended (remove dead secret var + doc rows; prod boot guard for persistence secret; https/host check on `CLARITY_BACKEND_URL`) | M1 |
| D-11 | With the cleanup increment later | — |
| D-12 | Repo copy is canonical; the Drive PDF gets a pointer | docs |
| D-13 | `LOG_LEVEL=INFO`, structlog JSON, IP addresses only where needed; IP disclosure added to the privacy-policy list | M1 + policy list |
| D-14 | Accurate wording now (what mindsort@ can do; account deletion by email within one month); implementation later | M1 |
| D-15 | **Decided by owner: no load test for now.** Risk: capacity above the conservative scenario (≈ 2 req/s) is unmeasured; single Starter instance; the shared backend is not sized for MindSort traffic; no `/mcp` rate limit (F25) | — |
| D-16 | Render health check `/health`; DB `pool_timeout` + statement timeout | B2 (DB), Render config |
| D-17 | Yes; delete `test_www_authenticate.py` only after showing its behaviour is covered elsewhere | M1 |
| — | Backend 8-char token/state prefixes in logs (session, Google): fix in B2 | B2 |
| — | PG-Claude register-proxy body logging: **separate small PG-Claude increment after Inc B**; documented here only | after Inc B |

## 7. Pending owner inputs

Live privacy policy EN + DE (URLs); English ToS URL; retention PDF or "CSV is authoritative"; current listing text
(name, descriptions, example prompts, screenshots, support/privacy URLs); claude.ai host-exposed tool list (paste);
S3/S4/S8 retest results on `30ed5ba`; Render env check for `CLARITY_CLAUDE_MCP_RESOURCE_URL` (F61).

## 8. Seeds for the Phase 3 submission checklist

- Portal: after approval, **select Publish** (new Anthropic process, 2026-12-21 capture).
- F35 cleanup jobs: **information, not a blocker** (owner: risk accepted). State in the package how the privacy
  policy wording relates to what runs.
- Privacy policy covers MindSort, Claude/Anthropic, processors, IP, retention, deletion routes (F39–F44).
- Support address `mindsort@priority-guard.com` in code, policy and listing (F07).
- Deployed hash == reviewed hash; tools/list on the wire == source; cert valid (F33); health-rule check (F51).

## 9. Not verified (and why)

claude.ai host-exposed tool list (paste pending); authenticated production `tools/list` (no test login — covered by
source = wire integration test); live rendering (dark mode, side panel, screen readers); token/register latency
and DCR scope Claude sends (no credentials); whether the XFF rate-limit bypass works (not exploited); Cloudflare
WAF and certificate auto-renewal; Render env values; Render log retention and backups; logs before 2026-12-07;
the ChatGPT MindSort service; the live privacy policy and listing; directory health-badge rules; capacity above
the conservative scenario (no load test).
