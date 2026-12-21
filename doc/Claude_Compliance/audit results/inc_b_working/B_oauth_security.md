# Inc B Phase 1 — Auditor B: OAuth / transport / security (read-only)
Date 2026-12-21. Branch inc-b-mindsort-claude, working tree (no commits, no edits, no pytest).
All prod probes unauthenticated, single requests, no credentials, no DCR, no login.

## (a) Files read

**In full:** mcp_server/mindsort_claude/{server_dupl.py, mcp_auth_dupl.py, discovery_dupl.py, config.py};
mcp_server/clarity/{mcp_auth.py, discovery.py, config.py, request_context.py, http_client.py};
backend/core/oauth_provider/{__init__, authorize, consent_ui, cookies, discovery, mindsort_discovery, jwks,
register_client, revoke, token_endpoint, models, exceptions}.py, services/{authorization,client,consent,jwks,
revoke,session,token}_service.py, validators/{client_metadata,pkce,token_validators}.py, jwt/{jwt_signer,utils}.py;
backend/core/routers/oauth_provider_router.py, backend/core/rate_limit.py, backend/core/middleware.py, backend/main.py;
doc/ADR/ADR_003, ADR_005, ADR_006; sources_raw/2026-12-21/authentication.raw.md, testing.raw.md;
doc/pg_doc/INVESTIGATION_PG_CLAUDE_MCP_400_2026-12-17.md; canonical doc lines 1–420 (header, §1–§7 incl. every A-row).

**NOT read in full (honest list):** canonical doc lines 421–633 (§8–§13; grep only for transport/Origin/CORS/3F rows);
submission.raw.md (grep only — auth/https/test lines); lazy-authentication.raw.md and software-directory-policy.raw.md
(grep only — 401/403 rows, §3F/§5D/§5F/§5G); handlers/tools_dupl.py (lines 50–115 only), tools_list_dupl.py
(245–300 only), resources_dupl.py (105–185 only); backend/core/config.py (40–180 only); backend/core/dependencies.py
and clarity/persistence.py (grep only); backend/templates/oauth_consent_mindsort_en.html (grep only);
mcp SDK 1.12.4 streamable_http.py (relevant functions only).

## Key live facts (2026-12-21)
- PRM (both /.well-known/oauth-protected-resource and /…/mcp): `{"resource":"https://mindsort-mcp.priority-guard.com/mcp","authorization_servers":["https://www.priority-guard.com"],"scopes_supported":["clarity.write"]}` 200.
- Root AS metadata https://www.priority-guard.com/.well-known/oauth-authorization-server 200: issuer https://www.priority-guard.com, endpoints **/oauth/pg/** {authorize,token,jwks,register}, scopes_supported ["pg.access","clarity.write"], code_challenge_methods_supported ["S256"], token_endpoint_auth_methods_supported ["none"]. No revocation_endpoint, no client_id_metadata_document_supported, no offline_access.
- **Correction to briefing:** MindSort-Claude does NOT use https://www.priority-guard.com/oauth/mindsort. That is ADR_005 Shape #2 (MindSort-OpenAI). MindSort-Claude is Shape #3: root issuer → /oauth/pg/* (ADR_005:27). /oauth/mindsort/.well-known/oauth-authorization-server exists (200) but is not in the Claude chain.
- `curl -X POST https://mindsort-mcp.priority-guard.com/mcp` (no token) → **401**, `www-authenticate: Bearer resource_metadata="https://mindsort-mcp.priority-guard.com/.well-known/oauth-protected-resource/mcp", scope="clarity.write"`, body `{"error":"unauthorized",...}`. Same for GET and DELETE /mcp (401), bogus bearer (401 invalid_token), Basic auth (401 invalid format).
- POST /mcp with `Origin: https://evil.example` → **403** `{"error":"forbidden","error_description":"Origin not allowed"}`; with `Origin: https://claude.ai` → 401 (passes Origin gate).
- OPTIONS /mcp preflight `Origin: https://evil.example` → 400 "Disallowed CORS origin". Preflight `Origin: https://claude.ai` + `Access-Control-Request-Headers: authorization,content-type,mcp-protocol-version` → **400 "Disallowed CORS headers"** (allow-headers: Accept, Accept-Language, Authorization, Content-Language, Content-Type, X-Correlation-ID).
- HEAD /mcp → 200, `access-control-allow-origin: *`.
- http://mindsort-mcp…/mcp → 301 to https. TLS 1.1 refused. TLS 1.3.
- TLS: mindsort-mcp.priority-guard.com issuer `C=US, O=Google Trust Services, CN=WE1`, notAfter **Jan 22 13:50:58 2027 GMT** (32 days), verify 0. www.priority-guard.com issuer GTS WE1, notAfter Feb 11 2027, verify 0. Both fronted by Cloudflare (`server: cloudflare`), origin Render uvicorn.
- Latency (single sample): AS metadata 0.14 s, JWKS 0.08 s, PRM 0.13 s.
- authentication.raw.md 2026-12-21 sha1 c6b29449… == 2026-12-17 copy (byte-identical, confirmed).

## (b) Findings

| ID | Requirement | Evidence | Verdict | Proposed fix (describe only) | ADR_005 decision pt | ChatGPT impact |
|---|---|---|---|---|---|---|
| O1 | A1/A2 PKCE S256 | authorize.py:549-582 requires code_challenge + method, `validate_code_challenge_method` = `method == "S256"` (pkce.py:40-52); verify_pkce SHA256+compare_digest (pkce.py:30-37); token requires code_verifier (token_validators.py:61-62); metadata advertises S256 (live). | PASS | Minor hardening: verifier length 43–128/charset (RFC 7636 §4.1) not checked. | no | Shared AS — any change affects both |
| O2 | A3/A22 401 + WWW-Authenticate resource_metadata, 401 not 200 | server_dupl.py:311-402 (BearerAuthMiddleware validates JWT at HTTP layer), :514-517 header value; live 401 above. | PASS | — | no | none (Claude-only file) |
| O3 | A22 403 insufficient_scope | Middleware validates signature/iss/aud only, **not scope** (server_dupl.py:355-363). Scope enforced at dispatch, answering **200 + isError** with OpenAI-shaped `_meta` (tools_dupl.py:96-109; mcp_auth.py:517-535 builds `resource_metadata=…/.well-known/oauth-protected-resource` without /mcp). tools/list and resources/read never check scope. Reachable only by a token with aud=mindsort resource but without clarity.write (aud is client-controlled per ADR_006:29,142; e.g. a pg.access client sending resource=mindsort URL). | FINDING (low) | In middleware, after validate_jwt, require clarity.write and else return 403 `WWW-Authenticate: Bearer error="insufficient_scope", scope="clarity.write", resource_metadata=…` (lazy-authentication.raw.md:161,241-253). | no (RS-side, Claude-only) — but auth surface → owner decision | none if kept in _dupl middleware |
| O4 | A4 resource exact | live PRM resource = https://mindsort-mcp.priority-guard.com/mcp; config.py:292-295; audience boot guard config.py:331-381. | PASS (assuming listing URL is exactly that — NOT VERIFIED against portal) | — | — | — |
| O5 | A5/A6 authorization_servers first entry = issuer; AS metadata at /.well-known | live PRM + root AS metadata; discovery_dupl.py:75-81; backend discovery.py:27-45. | PASS | — | locked | — |
| O6 | A8/A9 callbacks | config.py:62-63 (claude.ai + claude.com callbacks); loopback any port for localhost/127.0.0.1 path /callback (client_metadata.py:32-39,88-119); authorize exact-matches the client's own registered URI (authorize.py:528-539). | PASS | — | no | — |
| O7 | **A18** consent screen must display redirect URI hostname (MCP spec "requires"; Dec bytes line 233) | authorize.py:788-797 passes only auth_context_id, client_name (hardcoded "MindSort AI", :752), scopes; template grep shows only `{{ client_name }}` (oauth_consent_mindsort_en.html:7,229). No loopback warning. | **FINDING** (SPEC level, not a directory gate per canonical taxonomy) | Pass redirect host to the template and render it; add warning when redirect is loopback. | **yes** (AS consent surface is shared/locked; owner decision) | Consent templates/authorize are shared with MindSort-OpenAI & PG apps |
| O8 | A10 invalid_grant on dead refresh | token_service.py:341-350 → ("invalid_grant",…); token_endpoint.py:260-282 → 400. | PASS | — | no | shared |
| O9 | A11 rotate refresh (public client) | token_service.py:352-412 revokes old row, returns new refresh in same response; `revoked == False` in WHERE (:333-336). No reuse-detection/family revocation. | PASS | Optional: revoke grant family on reuse of rotated token. | no | shared |
| O10 | A12/A13 content types | token Form(...) (token_endpoint.py:62-68; python-multipart 0.0.20 locked); register JSON pydantic body (register_client.py:28-33). | PASS | — | no | — |
| O11 | A14 latency 10 s / 30 s | single samples 0.08–0.14 s; mcp proxy client timeout 30 s (server_dupl.py:646) is off-chain. Token/register latency not measured (no creds/DCR allowed). | NOT VERIFIED (token/register) | — | — | — |
| O12 | A15/A16 no client_credentials; no token in URL | validate_grant_types/validate_grant_type (client_metadata.py:224-231, token_validators.py:30-32); bearer only from header (mcp_auth.py:203-231). | PASS | — | — | — |
| O13 | A17/A24 CIMD vs DCR | AS advertises no `client_id_metadata_document_supported` → Claude falls back to DCR (Dec 29,103). DCR mints a new client per fresh connection (client_service.py:83). | PASS (A17 N/A); A24 RECOMMENDED not followed | Consider CIMD or anthropic-held creds before directory traffic. | **yes** (AS metadata) | shared AS |
| O14 | DCR default scope via /oauth/pg/register | register_client.py:42-46,169-171: omitted scope → pg.access; authorize rejects non-subset (authorize.py:656-672). MindSort-Claude works only if Claude's DCR body carries scope=clarity.write (also noted in inc_claude_auth_loopback_audience_revocation.md:734). | NOT VERIFIED (works in prod per ADR_006 table, 57 rows) — fragility | Evidence from prod DCR logs (`oauth.register.scopes_requested`). | **yes** | shared |
| O15 | A19 clientInfo not used for authz | grep `clientInfo|client_info` in mindsort_claude: no hits. | PASS | — | — | — |
| O16 | A23 scope in 401 | scope="clarity.write" live. | PASS | — | — | — |
| O17 | Token validation | mcp_auth.py:263-320: kid required, alg pinned `["RS256"]`, iss, aud list `[MCP_RESOURCE_URL, MCP_SERVER_URL, CLARITY_AUDIENCE]`, exp/nbf/iat verified, require exp/iss/aud/sub/scope/jti, leeway 30 s. Extra accepted audience MCP_SERVER_URL (origin, no /mcp). | PASS (note) | Remove MCP_SERVER_URL from valid audiences (ADR_006 §11 steps 2–3; shared module → blocked by OpenAI side). | no | shared clarity/mcp_auth.py serves MindSort-OpenAI |
| O18 | JWKS unknown-kid refetch | mcp_auth.py:274-284: any token with unknown kid forces a JWKS refetch (no cooldown); unauthenticated caller can cause one backend JWKS GET per request (serialized by lock). | FINDING (low, DoS amplification) | Cooldown/min interval on forced refetch. | no | shared module |
| O19 | Origin validation (MCP transport MUST) | server_dupl.py:119-165; live 403 on foreign Origin, absent Origin allowed. Allowed set = CLARITY_CLAUDE_CORS_ALLOWED_ORIGINS (value only partly verified: claude.ai accepted). testing.raw.md:77 warns over-strict Origin breaks Anthropic. | PASS | Confirm env list contains every Claude origin that may send Origin (not verified). | no | none |
| O20 | CORS | server_dupl.py:818-824 allow_headers lack `mcp-protocol-version`, `mcp-session-id`; no expose_headers; DELETE not in allow_methods. Live preflight from claude.ai with mcp-protocol-version → 400. HEAD returns ACAO `*` (server_dupl.py:199,215). | FINDING (low; only matters if a browser calls /mcp directly — UNVERIFIED-FOR-CLAUDE per code comment :801) | Add MCP headers to allow/expose, or drop CORS if confirmed unused. | no | none |
| O21 | P5D OAuth 2.0 + recognized CA | GTS WE1 certs on both hosts, chain verifies, TLS1.3, http→301. mindsort-mcp cert expires 2027-01-22 (32 days). | PASS (watch expiry; Cloudflare-managed renewal assumed, NOT VERIFIED) | — | no | — |
| O22 | P5F Streamable HTTP; stateless | FastMCP(streamable_http_path="/mcp", stateless_http=True) server_dupl.py:565. SDK 1.12.4: DELETE without session → 405 (streamable_http.py:600-607); GET requires Accept text/event-stream (:520-528). Cannot observe GET/DELETE behind auth unauthenticated (401 first). | PASS | — | no | — |
| O23 | MCP-Protocol-Version 400 | poetry.lock:1228-1229 mcp **1.12.4**; .venv mcp/shared/version.py SUPPORTED = 2024-11-05, 2025-03-26, 2025-06-18 (types.py:26); SDK rejects others with 400 on non-initialize requests (streamable_http.py:673,706-726). Claude's docs link spec 2025-11-25 (authentication.raw.md:51,64,177). BearerAuth runs before the SDK → unauthenticated repro impossible (probe with `MCP-Protocol-Version: 2025-11-25` + bogus bearer → 401). | FINDING (shared with PG-Claude; root-cause per INVESTIGATION doc, header value still not logged) | Upgrade mcp (shared poetry.lock, all services) after logging the header for a day. | no | **yes — poetry.lock shared by MindSort-OpenAI/PG-OpenAI/backend** |
| O24 | CLARITY_CLAUDE_INTERNAL_API_SECRET unused | Read at mindsort_claude/config.py:269-272 into `INTERNAL_API_SECRET`; repo grep: no importer of mindsort_claude.config.INTERNAL_API_SECRET; only hits are docs, tests (test_audience_boot_guard.py:58, test_discovery.py:388,607), OPERATIONS_PREDEPLOY.md:518. Persistence uses clarity/config.py:217-220 `INTERNAL_API_SECRET` (env `INTERNAL_API_SECRET`) via persistence.py:24,60-61,148-149,229-230. | FINDING (dead config; docs mislead: config.py:17 and OPERATIONS_PREDEPLOY.md:518 say it "MUST be set") | Remove it (and doc rows) or wire persistence to it — owner decision. | no | if persistence is rewired, clarity/config is shared → yes |
| O25 | Two backend URL vars | `CLARITY_CLAUDE_BACKEND_URL` → mindsort_claude BACKEND_URL (config.py:258-261): used only by mcp-host OAuth proxy routes /oauth/{jwks,authorize,token,register} (server_dupl.py:657,716,744, hardcoded /oauth/pg/*) + startup log; guarded https/non-localhost (config.py:471-492). `CLARITY_BACKEND_URL` → clarity BACKEND_URL (clarity/config.py:196-209): used by persistence (persistence.py:77,156,239); guard rejects only "localhost" — no https/host check. Mismatch: wrong CLARITY_BACKEND_URL (non-localhost) → every save/load fails silently at runtime (persistence returns None / {"status":"error"}); wrong CLARITY_CLAUDE_BACKEND_URL → only the off-chain proxy routes break (Claude's discovery points to www directly) — silent, no user impact. | FINDING | Single var, or boot guard asserting both equal/https. | no | clarity/config.py is shared |
| O26 | Persistence secret: no boot guard | clarity/config.py:217-220 default "" with no prod guard; backend requires the header in prod (backend/core/dependencies.py:35-39; config.py validator). Empty/mismatched secret → 401/403 → persistence logs and returns None/error (persistence.py:98-101,182-185). PG configs guard this (priority_guardian_claude/config.py:232-236). | FINDING | Fail boot in prod if INTERNAL_API_SECRET empty (Claude-side, or in shared config). | no | shared config → yes if put there |
| O27 | Hidden env coupling | mindsort_claude imports clarity.mcp_auth → clarity.config at import (mcp_auth_dupl.py:61; mcp_auth.py:31-42). clarity/config prod guards therefore require on the **MindSort-Claude** service: CLARITY_JWKS_URL == …/oauth/mindsort/jwks (:122-130), CLARITY_OAUTH_ISSUER_URL == …/oauth/mindsort (:270-277), CORS_ALLOWED_ORIGINS set (:336-342) — values then unused (rebound) except as boot gates; it also logs `clarity.config.oauth_resolved` with OpenAI values (:360-367). | FINDING (operational/clarity) | Document or decouple. | no | shared |
| O28 | Rate limiting | Backend: authorize 500/min/IP (authorize.py:470-476), consent 100/min/IP (consent_ui.py:106-112), token 30/min client+IP, register 30/min/IP, revoke 10/min (rate_limit.py:138-213). IP from **first** X-Forwarded-For entry (rate_limit.py:113-117) — client-supplied behind Cloudflare/Render append semantics → per-IP limits likely bypassable (exploit NOT VERIFIED). Fail-open when Redis unavailable (:59-65,71-74). **/mcp has no rate limit at all**, and no body-size limit (server_dupl.py:297-301). | FINDING (medium for XFF; low for /mcp) | Use CF-Connecting-IP / right-most trusted hop; add per-sub or per-IP limit + body cap on /mcp. | AS part: **yes** | AS shared |
| O29 | Off-chain OAuth proxy on MCP host | server_dupl.py:636-771: /oauth/{jwks,authorize,token,register} live on mindsort-mcp host (GET /oauth/jwks → 200) forwarding all client headers (incl. X-Forwarded-For) to backend /oauth/pg/*; not referenced by discovery (Shape #3). register proxy logs response hex (:753-765); on parse failure logs 120 bytes ≈ client_id + ~41 chars of client_secret. | FINDING (low; dead surface + partial secret logging) | Remove proxy routes or stop forwarding XFF; drop body_hex logging. | **yes** (ADR_005 lists the server's OAuth surface; owner decides) | none |
| O30 | Secrets handling | No hardcoded keys/secrets (grep of mindsort_claude, clarity, backend/core; no .env/.pem tracked). Tokens never logged (mcp_auth.py header docstring; middleware logs no auth header). Backend logs `code_prefix=authorization_code[:8]` and `success_url[:80]` ≈ first ~31 chars of the auth code (consent_ui.py:266-286). Code is single-use, PKCE-bound, 10 min. | PASS with low note | Stop logging code fragments. | **yes** (AS) | shared |
| O31 | Revocation | /oauth/{pg,mindsort}/revoke exist (revoke.py:28-92); not advertised in AS metadata; RS stateless by design (ADR_006). Dec auth doc has no revocation requirement. | N/A (not a Claude requirement) | — | — | — |
| O32 | Dependencies (poetry.lock) | mcp 1.12.4; pyjwt 2.10.1 (post-CVE-2024-53861 fix); cryptography 43.0.3; **starlette 0.36.3**; fastapi 0.109.2 (pins starlette <0.37); httpx 0.27.2; uvicorn 0.27.1; h11 0.16.0; python-jose 3.5.0; python-multipart 0.0.20; jinja2 3.1.6. Known CVEs I am confident of: **starlette CVE-2024-47874** (multipart form DoS, fixed 0.40.0) — relevant to backend Form endpoints (/token, /consent); starlette CVE-2025-54121 (fixed 0.47.2). Likely but not verified: cryptography CVE-2024-12797 (bundled OpenSSL, fixed 44.0.1; low relevance); mcp CVE-2025-66416 (DNS-rebinding protection default off, fixed 1.23.0; mitigated by auth + Origin gate). | FINDING (starlette) / NOT VERIFIED (others) | Upgrade fastapi+starlette (and mcp) together; shared lock. | no | **yes — shared lock, all services** |
| O33 | P3F domain ownership | Outbound/connected: mindsort-mcp.priority-guard.com (RS), www.priority-guard.com (AS, JWKS via CLARITY_CLAUDE_JWKS_URL, persistence via CLARITY_BACKEND_URL, proxy via CLARITY_CLAUDE_BACKEND_URL). Widget csp connectDomains [] and resourceDomains ["https://assets.claude.ai"] (resources_dupl.py:116-121,142-145,176-179) — Anthropic's host-font domain, not ours. Cloudflare + Render as infra. No other hosts in mindsort_claude/*.py (URL grep: only localhost dev defaults, claude.ai, priority-guard.com, example strings). | PASS (own domains); assets.claude.ai = host-provided, NOT VERIFIED whether reviewers treat it as needing ownership | — | no | — |

## (c) Canonical A-row re-verification against 2026-12-21 bytes
(Canonical rows cite **August** line numbers; all line numbers below are Dec-21 authentication.raw.md unless stated.)

| Row | Canonical cite | Dec-21 bytes confirm? |
|---|---|---|
| A1 | auth raw 55 | **yes** — line 177: "Claude includes a PKCE code_challenge with code_challenge_method=S256 on every authorization request… must support S256 PKCE" |
| A2 | raw 55 | **yes** — 177: "…also requires it to advertise \"code_challenge_methods_supported\": [\"S256\"]" |
| A3 | raw 63, 70 | **yes** — 27, 189, 201: "The 401 status is required, because Claude doesn't honor a WWW-Authenticate header on a 200". Note new 203: fallback probing of /.well-known/oauth-protected-resource/<path> |
| A4 | raw 76 | **yes** — 190: "resource field must equal the URL as the user enters it in Claude, including any path component" |
| A5 | raw 77 | **yes** — 28, 191: "If you list more than one, Claude uses the first entry and doesn't fall back" |
| A6 | raw 78 | **yes** — 192 (RFC 8414 or OIDC Discovery at /.well-known/) |
| A7 | raw 78, 141 | **changed** — 192 says "reachable from Anthropic's published egress range" (link only); the CIDR `160.79.104.0/21` is **not in the Dec bytes** |
| A8 | raw 92-96 | **yes** — 219-223 `https://claude.ai/api/mcp/auth_callback` (claude.com callback not mentioned in Dec bytes; harmless extra allowlist entry) |
| A9 | raw 104 | **yes** — 225-231: "match both with the port component ignored" |
| A10 | raw 112 | **yes** — 243 "invalid_grant, not invalid_request or a custom code" |
| A11 | raw 113 | **yes** — 244 "rotate or sender-constrain… If you rotate, return the new refresh token in the same response" |
| A12/A13 | raw 115 | **yes** — 246 |
| A14 | raw 135, 137 | **yes** — 250, 252 (10 s / 30 s refresh; don't buffer) |
| A15 | raw 30 | **yes** — 32, 112 |
| A16 | raw 26 | **changed** — no "not recommended" wording; 64 now an imperative for static credentials: "Never accept it in the URL… MCP authorization specification prohibits access tokens in the query string" |
| A17 | raw 50 | **yes** — 29, 103 (both values; otherwise DCR). Adds private_key_jwt `/confidential_client` variant |
| A18 | raw 106 | **yes** — 233: "display the redirect URI's hostname clearly. The MCP authorization spec requires this and recommends an extra warning… loopback" |
| A19 | testing raw 35 | **yes** — testing.raw.md:66 |
| A20 | raw 81 | **yes** — 207 |
| A21 | raw 41 | **changed** — 132-135: new client ID "waits for a reviewer"; switching sign-in method → email **directory@anthropic.com** (not mcp-review@) |
| A22 | lazy-auth 43,123 | not in authentication.raw.md; lazy-authentication.raw.md:161 confirms (200+isError no prompt; 403 only with insufficient_scope). Line numbers changed |
| A23 | raw 57 | **changed** — 179: Claude appends offline_access **only "when your authorization server metadata lists it in scopes_supported"** (row says always) |
| A24 | raw 53 | **yes** — 108 |

New Dec content without a row: 241 (refresh reactively on 401 and proactively ≤5 min before expiry); 119 (Claude Code uses its own CIMD + loopback, not Anthropic-held client); 31 latency summary; 74 URL-pattern host lowercasing (N/A).
Policy rows (software-directory-policy.raw.md, Dec-21): §3F line 51 (confirms P3F incl. plugin exception); §5D line 87 (confirms P5D); §5F line 91 (confirms P5F); §5G line 93 (local servers only → N/A for remote).

## (d) Not verified, and why
- Actual MCP-Protocol-Version Claude sends to MindSort-Claude, and whether MindSort-Claude shows the same 400s (auth precedes the SDK check; logs are another auditor's scope).
- Token/register endpoint latency; DCR request body (scope) Claude sends — requires DCR/login (forbidden).
- Exact value of CLARITY_CLAUDE_CORS_ALLOWED_ORIGINS and other Render env (no env access; not printed).
- Whether X-Forwarded-For spoofing actually bypasses backend rate limits (would need load/log observation).
- Cloudflare WAF behaviour toward Anthropic egress (A7); cert auto-renewal.
- Runtime Python on Render (local .venv is 3.13).
- CVE list beyond the starlette items above (no advisory DB queried).
- Whether the portal listing URL equals https://mindsort-mcp.priority-guard.com/mcp exactly (A4).
