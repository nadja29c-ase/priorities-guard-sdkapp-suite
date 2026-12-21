# Auditor C — Data inventory, logging, retention (Inc B Phase 1, MindSort-Claude)
Status: COMPLETE. Branch inc-b-mindsort-claude, HEAD b77f688. Read-only audit.

## Log-content leak class (coordinator addition) — VERIFIED
User content (thought-item text, cluster/subcluster names, reasons, raw input) reaches structlog fields:

| ID | File:line | Event | Level | Field carrying user content |
|---|---|---|---|---|
| L1 | mcp_server/clarity/tools/organize_thoughts.py:363-368 | organize_thoughts.repair_single_item_cluster | INFO | `cluster_name=cluster.get("cluster_name")`, `item=thought_items[0]` (raw thought text) |
| L2 | organize_thoughts.py:413-415 | organize_thoughts.validation_failed_attempt_repair | WARNING | `details=str(e.errors())` — pydantic error dicts carry `input` (the offending value/subtree) and `msg` built from f"Cluster '{self.cluster_name}' ..." (L216, 223, 228) / f"Subcluster '{self.subcluster_name}'..." (L186, 191) |
| L3 | organize_thoughts.py:496-498 | organize_thoughts.repair_failed (reason=revalidation_failed) | ERROR | `details=str(repair_error.errors())` (same as L2). NB L470-474 repair_failed(no_applicable_repair) logs only error *types* — clean |
| L4 | organize_thoughts.py:557 | organize_thoughts.persist_failed | ERROR | `error=str(e)` — generic exception string; persist_cluster swallows its own errors, so low likelihood; not verified to be content-free |
| L5 | mcp_server/clarity/tools/edit_board.py:948-950 | edit_board.validation_failed | WARNING | `error=str(e.errors())` — pydantic `input` can include target_name/new_name/text values |
| L6 | edit_board.py:1060-1064 | edit_board.operation_failed | WARNING | `error=error` — messages interpolate user input: ERROR_CLUSTER_NOT_FOUND `'{name}'` (L62), ERROR_SUBCLUSTER_NOT_FOUND (L63), ERROR_PARENT_NOT_FOUND (L67), ERROR_TAG_LIMIT/ERROR_TAG_NOT_FOUND (L71-72), ERROR_AMBIGUOUS_NAME (L73), ERROR_DUPLICATE_NAME (L78-82), ERROR_NAME_COLLISION / SUBCLUSTER_NAME_COLLISION (new_name, L83-84), **ERROR_ITEM_TEXT_NOT_FOUND `'{text}'` (thought-item text, L89)**, ERROR_ITEM_TEXT_AMBIGUOUS (text + parent names, L90) |
| L7 | edit_board.py:1114 | edit_board.persist_failed | ERROR | `error=str(e)` (as L4) |
| L8 | mcp_server/clarity/tools/start_prioritization_flow.py:608-609 | start_prioritization_flow.priority_parse_failed | WARNING | `error=str(e)` of pydantic ValidationError — str() includes `input_value=` (can be the `reason`, `name`, `parent_name`) |
| L9 | start_prioritization_flow.py:630-632 | start_prioritization_flow.validation_error | INFO | `error=error` — ERROR_AMBIGUOUS_NAME `{name}` (L48), ERROR_INVALID_PARENT `{parent}` (L49), ERROR_ITEM_INDEX_OUT_OF_BOUNDS `{parent}` (L50), ERROR_DUPLICATE_NAME `{name}` (L54-58) — cluster/subcluster names |
| L10 | start_prioritization_flow.py:683 | start_prioritization_flow.persist_failed | ERROR | `error=str(e)` (as L4) |
| L11 | start_prioritization_flow.py:513-516 | ...malformed_input (unknown_top_level_fields) | INFO | `invalid_fields=unknown_keys` — argument KEY names only (model-chosen), not values. Low risk; noted |
| L12 | mcp_server/clarity/persistence.py:88-90,100-115,166-168,184-193,257-275 | clarity.persist.* / retrieve.* / delete.* failure events | WARN/ERROR | `response=response.text[:200]` — backend body. Backend 422 handler (backend/main.py:223-262) returns only field/message/type, no `input`; ClarityCluster validator messages contain no names (backend/apps/clarity/models/requests.py:42-68). So no user content expected. PASS with caveat (a 201 malformed body would be logged at L88-90 — backend returns only cluster_id/created_at) |
| L13 | persistence.py:118-121,196-199,278-281 | clarity.persist.error / retrieve.error / delete.error | WARN/ERROR | `error=str(e)` — httpx/timeout exceptions; no payload embedded (not verified for every httpx exception type) |
| L14 | mcp_server/mindsort_claude/handlers/tools_dupl.py:124-127 | tool.dispatch.unexpected_error | ERROR | `logger.exception` → traceback. With structlog DEFAULT config (see LOG-CFG) the ConsoleRenderer pretty-prints exceptions; exception *messages* raised from handlers could embed input. Default ConsoleRenderer does not show locals unless `rich`/`better-exceptions` installed with show_locals — NOT VERIFIED |
| CLEAN | load_saved_board.py (80-186), read_board_before_editing.py (92-170), delete_my_data.py (64-119), tools_dupl.py:54-56 (argument_keys = key names only), response_adapter_dupl.py (no logging at all), backend clusters_router.py (133-139, 233-239, 326-342: ids + counts only) | — | — | user_id (UUID), cluster_id, counts, status only. delete_my_data.py:116-119 logs `message` = persistence fixed strings or backend `detail` ("Deletion requires explicit confirmation...") — no user content |

Note load_saved_board.py:138-140 logs `meta=` (widget URIs only) — clean.

### LOG-CFG — MCP server logging configuration
- mcp_server/mindsort_claude/config.py:521-524: "NOTE: Currently unused - logging is configured via structlog defaults." No `configure_logging()`/`structlog.configure` call in mcp_server/mindsort_claude or mcp_server/clarity (grep `configure_logging` → only backend/main.py:55 and mcp_server/priority_guardian/server.py:598-599).
- Consequence (structlog library defaults; behaviour of defaults not re-verified against the installed structlog version): no level filter → DEBUG events (`tool.dispatch.received`, `organize_thoughts.handle.start`, `organize_thoughts.validation_success`, etc.) are emitted; no `scrub_sensitive_data` processor; output to stdout → Render log stream; NOT shipped by logtail handler (shared/logging.py:189-204 only runs inside configure_logging).
- Backend uses shared/logging.py configure_logging (backend/main.py:55): JSON, scrub of token/secret keys only (shared/logging.py:33-55 — no user-content keys), INFO in production, ships to Better Stack iff BETTER_STACK_SOURCE_TOKEN set (shared/logging.py:190-204).
- MCP RequestLoggingMiddleware (server_dupl.py:98-116) logs `client_ip` (X-Forwarded-For first hop) and `user_agent` (≤200 chars) on every request → IP address = personal data in Render logs. Path only, no query string, no body. OAuth proxy logs path/status only (server_dupl.py:666-698); `oauth.proxy.register_debug` logs first 60 bytes hex of DCR response body (server_dupl.py:753-759) — client registration metadata, not user content.


### Render log counts (srv-d90din3sq97s7399nbl0, MindSort-Claude MCP) — COUNTS ONLY, no values copied
- Available window: earliest retrievable line 2026-12-07T18:02Z → 2026-12-21 (≈14 days; Render log retention for this plan — not verified from Render docs).
- Format confirms structlog DEFAULT ConsoleRenderer (`2026-12-21 12:36:00 [info     ] tool.timing ...`), not JSON → LOG-CFG verified live.
- DEBUG level is emitted in production: `tool.dispatch.received` (debug) present → verified.
- uvicorn access log lines (`INFO: <client-ip>:0 - "GET / HTTP/1.1" 200`) present → client IPs logged twice (uvicorn + RequestLoggingMiddleware). shared/logging.py:183-184 would disable uvicorn.access, but it is never called here.
- Event counts in window: repair_single_item_cluster 0; validation_failed_attempt_repair 0; repair_failed 0; edit_board.operation_failed 0; edit_board.validation_failed 0; start_prioritization_flow.validation_error 0; priority_parse_failed 0; persist_failed 0; tool.dispatch.unexpected_error 0. => The leak paths exist in code but did not fire in the retained window. Older windows (before 2026-12-07) and the ChatGPT MindSort service (shared handlers) NOT checked.
- `user_id` (internal UUID) appears in every tool.timing / dispatch line → pseudonymous personal data in Render logs.

### Processors / log sinks (verified via tools)
- Render: service priorities-guard-mindsort-claude-mcp, region **frankfurt** (EU), plan starter (get_service). Backend/celery regions not re-checked.
- Better Stack: exactly 2 sources — "Priority-Guard-Suite-Shared Backend" (2397574) and "Priority Guardian MCP" (2397712); both data_region=europe, logs_retention=3 (days), metrics_retention=30. **No MindSort-Claude source** → MindSort-Claude MCP logs stay in Render only. Backend clarity.* events (clarity.cluster.upserted/retrieved, clarity.data.deleted — user_id + counts) go to the Shared Backend source IF BETTER_STACK_SOURCE_TOKEN is set on the backend (env var not read; last_data_on=2026-12-21 suggests it is).
- Render log streams (to a 3rd party) for the MindSort service: NOT VERIFIED (not exposed by get_service).

## RETENTION CONTROLS — CRITICAL EVIDENCE (written early)
### R1 Inactivity cleanup exists in code but does not cover MindSort users in practice, and is not executing in production
Code:
- backend/core/celery_app.py:162-170 `"cleanup-inactive-accounts-monthly": {"task": "backend.jobs.retention_cleanup.cleanup_inactive_accounts", "schedule": crontab(minute=0, hour=4, day_of_month=1), "options": {"queue": "focused", ...}}`
- backend/jobs/retention_cleanup.py:241-255 — `DELETE FROM core_users WHERE created_at < NOW() - INTERVAL '6 months' AND NOT EXISTS (active core_connections) AND NOT EXISTS (SELECT 1 FROM core_consents WHERE ... revoked_at IS NULL)`. clarity_clusters would be removed by FK CASCADE (backend/apps/clarity/db_models.py:78-83 `ForeignKey("core_users.id", ondelete="CASCADE")`).
Problems (code):
- (a) Clock is `core_users.created_at` (account age), NOT last activity. There is no last-activity column for MindSort (core_users has only created_at, backend/core/models.py:86-91; clarity_clusters.updated_at is not consulted). An active user's account becomes eligible 6 months after creation.
- (b) A MindSort user who completed consent has a `core_consents` row (consent_ui.py:224 `record_consent(... app_name=app_name ...)`, app_name "mindsort" per authorize.py:750). Nothing in MindSort ever sets consent `revoked_at` (grep: CoreConsent mutations only in consent_service.py:133-167 (re-grant clears revoked_at) and PG offboarding_service.py:406 (PG rows only); revoke_service.py:108,163 set token revoked_at only). => NOT EXISTS(active consent) is false forever => **MindSort users with consent are never deleted; clarity_clusters retained indefinitely**. Users without a consent row would instead be deleted 6 months after creation regardless of use.
- (c) No task touches clarity_clusters directly (grep `DELETE FROM clarity_clusters|delete(ClarityCluster` → only clusters_router.py:298 (user delete) and migration j0e1f2g3h4i5:34).
Production (Render, read-only):
- Celery service srv-d4o4vb4hg0os73a3ump0 startCommand `celery -A backend.core.celery_app.celery_app worker --beat --loglevel=info --concurrency=2` (get_service); autoDeploy "no", last updated 2026-10-16.
- Worker banner 2026-12-13T17:19:54Z: `[queues] .> celery exchange=celery(direct) key=celery` and `[tasks]` lists ONLY 4 tasks: backend.core.celery_app.auto_deactivate_focus, cleanup_event_descriptions, cleanup_scheduled_jobs, trigger_focus_activation.
- Beat logs `Scheduler: Sending due task cleanup-audit-logs-daily (backend.jobs.retention_cleanup.cleanup_expired_audit_logs)` daily, and oauth codes/tokens tasks — but every beat entry sets `"queue": "focused"` (celery_app.py:82,99,111,124,140,149,158,167) while the worker consumes only `celery`; and backend/jobs/retention_cleanup.py / oauth_cleanup.py are never imported by celery_app.py (no include/autodiscover; grep shows no import), so they are unregistered on the worker. No `Received task`, `succeeded in`, `unregistered` lines in 2026-12-07..21.
- => **None of the retention tasks (inactive-account delete, 90-day audit-log delete, OAuth code/token/session cleanup, Google idle revoke) is evidenced as executing.** Monthly runs (1st of month) fall outside the 14-day log window, so "never ran" is inferred from queue/registration, not observed. Messages are presumably accumulating in Redis list `focused` (NOT VERIFIED — Redis not inspected).
Verdict: FINDING (critical, shared infra; affects PG + ChatGPT apps too).

### R2 delete_my_data scope
- clusters_router.py:295-319 deletes ALL clarity_clusters rows for user_id (single row by UNIQUE constraint, db_models.py:125) and writes core_tool_audit_log row (app_name="clarity", action="delete_my_data", details {scope, rows_deleted, confirm_provided, trigger}) — no user content in audit row.
- No history/snapshot tables exist for MindSort: single-row replace-latest (db_models.py:35-45; upsert clusters_router.py:205-222). Previous versions are overwritten in place (Postgres MVCC dead tuples / backups aside — DB backup retention NOT VERIFIED).
- NOT deleted by delete_my_data: core_users row (id, chatgpt_user_id, openai_subject, created_at), core_consents row (app_name mindsort), oauth_access_tokens (+ encrypted refresh token), oauth_authorization_codes, oauth_sessions, core_connections DCR client row (user_id NULL — not personal), core_tool_audit_log (kept, intended 90d but see R1), Render/Better Stack logs. The tool description (delete_my_data.py:28, Claude override tools_list_dupl.py:61) correctly says board only, not account. PASS for stated scope.
- Error message references `clarity@priority-guard.com` (persistence.py:276,282) while success guidance says `mindsort@priority-guard.com` (delete_my_data.py:89,107) — inconsistent contact address (Claude does not see guidance per adapter, but `content` text from error path IS forwarded: delete_my_data.py:121-124 → adapter _sanitize_content_blocks). FINDING (minor).

### R3 Account deletion / offboarding
- No user-initiated account-deletion code path: only `DELETE FROM core_users` outside tests is retention_cleanup.py:242 (grep above; also stated in doc/ADR/ADR_006_token_revocation_semantics.md:91).
- PG offboarding (backend/apps/priority_guardian/services/offboarding_service.py:68-71, 342-408) deliberately filters PG rows only: `PG_APP_NAME = "priority_guardian"`, `PG_SCOPE = "pg.access"`; comment L68-69 "MindSort's rows carry "mindsort" / "clarity.write" and are never matched". => does NOT cover clarity_clusters or MindSort tokens. Correct by design, but means MindSort account deletion is manual-only.

### R4 OAuth data lifetimes (code)
- Access token 1h (backend/core/config.py:50 OAUTH_TOKEN_EXPIRY_SECONDS=3600); refresh 30d (config.py:51; jwt/utils.py:103-111). Rotation revokes old row but keeps it (token_service.py:352-354) until cleanup_expired_oauth_tokens deletes rows with both expired (backend/jobs/oauth_cleanup.py:134-137) — which is not running (R1).
- Auth codes 10 min (models.py comment) deleted by cleanup_expired_oauth_codes (oauth_cleanup.py:59-60) — not running (R1).
- oauth_sessions: code sets 30 days sliding (session_service.py:30 `SESSION_LIFETIME_DAYS = 30`, L78, L153) but DB server_default and model docstring still say 730 days (oauth_provider/models.py:253, 296-297; session_service.py:77 comment "730 days"). Expired rows deleted weekly by cleanup_expired_oauth_sessions (oauth_cleanup.py:210-211) — not running (R1). session_token_enc (Fernet-encrypted token "for audit/recovery", models.py:282-286) is retained — data-minimisation question.

### R5 Orphaned boards on Claude re-authorization
- Claude sends no login_hint/subject (ADR_007 §4, doc/ADR/ADR_007_user_identity_and_lifecycle.md:94-127). authorize.py resolution: login_hint → session cookie → `user = CoreUser(chatgpt_user_id=None)` new anonymous user (backend/core/oauth_provider/authorize.py:~350). ADR_007:121-124: "Full connector removal, cookie loss, a different browser, or expiry past 30 days each produce a new CoreUser. The prior data still exists but is unreachable".
- Consequence for MindSort: the old clarity_clusters row stays under the old CoreUser; delete_my_data (keyed on JWT sub → new user) cannot reach it; the old user's consent row is still active, so retention_cleanup never deletes it (R1b). => **user content retained indefinitely with no self-service route** and no identifying field for an email route (ADR_007 §5 / runbook §5). FINDING.
- pg_session cookie links identities ACROSS suite apps in the same browser (authorize.py "Priority 2"; oauth_provider/models.py:246-249 "allowing shared CoreUser identity across apps") — MindSort and PG data of one browser share one core_users row. Must be disclosed (purpose: cross-app sign-in).

---

## (a) Files read
In full: backend/apps/clarity/__init__.py, db_models.py, models/requests.py, routers/clusters_router.py; alembic i9d0e1f2g3h4, j0e1f2g3h4i5, k1f2g3h4i5j6, f6a7b8c9d0e1, w3x4y5z6a7b8, s9t0u1v2w3x4 (PG-only, nothing MindSort); mcp_server/clarity/persistence.py, http_client.py, tool_logic.py, tools/delete_my_data.py, organize_thoughts.py, start_prioritization_flow.py, edit_board.py, load_saved_board.py, read_board_before_editing.py; mcp_server/mindsort_claude/handlers/tools_dupl.py, server_dupl.py, response_adapter_dupl.py (no logging statements at all); backend/core/models.py, logging.py, middleware.py, oauth_provider/models.py; shared/logging.py; backend/jobs/retention_cleanup.py (needed for §3); doc/legal/pg_data_retention_and_permission_surface.md (§3-13 + header), doc/OPERATIONS_USERDATA_ERASURE.md, doc/Data_Retention_Strategy_Shared_Backend.csv, doc/inc_b_inputs/Privacy_Policy_PG_V1.0_EN_DRIVE_DRAFT.md.
Partially (targeted sections/grep, stated so): backend/core/celery_app.py (L1-175 schedule + task grep), oauth_provider/services/token_service.py (L120-200, 265-282, 348-405), session_service.py (L30, 60-98, grep rest), apps/priority_guardian/services/offboarding_service.py (header L1-130 grep + L342-408 filters), authorize.py (L236-360, 700-770), consent_ui.py/consent_service.py (grep), backend/jobs/oauth_cleanup.py (grep of delete predicates), board_utils.py (L1-120, 175-387), tools_list_dupl.py (grep of overrides), mindsort_claude/config.py (L510-530), backend/main.py (L40-120, 215-345), ADR_007 (§4, §7), ADR_008 (grep + §7), Shared_Backend_Architecture doc (grep + §3.1, §7, §9.3, §15.1), Datenschutz DE draft (grep of the corresponding claims), Nutzungsbedingungen DE (Anhang B L225-259 + grep).

## (b) Findings table
| ID | Requirement | Evidence | Verdict | Proposed fix (describe only) | Shared-code / ChatGPT impact |
|---|---|---|---|---|---|
| D1 | Retention table completeness (brief must-fix); GDPR Art. 5(1)(e), 30(1)(f) | CSV has no clarity_clusters row (Data_Retention_Strategy_Shared_Backend.csv:1-26; grep "clarity" → 0) | FINDING | Add rows (see §4 drafts) | Doc only; covers ChatGPT MindSort too |
| D2 | Storage limitation Art. 5(1)(e); policy promise "6-month inactivity cleanup" | retention_cleanup.py:241-255 keys on created_at + "no active consent"; MindSort consent never revoked → never deleted; active users w/o consent deleted at 6 months of account age | FINDING (critical) | Define a MindSort retention rule on last activity (e.g. clarity_clusters.updated_at / last tool call) and a job that deletes clarity_clusters rows (and orphan users) past it; decide consent revocation semantics | Shared job → affects PG, ChatGPT |
| D3 | Retention jobs must actually run | Worker banner 2026-12-13: queue `celery` only, 4 tasks registered; beat routes all jobs to queue `focused`; retention_cleanup/oauth_cleanup not imported (celery_app.py:77-171) | FINDING (critical, production) | Register job modules (include/imports) and align queue (worker `-Q celery,focused` or drop queue option); verify via logs; check Redis `focused` backlog | All apps; audit-log 90d, OAuth cleanup, Google idle revoke also not running → PG doc §11 "✅" claims false |
| D4 | No logging of user content (Policy §1.E/1.G minimisation; Art. 5(1)(c), 32) | L1-L3, L5, L6, L8, L9 table above | FINDING | Log only counts/types/error codes; replace `str(e.errors())` with error types+loc; drop `item=`, `cluster_name=`; log error *codes* not formatted messages | Shared handlers → ChatGPT MindSort too |
| D5 | Logging config | mindsort_claude/config.py:521-524 structlog defaults; DEBUG emitted in prod (Render); no scrub processor; uvicorn access log on | FINDING | Call shared configure_logging (INFO, JSON, scrub) in server_dupl.create_app; decide on IP logging | MindSort ChatGPT server (mcp_server/clarity/config.py:308-311) same pattern — not verified in its logs |
| D6 | Disclose IP processing | server_dupl.py:71-74,103 logs client_ip; uvicorn access lines include client IP (Render log, 2026-12-07); EN draft §2.4 "We do NOT collect ... IP addresses" | FINDING / PENDING INPUT | Either stop logging IP or disclose (log retention ≈14 d Render) | PG Claude server likely same — not verified |
| D7 | Orphan boards unreachable (Art. 17, 5(1)(e)) | R5 | FINDING | Inactivity-based deletion (D2) is the realistic control; document limitation | Claude-specific identity; ChatGPT mitigated by openai_subject |
| D8 | delete_my_data completeness vs claim | clusters_router.py:295-319; deletes the single board row + audit row; keeps identity/consent/tokens | PASS (board scope) | — | Shared |
| D9 | Account deletion route "contact mindsort@priority-guard.com" (delete_my_data.py:89,107) | Runbook §3: Operation B "not implemented ... Do not attempt"; ADR_008 §7.2; error path says clarity@priority-guard.com (persistence.py:276,282) | FINDING | Implement MindSort account-scoped deletion (Operation A analogue: board + mindsort consent + clarity.write tokens/codes) or change wording; unify contact address | Shared handler text (ChatGPT sees guidance); Claude sees error text only |
| D10 | `reason` minimisation (Policy 1.E) | start_prioritization_flow.py:122-126 `type: string, minLength 1` — no enum; Guard D L558-562 only non-empty; stored verbatim board_utils.py:227-229 | FINDING | Enum `blocker|goal-aligned|relief` in schema + server validation | Shared schema → ChatGPT |
| D11 | Data sent but discarded | persistence.py:66-70 sends thoughts_exhausted/correctly_clustered; backend ignores (requests.py:17-19) | N/A (minor) | Stop sending | Shared |
| D12 | content_hash = unsalted SHA-256 of board text (board_utils.py:329-387) | derived personal data, deleted with row | PASS (note in doc) | Mention in inventory | — |
| D13 | oauth_sessions lifetime docs | session_service.py:30 (30 d) vs models.py:253,296-297 (730 d default/docstring) vs EN/DE draft §5 "2 years" | FINDING (doc) / PENDING INPUT | Fix server_default/docstring; policy says 30 d | Shared |
| D14 | Processors list | Better Stack (EU, 3-day logs) receives backend logs incl. clarity.* user_id events (shared/logging.py:190-204; sources list); not in drafts §6; Anthropic not in drafts | PENDING INPUT | Add Better Stack (Better Stack Inc.? — entity/DPA not verified) and Anthropic as independent controller | Suite-wide policy |
| D15 | Body size / unbounded free text | No per-item length cap in organize_thoughts (only edit_board MAX_ITEM_LENGTH=500, board_utils.py:37); BearerAuth body-size guard not ported (server_dupl.py:297-301); backend caps clusters at 10 (requests.py:50) only | FINDING (minor, minimisation/abuse) | Cap item length & payload size | Shared |
| D16 | Old docs vs code | §7 below | FINDING | Update/supersede | — |
| D17 | Live privacy policy comparison | live EN/DE text not available | PENDING INPUT: live privacy policy (EN+DE) | — | — |
| D18 | Drafts mention MindSort? | EN/DE privacy drafts: 0 matches for mindsort/clarity/board/thought except PG sentences (grep counts 2 = PG "dashboard"); "Currently active apps: Priority Guardian" (EN L11, DE L11); no Anthropic/Claude (grep 0). ToS DE Anhang B covers "Clarity" (L231-245) but says ChatGPT-only, "explizit speichern", no priorities/reasons | CONFIRMED (drafts omit MindSort) | Add MindSort section; update ToS Annex B | — |

---
## §1 Inventory (from code)
### clarity_clusters (backend/apps/clarity/db_models.py:67-134; migrations i9d0…, j0e1…, k1f2…, w3x4…)
| Column | Type | Null | Content |
|---|---|---|---|
| id | UUID, gen_random_uuid() | no | row id (L70-75) |
| user_id | UUID FK core_users.id ON DELETE CASCADE, UNIQUE (uq_clarity_clusters_user_id) | no | owner (L78-83, L125) |
| cluster_data | JSONB | no | `{"clusters":[{cluster_name, thought_items[str | {"text", "priority":{rank, reason}|null}], subclusters[{subcluster_name, thought_items, tags, priority}], tags[enum ≤3], priority:{rank, reason}|null}]}` ≤10 clusters (requests.py:50). All names/items are user-authored free text; reason free text (D10); tags ∈ {align, automate, decide, delegate, learn, research, test} (board_utils.py:26-34) |
| content_hash | varchar(64) | yes | SHA-256 of normalised board (board_utils.py:329-387) |
| created_at | timestamptz | no | reset on every upsert (clusters_router.py:217) |
| updated_at | timestamptz | no | last write |
| thoughts_exhausted, correctly_clustered | — | — | DROPPED by w3x4y5z6a7b8:101-102; still accepted & ignored by API (requests.py:17-19) |
No history/snapshot table: single row replace-latest (db_models.py:35-45). No other MindSort table (grep `clarity_` in alembic → only these 4 migrations).
### Identity / OAuth (MindSort-Claude uses the shared AS via /oauth/pg/* proxy, server_dupl.py:713-771)
- core_users (models.py:48-91): id, chatgpt_user_id (null for Claude users — authorize.py path 3), openai_subject (null on Claude), created_at. Note: model nullable=True vs migration f6a7b8c9d0e1:44-51 nullable=False (later migration presumably relaxed — not verified).
- core_consents (models.py:282-348): user_id, app_name ("mindsort"), scope ("clarity.write"), granted_at, revoked_at.
- oauth_authorization_codes (oauth_provider/models.py:39-122): code, user_id, client_id, PKCE challenge, redirect_uri, scope, state, resource, expires_at(10 min), used.
- oauth_access_tokens (L123-215): jti, user_id, client_id, scope, resource, expires_at (1 h), refresh_token_enc (Fernet), refresh_token_hash, refresh_token_expires_at (30 d), revoked, revoked_at.
- oauth_sessions (L244-304): user_id, session_token_hash, session_token_enc, created_at, expires_at (30 d sliding in code).
- core_connections (connection_type='oauth_provider', user_id NULL): DCR client registrations (Claude's directory client) — not personal.
- core_tool_audit_log (models.py:351-419): user_id (no FK), app_name="clarity", action="delete_my_data", result_status, details (counts only, clusters_router.py:307-318).
- Redis: oauth:auth:<id> 10-min authorization context (per PG doc §4; not re-verified).
### Logs
- MindSort-Claude MCP (Render, stdout, ConsoleRenderer, DEBUG on): per request `http.request` {method, path, status_code, client_ip, user_agent, response_time_ms, service, origin}; uvicorn access line with client IP; per tool `tool.dispatch.received` {tool_name, argument_keys} (debug), `tool.dispatch.executing` {tool_name, user_id, correlation_id}, `tool.timing` {tool_name, auth_ms, tool_ms, total_ms, user_id}; persistence events {user_id, cluster_id, status}; plus leak paths L1-L10.
- Backend (Better Stack "Shared Backend" source, EU, 3 d; and Render): clarity.cluster.retrieved/upserted {correlation_id, cluster_id, user_id, cluster_count}, clarity.data.deleted/no_data {user_id, deleted_count}; http.validation_error {path, field_count}; oauth.token.success {jti, user_id, masked client_id, scope}; oauth.token.claims_debug {jti, iss, aud, resource, scope}; oauth.session.created {user_id, expires_at}; oauth.authorize.user_created/found {user_id, identity_source}.
### Processors / recipients
Anthropic (Claude host; receives all tool inputs/outputs — independent controller per PG doc §6), Render (MCP, backend, Postgres, Redis, celery; Frankfurt per get_service for MCP + celery), Better Stack (backend logs, europe region, 3-day retention), IONOS (support email, per PG doc — not verified). No other sink found (grep sentry/datadog/papertrail → none).

## §2 Per tool (Claude surface; handlers shared with ChatGPT; adapter strips assistant_guidance)
| Tool | MCP receives | Forwarded to backend | Stored | Logged (MCP) |
|---|---|---|---|---|
| organize_thoughts | thoughts_exhausted, user_confirmed_no_more_thoughts, clusters[...] | POST /api/clarity/clusters {cluster_data, thoughts_exhausted, correctly_clustered=None, content_hash} + X-User-ID | full board replaced (priorities wiped) | user_id, cluster_id, counts; **L1-L4** |
| start_prioritization_flow | priorities[{name|item_index+parent_name, rank, reason}] | GET then POST board | board with priority {rank, reason} | user_id, priority_count, invalid field keys; **L8-L10** |
| edit_board | operation(s), target_name, parent_name, item_index, rank, new_name, text, tag | GET then POST board | edited board (set_priority stores reason=None, edit_board.py:551,565) | user_id, operation names, count; **L5-L7** |
| load_saved_board | {} | GET | — | user_id, cluster_count, widget meta |
| read_board_before_editing | {} | GET | — | user_id, cluster_count (handle.start is debug) |
| delete_my_data | {} | DELETE /api/clarity/data {confirm:true} | deletes row; audit row | user_id, status/message |
Necessity (1.E/1.G): every field is needed for the board function except (i) `reason` free text where an enum suffices (D10), (ii) thoughts_exhausted/correctly_clustered sent but discarded (D11). No field asks for conversation text (Inc A removed the completion statement, organize_thoughts.py:296-301). PASS with D10/D11.

## §3 Retention controls in code — see R1-R5 above
Grep commands run: `grep -rn "DELETE FROM core_users\|DELETE FROM clarity_clusters\|delete(ClarityCluster\|delete(CoreUser"`; `grep -n beat_schedule/crontab backend/core/celery_app.py`; `grep -rn "CoreConsent(" / revoked_at`; `grep -rn configure_logging`. Summary: inactivity cleanup exists (6 months, account age, consent-blocked) — does not effectively cover clarity_clusters and is not running; delete_my_data deletes the whole board (no history exists); no account-deletion code for MindSort; PG offboarding excludes MindSort by design.

## §4 Draft retention rows (CSV, code-based)
```
Data Category,Table / Storage,Retention Period,Purpose,Deletion Trigger,Notes
MindSort AI board (clusters, thought items, tags, up to 3 priorities with reason),clarity_clusters (one row per user; cluster_data JSONB + content_hash),"Until the user deletes it (delete_my_data) or the account is deleted. NO automatic time limit in effect: 6-month cleanup keys on account creation date and is blocked by an active consent; scheduled jobs currently not executing (see audit C, D2/D3)",Store and redisplay the user's board across conversations,"delete_my_data (immediate, whole row); FK CASCADE on core_users deletion; replace on each save (no history)","User-authored free text; Art. 9 data cannot be excluded technically. CONTROL GAP: no last-activity retention; orphaned boards after Claude re-authorization are unreachable"
MindSort deletion audit record,core_tool_audit_log (app_name=clarity),90 days (intended),Proof of erasure,cleanup_expired_audit_logs,"Counts only, user_id UUID. CONTROL GAP: job not registered/consumed in production"
MindSort consent,core_consents (app_name=mindsort),Persistent until revoked,Document consent,"No MindSort revocation path in code; PG offboarding excludes it","Blocks inactivity cleanup"
MindSort sign-in tokens (Claude/ChatGPT),oauth_access_tokens / oauth_authorization_codes (scope clarity.write),"Access 1 h; refresh 30 d; codes 10 min; rows deleted by cleanup jobs after expiry",Authenticate tool calls,"Expiry + cleanup job; not deleted by delete_my_data","CONTROL GAP: cleanup jobs not running → expired rows persist"
Browser session (cross-app),oauth_sessions,30 days sliding (code),Cross-app sign-in continuity,Expiry + weekly cleanup,"DB default/docstring still 730 d; cleanup not running"
MindSort-Claude MCP server logs,Render log stream (stdout),"~14 days observed (Render plan retention; not documented)",Operations/debugging,Render rotation,"Contain user_id, client IP, user agent, tool names; code paths can emit board text (D4). DEBUG enabled. Not shipped to Better Stack"
Backend logs (incl. MindSort persistence events),Render + Better Stack (source 'Priority-Guard-Suite-Shared Backend', EU),"Better Stack 3 days; Render ~14 days (not verified for backend)",Operations,Provider rotation,"user_id, cluster_id, counts; no board content"
Database backups,Render managed Postgres,7 days (per docs; not verified in Render config),Disaster recovery,Provider expiry,"Deleted boards persist in backups up to 7 d"
```

## §5 Outline — doc/legal/mindsort_data_retention_and_permission_surface.md (do not create)
Header (version, status "verified against <hash>", related ADR_006/007/008, runbook) · Governing principles (purpose: organise thoughts + prioritise; minimisation; storage limitation; cross-app scope) · 1 Platforms (ChatGPT server mcp_server/clarity, Claude server mcp_server/mindsort_claude; shared handlers; Claude adapter forwards no guidance) · 2 External access: none (no Google; text only) · 3 Storage inventory: clarity_clusters columns (§1), shared tables MindSort uses (core_users, core_consents app_name=mindsort, oauth_* scope clarity.write, oauth_sessions, core_tool_audit_log app_name=clarity), computed-never-stored (sum_thought_items, projections), columns removed 2026-03-03 · 4 Non-SQL state (Redis auth ctx; no Celery task touches MindSort; logs) · 5 Deletion: delete_my_data (board only, single tx + audit), what it keeps, account deletion status (none; Operation B), inactivity cleanup reality (D2/D3), orphan boards (R5) · 6 Processors/controllers (Anthropic independent controller; OpenAI processor; Render; Better Stack; IONOS) · 7 Access after deletion (60m30s token validity, ADR_006) · 8 Identity (Claude: no platform id; session cookie cross-app; new CoreUser on re-auth) · 9 Data subject rights (in-app delete/rectify via edit_board, view via load_saved_board; export by email with identification limit) · 10 Logging inventory (events + fields; IP; DEBUG; leak paths & status) · 11 Status vs shared strategy (table, honest ✅/✗ incl. jobs not running) · 12 ROPA extension (activity, categories: free-text thoughts, priority criterion; special categories risk; lawful basis; transfers EU→US via Anthropic/OpenAI) · 13 Free-text fields (all board text; no Art. 9 filter) · What Claude Code must know (never delete core_users in app-scoped deletion; filter by app/scope; clarity_clusters single row; shared handlers affect ChatGPT).

## §6 Privacy-policy gap list (PENDING INPUT: live privacy policy EN+DE; drafts used for comparison only)
Drafts confirmed to omit MindSort entirely (EN/DE L11 "Currently active apps: Priority Guardian"; grep mindsort/clarity/Claude/Anthropic = 0).
| Gap | Proposed EN | Proposed DE |
|---|---|---|
| G1 What is collected | "MindSort AI stores one board per account: the cluster and subcluster names, thought items, tags you or the assistant assign, and up to three priorities, each with the criterion you chose (blocker, goal-aligned or relief). Saving a new board replaces the previous one; we keep no history. A technical checksum of the board is stored with it." | "MindSort AI speichert ein Board pro Konto: Cluster- und Subclusternamen, Gedankenelemente, zugewiesene Tags sowie bis zu drei Prioritäten mit dem von Ihnen gewählten Kriterium (Blocker, zielbezogen oder Entlastung). Ein neues Board ersetzt das vorherige; es gibt keinen Verlauf. Zusammen mit dem Board wird eine technische Prüfsumme gespeichert." |
| G2 Purpose | "…solely to display your board again in later conversations and to let you edit or prioritise it." | "…ausschließlich, um Ihr Board in späteren Unterhaltungen wieder anzuzeigen und es bearbeiten oder priorisieren zu können." |
| G3 Legal basis | "Consent (Art. 6(1)(a) GDPR), given when you connect MindSort AI; you can withdraw it by deleting your board or disconnecting." (confirm basis with advisor) | "Einwilligung (Art. 6 Abs. 1 lit. a DSGVO), erteilt beim Verbinden von MindSort AI; Widerruf durch Löschen des Boards oder Trennen der App." |
| G4 Free text / special categories | "Your board contains text you write. Please do not enter health or other sensitive data; we cannot technically prevent it." | "Ihr Board enthält von Ihnen verfasste Texte. Bitte geben Sie keine Gesundheits- oder anderen sensiblen Daten ein; technisch können wir dies nicht verhindern." |
| G5 Retention | Only after D2/D3 fixed: "Your board is kept until you delete it, or automatically deleted after [6] months without use." Until then the true statement is: "kept until you delete it." | "Ihr Board wird gespeichert, bis Sie es löschen, oder nach [6] Monaten ohne Nutzung automatisch gelöscht." (nur nach Fix) |
| G6 Deletion routes | "Ask the assistant to delete your MindSort AI board (tool delete_my_data). This deletes the board immediately and permanently; backups expire within 7 days. It does not delete your sign-in record. For anything else, write to <one address>." — address must be unified (D9) and must not promise an account deletion that is not implemented | "Bitten Sie den Assistenten, Ihr MindSort-AI-Board zu löschen (Tool delete_my_data). Das Board wird sofort und endgültig gelöscht; Sicherungen laufen innerhalb von 7 Tagen ab. Ihr Anmeldedatensatz bleibt bestehen. Für weitere Anliegen schreiben Sie an <Adresse>." |
| G7 Re-connect limitation (Claude) | "If you disconnect and reconnect MindSort AI in Claude from another browser or after 30 days, we cannot link you to your previous board; it remains stored until [retention rule]." | "Wenn Sie MindSort AI in Claude aus einem anderen Browser oder nach 30 Tagen neu verbinden, können wir Sie nicht Ihrem früheren Board zuordnen; es bleibt bis [Regel] gespeichert." |
| G8 Processors/recipients | Add Anthropic (Claude, independent controller), Better Stack (log management, EU region), keep Render (Frankfurt), OpenAI, IONOS | entsprechend |
| G9 Logs & IP | Either remove IP logging or: "Our servers record technical request data (IP address, browser user agent, internal user ID, time) for security and operation; kept up to [14] days." Current draft §2.4 says no IP collected — false for MCP logs | "Unsere Server protokollieren technische Anfragedaten (IP-Adresse, User-Agent, interne Nutzer-ID, Zeitpunkt) für Sicherheit und Betrieb; Speicherung bis zu [14] Tage." |
| G10 International transfers | "Board content is sent to Anthropic (USA) when you use MindSort AI in Claude, under Anthropic's own terms with you." | "Board-Inhalte werden an Anthropic (USA) übermittelt, wenn Sie MindSort AI in Claude nutzen, auf Grundlage der Bedingungen zwischen Ihnen und Anthropic." |
| G11 Session/cookie | Draft says 2 years (§5) → 30 days sliding; disclose cross-app linking | "30 Tage gleitend; verknüpft Ihre Anmeldung über Apps der Suite im selben Browser." |
| G12 Inactivity clause | Draft §5 "anonymized or permanently deleted ... runs monthly" — not true in production (D3) and never anonymises (code only deletes) | — |

## §7 Contradictions: old docs vs code
1. CSV:2 chatgpt_user_id "Stored as UUID only" — String(64), nullable, null for Claude (models.py:68-74, authorize.py path 3).
2. CSV:3 & arch doc §3.1 "Identify ChatGPT user" — Claude users exist; openai_subject column omitted in arch doc.
3. CSV:12 audit log "Contains no PII" — contains user_id UUID (pseudonymous personal data); "Rolling delete" not executing (D3).
4. CSV / arch §7 / drafts §5 "6-month inactivity ... anonymized or deleted, runs monthly" — code only deletes, keyed on created_at, consent-blocked; production worker doesn't run it.
5. CSV:13 "Token audit log 30 days" — no separate token audit; token rows deleted only after both expiries by a job that isn't running.
6. CSV — no clarity_clusters, no logs rows.
7. Arch doc §15.1 "All logs contain only request IDs and non-identifying metadata" — logs contain user_id, client IP, user agent, and code paths can emit board text (D4-D6).
8. Arch doc §3.1 core_tool_audit_log fields `tool_name` — actual column is `action` (models.py:390-394).
9. Arch doc §7 "Authorization codes 10 minutes, auto-deleted" — cleanup job not running.
10. PG doc §11 "6-month inactivity cleanup ✅", "90-day audit ... swept" — contradicted by production worker banner (D3). (PG doc is the pattern; flag to its owner.)
11. ToS DE Anhang B: "Clarity", "Alle Eingaben über ChatGPT", "Wenn Sie ein Board explizit speichern" — code auto-persists on organize_thoughts/edit_board/start_prioritization_flow (organize_thoughts.py:7-8, 517-532) and serves Claude; board also holds priorities + reasons (not listed).
12. db_models/clusters_router docstrings "save_board tool", "Simpler retention (no cleanup needed)" (db_models.py:33-45) — save_board no longer a tool on Claude (not verified for ChatGPT); "no cleanup needed" is the root of D1/D2.
13. Migration i9d0e1f2g3h4 docstring "append-only" (L9) superseded by single-row model (j0e1f2g3h4i5).
14. oauth_sessions: model default/docstring 730 d vs code 30 d (D13).

## (d) Not verified
- Render log retention period for the plan (observed earliest line 2026-12-07); whether any Render log stream forwards MindSort-Claude logs to a third party.
- BETTER_STACK_SOURCE_TOKEN presence on backend (env vars not read to avoid secrets); Better Stack legal entity/DPA.
- Postgres backup retention (7 d is from docs only); Render region of backend and Postgres (only MCP + celery checked: frankfurt).
- Redis `focused` queue backlog; whether monthly retention jobs ever ran before 2026-12-07 (outside log window).
- Leak-path counts for the ChatGPT MindSort service and for windows before 2026-12-07.
- Whether `logger.exception` tracebacks include locals (depends on installed rich/better-exceptions with structlog defaults).
- Whether a later migration made core_users.chatgpt_user_id nullable (model says nullable; f6a7 says NOT NULL).
- Live privacy policy EN+DE — PENDING INPUT for all §6 items.
