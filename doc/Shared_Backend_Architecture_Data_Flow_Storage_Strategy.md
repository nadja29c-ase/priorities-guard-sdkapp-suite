# **Priority Guardian Shared Backend — Data Flow & Storage Strategy** 

---

## **🧭 1\. Purpose**

This document defines the **minimum viable shared backend** for the *Priority Guardian* ecosystem.

It supports multiple SDK apps over time (**Focused sdk app is here used as example**) while keeping the data model **lean, compliant, and easy to evolve**.

The system follows a *privacy-first* and *incremental* design philosophy:

**Only collect and store what is necessary for function, user consent, and debugging.**

---

## **✅ Finalized Architecture Decisions** 

## **🧩 2\. Architecture Layers**

Priority Guardian consists of six clearly separated layers:

| \# | Layer | Description |
| ----- | ----- | ----- |
| 1 | **AI Runtime (ChatGPT)** | Hosts user interaction and invokes tools defined by each SDK app's manifest |
| 2 | **Manifest (per SDK app)** | Declares the tools, parameters, and permissions for each SDK app |
| 3 | **MCP Server (per SDK app)** | **MCP Server (Standalone Process)** Runs on its own port (e.g., 8001). Receives tool calls from ChatGPT. Validates tokens using backend JWKS. Forwards requests to backend REST API. Stateless; no DB or Redis interaction. **Read more about: Standard Canonical MCP Implementation across all SDK Apps here:** [MCP Server Implementation Standard](https://docs.google.com/document/d/1fkX8m6Y1PGzjmi4SMvRBlQnvaJhkG_dl4xGeFnF8vDE/edit?tab=t.0) |
| 4 | **Shared Backend (Core)** | Central services: user management, OAuth, consents, audit logs, caching, notifications |
| 5 | **App-Specific Modules** | Separate logic for each SDK app (Focused, sdk app 2, sdk app 3\) |
| 6 | **External APIs** | Google Calendar (events, webhooks, OAuth) and Apple Shortcuts |

## **Further Architecture Decisions**

| \# | Decision Area | Final Choice | Rationale |
| ----- | ----- | ----- | ----- |
| 1 | **Job Queue** | Celery \+ Redis | built-in retry logic, scales horizontally Set autoscale parameters in Celery worker config. |
| 2 | **Webhook Renewal** | Multi-layer (event-driven \+ daily backup \+ emergency polling) | Prevents single point of failure for calendar sync |
| 3 | **Cache Storage** | Redis-only with RDB persistence | Simpler architecture, cost-effective (\$20/month for 1M users) |
| 4 | **Platform Detection** | No pre-onboarding check | App description makes Apple requirement clear |
| 5 | **Conflict Deduplication** | SHA256 hash algorithm | Prevents duplicate conflict notifications |
| 6 | **Webhook Idempotency** | Redis-based idempotency keys (24hr TTL)  | Prevents duplicate processing when Google resends webhooks |
| 7 | **External API Resilience** | Exponential backoff with jitter (3 retries)  | Handles Google API rate limits and transient failures |
| 8 | **Database Indices** | UNIQUE constraints Day 0, performance indices when needed | Enforces data integrity, defers optimization until scale requires it |
| 9 | **ChatGPT OAuth Refresh Tokens** | Issue 30-day refresh tokens with access tokens | Prevents hourly re-authentication, essential for all-day productivity app usage |
| 10 | **OAuth Rate Limiting** | Redis counters: 5 req/s on /oauth/token, 10 req/min on /oauth/register | Prevents brute force attacks and registration spam |
|  |  |  |  |

| \# | Decision | Implementation Rule | Rationale |
| ----- | ----- | ----- | :---- |
| 6 | **API Statelessness** | No in-memory state; all state in PostgreSQL or Redis | Enables horizontal scaling |
| 7 | **OAuth State Storage** | Store OAuth state in Redis with 10min TTL | Callback works on any server |
| 8 | **Token Refresh Logic** | Use Redis distributed locks for token refresh | Prevents race conditions |
| 9 | **Cache Strategy** | All caching via Redis, never in-memory | Cache accessible from all servers |
| 10 | **Rate Limiting** | If implemented, use Redis counters | Consistent limits across servers |

## **🔄 OAuth Provider Overview**

Priority Guardian backend serves as **OAuth Provider** to ChatGPT SDK, enabling user authentication across all apps (Focused, Meeting Decliner, Task Scheduler).

**Dual OAuth roles:**

| Flow | Role | Provider | Client | Purpose |
| ----- | ----- | ----- | ----- | ----- |
| **Outbound** | OAuth Client | Google | Priority Guardian | Access user's calendar data |
| **Inbound** | OAuth Provider | Priority Guardian | ChatGPT | Authenticate ChatGPT users |

**Key principle:** One OAuth provider infrastructure serves all SDK apps, differentiated by scopes.

---

## **⚙️ 3\. Database Architecture**

Database Technology: PostgreSQL 14+   
MCP servers do **not** access the database directly.  
All DB access happens through the backend.

### **3.1 Core (Shared) Tables**

| Table | Purpose | Key Fields |
| ----- | ----- | ----- |
| `core_users` | Unified registry for all SDK-app users | `id`, `chatgpt_user_id`, `created_at` |
| `core_connections` | Stores bidirectional OAuth connections (outbound: Google/Apple; inbound: ChatGPT provider) | `user_id`, `provider`, `access_token_enc`, `refresh_token_enc`, `status`, `expires_at connection_type — 'oauth_client' (to Google) or 'oauth_provider' (from ChatGPT) client_id — For ChatGPT's registered client client_secret_enc — Encrypted client secret redirect_uris — Array of allowed redirect URIs`  |
| `core_consents` | Records consent per app \+ scope (GDPR) | `user_id`, `app_name`, `scope`, `granted_at`, `revoked_at` |
| `core_tool_audit_log` | Logs AI tool executions (success/failure only) | `user_id`, `app_name`, `tool_name`, `result_status`, `created_at` |
| `oauth_access_tokens` | Active JWT tokens for MCP requests | *`See description below`* |
| `oauth_authorization_codes` |  Temporary storage during OAuth authorization flow | *`See description below`* |
|  |  |  |

✅ Shared across all future SDK apps.

#### **OAuth Provider Shared Tables**

**Note:** These two table are part of the inbound OAuth 2.1 provider flow (ChatGPT ↔ Priority Guardian).

##### **Shared Table: `oauth_authorization_codes`**

**Purpose:** Temporary storage during OAuth authorization flow

**Lifecycle:** 10-minute expiration, single-use only

**Key Fields:**

* `code` — Unique authorization code (cryptographically random)  
* `user_id` — User who authorized (FK to core\_users)  
* `client_id` — ChatGPT client ID  
* `code_challenge` — PKCE challenge (SHA256)  
* `code_challenge_method` — Always 'S256'  
* `redirect_uri` — Must match on token exchange  
* `scope` — Granted permissions (e.g., "focused.read focused.write")  
* `state`, `nonce` — Security parameters  
* `expires_at` — 10 minutes from creation  
* `used` — Boolean, prevents replay attacks  
* `refresh_token_enc` — Encrypted refresh token (AES-256)  
* `refresh_token_expires_at` — Expiration (30-90 days)  
    
  **Indices:**  
* User ID for cascade deletion  
* Expiration timestamp for cleanup job  
  ---

##### **Shared Table: `oauth_access_tokens`**

**Purpose:** Active JWT tokens for MCP requests

**Lifecycle:** 1-hour expiration, revocable

**Key Fields:**

* `token` — JWT string or reference (unique)  
* `user_id` — Token owner (FK to core\_users)  
* `client_id` — ChatGPT client ID  
* `scope` — Granted permissions  
* `token_type` — Always 'Bearer'  
* `jti` — JWT ID for revocation tracking  
* `expires_at` — 1 hour from creation  
* `revoked` — Boolean flag  
* `revoked_at` — Revocation timestamp  
* `created_at`, `last_used_at` — Lifecycle tracking  
* `refresh_token_enc` (encrypted refresh token)  
* `refresh_token_expires_at` (30 days)  
  **Note:** Refresh tokens are single-use; rotated on each exchange  
  **Indices:**  
* User ID for user queries  
* JTI for revocation checks  
* Expiration for cleanup job

---

### **3.2 Focused (App-Specific) Tables**

| Table | Purpose | Key Fields |
| ----- | ----- | ----- |
| `focused_focus_sessions` | Logs Focus Mode activations (planned vs actual) | `user_id`, `event_id`, `planned_start`, `actual_start`, `actual_end`, `alignment_ratio`, `success` |
| `focused_focus_pattern_cache` | 90-day aggregated focus analytics | `user_id`, `best_time`, `best_days`, `confidence`, `alignment_score`, `session_count`, `computed_at` |
| `focused_notification_settings` | Stores Focused-app preferences | `user_id`, `push_allowed`, `auto_focus_allowed` |
| `focused_onboarding_state` | Tracks 6-stage onboarding progress | `user_id`, `google_connected`, `apple_shortcut_installed`, `focus_keywords`, `current_stage`, `onboarding_complete` |
| `focused_consent_preferences` | Granular automation consent settings | `user_id`, `auto_handle_focus_blocks`, `always_confirm_duration`, `notification_preferences` |
| `focused_conflict_cache` | Prevents duplicate conflict alerts using SHA256 hash | `user_id`, `conflict_hash`, `conflict_details`, `resolved` |
| `focused_scheduled_jobs` | Tracks pending background jobs (Celery) | `user_id`, `job_type`, `scheduled_at`, `status`, `celery_task_id`, `retry_count` |

### 

---

## **⚙️ 4\. External API Resilience Patterns (Google Calendar API)**

## All calls to external APIs (Google Calendar, Apple Shortcuts) implement retry logic with exponential backoff to handle transient failures and rate limits.

### **4.1 Google Calendar API Calls**

Pattern: Exponential Backoff with Jitter

### **4.2 Token Refresh with Retry**

Token refresh operations also implement retry logic since they're critical path.

### **4.3 Error Categories & Handling**

\| Error Type \| Retry? \| Action \| \|---\|---\|---\|   
\| 429 Rate Limit \| ✅ Yes (respect Retry-After) \| Exponential backoff \|   
\| 403 Quota Exceeded \| ❌ No \| Log alert, return user-friendly error \|   
\| 401 Invalid Token \| ❌ No \| Trigger OAuth re-auth flow \|   
\| 500 Server Error \| ✅ Yes (3 attempts) \| Exponential backoff \|   
\| Network Timeout \| ✅ Yes (3 attempts) \| Exponential backoff \|   
\| 400 Bad Request \| ❌ No \| Log error, investigate \|

### **4.4 User-Agent Header**

All external API calls include descriptive User-Agent for: 

*  Quota debugging with Google Support   
*  Traffic identification in logs   
* Professional API etiquette   
  **\*\*Format:\*\*** \`FocusedApp/{version} (+{support\_url})\`

## **🔄 5\. Backend Automation**

### **5.1 Job Types**

| Job | Trigger | Purpose |
| ----- | ----- | ----- |
| **Google Token renewal** | On-demand | Refreshes Google access token when expired |
| **Chat GPT Token renewal** | 401 response | exchanges refresh token for new access token via /oauth/token |
| **Webhook renewal** | Multi-layer: Event-driven \+ daily (3 AM) \+ emergency polling | Renews Google Calendar watch channels before expiry |
| **Focus pattern recompute** | Monthly (1st of month, 3 AM) | Aggregates last 90 days of sessions → updates cache |
| **Auto-deactivate Focus** | Scheduled per session | Turns off Focus Mode after duration expires |
| **Rate limit cleanup** | Every 1 hour | Clear expired rate limit keys from Redis |

**Logging Policy Note (critical):** All automation jobs follow the security rule defined in Section 15—no access or refresh tokens are ever written to application logs, monitoring systems, or error reports.

That second placement ensures your *runtime* logic (Celery \+ Redis workers) is explicitly covered, not only the OAuth endpoints.

### 

### **5.2 Multi-Layer Webhook Renewal Strategy**

Layer 1 (Primary): Event-driven  
  └─ Listen for Google's expiration warning  
  └─ Renew when \<48h remaining

Layer 2 (Backup): Daily cron (3 AM)  
  └─ Check all active channels  
  └─ Renew if expires within 2 days

Layer 3 (Emergency): Polling fallback  
  └─ If webhook silent \>1 hour → investigate  
  └─ Switch to polling until restored

---

## **🧠 6\. AI Context Injection**

Only **precomputed summaries** are passed into ChatGPT's context:

UserPreferences:  
  push\_allowed: true  
  

SystemStatus:  
  google\_calendar\_connected: true  
  shortcut\_installed: true

UserAnalytics:  
  focused:  
    focus\_pattern\_last\_90d:  
      best\_time: "09:00–11:00"  
      best\_days: \["Mon", "Tue", "Thu"\]  
      confidence: 0.82  
      alignment\_score: 0.73

⚠️ No raw calendar data stored or injected — only minimal summaries and connection statuses.

---

## **🔐 7\. Data Retention & Privacy**

| Data Type | Retention | Notes |
| ----- | ----- | ----- |
| Google OAuth tokens | Until revoked or after 6 months inactivity. | Encrypted; refreshed automatically |
| Focus sessions | Last 90 days | Used only for analytics |
| Focus pattern cache | 30 days | Auto-recomputed |
| Consents | Persistent | Records legal consent |
| Tool audit logs | 90 days | Minimal operational metadata only |
| ChatGPT OAuth access tokens | 1 hour | Auto-expire, user can revoke or disconnect |
| ChatGPT OAuth refresh token | 30 days | Auto-expire, encrypted, rotated on use |
| ChatGPT client registrations | Until user deletes account | Stored in core\_connections |
| Authorization codes | 10 minutes | Single-use, auto-deleted |
| Token audit logs | 30 days | Minimal metadata only |

Onboarding state rows deleted after onboarding\_complete \= true (temporary operational data)

Accounts with no active OAuth connections or consents for ≥ 6 months are automatically anonymized or deleted.

---

## **⚙️ 8\. AI Tool Set (MVP1 Essentials)**

| Tool | Purpose | Key Inputs | Key Outputs |
| ----- | ----- | ----- | ----- |
| `run_focus_mode()` | Activate/deactivate Focus Mode via Apple Shortcut | `action` (on/off), `focus_name`, `duration_minutes` | `shortcut_status`, `focus_name`, `start_time`, `end_time` |
| `check_calendar()` | Scan Google Calendar for Focus Blocks, conflicts, free slots | `time_start`, `time_end`, `focus_keywords` | `focus_blocks[]`, `conflicts[]`, `free_slots[]` |
| `watch_calendar()` | Subscribe to Google Calendar webhooks | `calendar_id`, `callback_url` | `channel_id`, `expiration`, `status` |
| `notify_user()` | Send push notifications when ChatGPT not active | `title`, `message`, `priority` | `status` (sent/queued/skipped) |

**Tool Behaviors:**

* `run_focus_mode` schedules auto-deactivation job if duration provided  
* `check_calendar` uses SHA256 conflict hash to prevent duplicate alerts  
* `watch_calendar` schedules renewal job 2 days before expiry  
* `notify_user` respects quiet hours and conversation activity

**Every tool must:**

**All scopes refer to access tokens issued by the Priority Guardian OAuth Provider (inbound ChatGPT flow).** 

**MCP server validates the token for each tool call (using backend JWKS / introspection) and only then calls backend.**

1. **Declare its `securitySchemes` in metadata**  
2. **Have token validation executed before the tool logic runs**

F.e. run\_focus\_mode() \-\> securitySchemes: \[ { type: "oauth2", scopes: \["focused.write"\] } \]

| Tool | Security Scheme | Before Execution |
| ----- | ----- | ----- |
| `check_calendar()` | `{ type: "oauth2", scopes: ["focused.read"] }` | Token validation |
| `run_focus_mode()` | `{ type: "oauth2", scopes: ["focused.write"] }` | Token validation |
| `watch_calendar()` | `{ type: "oauth2", scopes: ["focused.write"] }` | Token validation |
| `notify_user()` | `{ type: "oauth2", scopes: ["focused.notify"] }` | Token validation |

**Shared OAuth provider across all Priority Guardian apps, differentiated by scopes:**

### **Focused App Scopes (Defined)**

| Scope | Grants Access To | Tools |
| ----- | ----- | ----- |
| `focused.read` | Read calendar sync status, focus analytics | `check_calendar()` |
| `focused.write` | Activate Focus Mode, modify settings | `run_focus_mode()`, `watch_calendar()` |
| `focused.notify` | Send push notifications | `notify_user()` |

**Vs. Future SDK Apps (Pattern)**

**SDK App 2:**

* `app2.read`, `app2.write`, `app2.[specific_capability]`

**SDK App 3:**

* `app3.read`, `app3.write`, `app3.[specific_capability]`

**Naming convention:** `{app_name}.{permission_level}`

**Tool security:** Each tool declares required scopes in `securitySchemes` metadata

## **🔒 Token Verification Process (MCP Server — Every Tool Call)**

*Executed inside the Focused MCP Server before calling the backend.*

For **every incoming MCP tool invocation**, the MCP server performs:

1. **Extract Token**

   * Read the `Authorization: Bearer <access_token>` header.

   * If missing → return `401 Unauthorized` with appropriate `WWW-Authenticate` header.

2. **Validate JWT Signature & Claims (Stateless Verification)**  
    Using the backend’s JWKS (fetched from `/oauth/focused/jwks`):  
   * Verify **RS256 signature**  
   * Verify **`exp`** (token not expired)  
   * Verify **`nbf`** (not before)  
   * Verify token is structurally valid

3. **Validate Authorization Scope**  
   * Ensure the access token’s `scope` claim contains the tool’s required scope (e.g. `focused.read`, `focused.write`)  
   * If scope is insufficient → return `403 Forbidden`.

4. **Extract User Identity**  
   * Read the `sub` (or `user_id`) claim from the JWT  
   * This is the internal user identifier used for downstream backend calls.

5. **On Validation Failure**  
   * Return `401 Unauthorized` or `403 Forbidden` depending on failure reason.  
   * Always include `WWW-Authenticate` header.

6. **On Validation Success**  
   * Forward the tool request to the backend REST API (port 8000).  
   * Include the validated `user_id`, tool parameters, and correlation/request IDs.

   ### **Important Notes**

* MCP server is **stateless**.

* MCP server **does not** access the database.

* MCP server **does not** update token metadata (`last_used_at`, `revoked_at`, etc.).

* All persistence, audits, token storage, and DB checks are performed by the backend only.

---

## **⚙️ 9\. Caching Strategy (Redis-Only)**

### **9.1 Cache Types**

| Cache Type | Key Pattern | TTL | Purpose |
| ----- | ----- | ----- | ----- |
| **Real-time events** | `focused:user:{id}:next_event` | 10 min | Upcoming Focus Block |
| **Pattern cache** | `focused:pattern:{id}` | 30 days | 90-day analytics summary |
| **Webhook status** | `focused:webhook:{channel_id}` | 1 hour | Watch channel health |

### **9.2 Memory Footprint**

**Per-user:** \~2.3 KB (event data \+ pattern \+ webhook status)

**At scale (90% daily active):**

* 100k users: 218 MB → \$0-10/month  
* 1M users: 2.18 GB → \$20/month  
* 10M users: 21.85 GB → \$80/month

### **9.3 Persistence**

**RDB Snapshots:** Every 15 min (1+ change), 5 min (10+ changes), 1 min (10k+ changes)

**Recovery:** Max 15-minute data loss, acceptable since pattern cache recomputes monthly

“Encrypted PostgreSQL backups retained 7 days → auto-deleted after”

---

## **🌐 10\. API Endpoints**

**Base URL:** `https://www.priority-guard.com`

All SDK apps under **Priority Guardian** share one verified domain and follow path-based routing:

`https://www.priority-guard.com/<function>/<app_name>/...`

Example for **Focused**:  
 `/auth/focused/google/...`, `/oauth/focused/...`, `/shortcut/focused/...` etc.  
 All endpoints require **HTTPS (TLS 1.3 only)** — plain HTTP is rejected.

**MCP Routing:**

`/mcp/focused/*` → MCP server (port 8001\) routed via reverse proxy.

MCP endpoints are **not** part of the FastAPI backend.

---

### **10.1 OAuth Flows**

#### **10.1A Outbound OAuth (Google Calendar)**

Implements OAuth 2.0 client flow so Focused can access a user’s Google Calendar.

| Endpoint | Method | Purpose |
| ----- | ----- | ----- |
| `/auth/focused/google/start` | GET | Redirects user to Google OAuth consent. Begins authorization. |
| `/auth/focused/google/callback` | GET | Handles Google redirect → exchanges auth code for tokens and stores encrypted values. |

**Scope:** `https://www.googleapis.com/auth/calendar.readonly`  
 **Authorized Redirect URI (Google Console):** `https://www.priority-guard.com/auth/focused/google/callback`

**Behavior**

* AES-256-encrypted tokens saved in `core_connections`.

* Celery job refreshes when expiry \< 1 hour.

* Revocation cascades through `/oauth/focused/revoke`.

* Audit entry created on token issue & revoke.

---

#### **10.1B Inbound OAuth (Provider for OpenAI ChatGPT SDK)**

Priority Guardian acts as an OAuth 2.1 \+ OIDC provider consumed by OpenAI’s ChatGPT runtime.

**Discovery Endpoints**

| Endpoint | Purpose | Key Fields |
| ----- | ----- | ----- |
| `/oauth/focused/.well-known/openid-configuration` | OIDC discovery document — lists all OAuth endpoints for ChatGPT. | `issuer`, `authorization_endpoint`, `token_endpoint`, `jwks_uri`, `registration_endpoint`, `scopes_supported` |
| `/oauth/focused/.well-known/oauth-protected-resource` | MCP resource metadata for tool scope security. | `resource`, `authorization_servers`, `scopes` |

**OAuth 2.1 Endpoints**

| Endpoint | Method | Purpose | Notes |
| ----- | ----- | ----- | ----- |
| `/oauth/focused/authorize` | GET | Shows consent UI (PKCE required). | Returns authorization code (10 min TTL). |
| `/oauth/focused/token` | POST | Exchanges code for JWT access (1 h) \+ refresh token (30 d). | Supports `authorization_code` & `refresh_token`. |
| `/oauth/focused/register` | POST | Dynamic client registration for OpenAI runtime. | Validates OpenAI signature; rate-limit 10 req/min. |
| `/oauth/focused/jwks` | GET | Publishes RSA-2048 public keys for JWT verification. | Keys rotated every 90 days. |
| `/oauth/focused/revoke` | POST | Revokes access \+ refresh tokens. | Immediate DB revocation \+ cascade deletion. |

**Token Validation**

* Access tokens validated against current JWKS (RS256).

* Expired or revoked tokens → `401 Unauthorized`.

* All tokens AES-256 encrypted at rest; never logged.

---

#### **10.1B.1 Token Endpoint — Add Refresh Grant (Explicit)**

**Authorization Code Exchange**  
 `POST https://www.priority-guard.com/oauth/focused/token`

Body (x-www-form-urlencoded):

`grant_type=authorization_code`  
`code={authorization_code}`  
`code_verifier={pkce_verifier}`  
`client_id={client_id}`  
`redirect_uri=https://www.priority-guard.com/oauth/focused/authorize`

Response (200):

`{`  
  `"access_token": "<jwt_access_token>",`  
  `"refresh_token": "<opaque_refresh_token>",`  
  `"token_type": "Bearer",`  
  `"expires_in": 3600,`  
  `"scope": "focused.read focused.write"`  
`}`

**Refresh Token (Silent Renewal)**  
 `POST https://www.priority-guard.com/oauth/focused/token`

Body (x-www-form-urlencoded):

`grant_type=refresh_token`  
`refresh_token={refresh_token}`  
`client_id={client_id}`

Response (200):

`{`  
  `"access_token": "<new_jwt_access_token>",`  
  `"refresh_token": "<new_opaque_refresh_token>",`  
  `"token_type": "Bearer",`  
  `"expires_in": 3600,`  
  `"scope": "focused.read focused.write"`  
`}`

**Rotation & Retention**

* Refresh tokens \= single-use → rotated each refresh.

* Old refresh token flagged `revoked = TRUE` with `revoked_at` timestamp.

* Access token TTL \= 1 h; refresh token TTL \= 30 d.

* Cascade delete on disconnect (user revokes app).

* No token values ever logged or exported.

**Failure Codes**

* 400 `invalid_request`, `unsupported_grant_type`, `invalid_grant`

* 401 `invalid_client`

* 429 `rate_limited` (see Section 15.1)

**Dynamic Client Registration Response Example**

`{`  
  `"client_id": "focused-client-001",`  
  `"client_secret": "auto-generated",`  
  `"scope": "focused.read focused.write"`  
`}`

---

#### **10.1C OAuth Flow Sequence**

**Phase 1 – Client Registration (One-Time)**

1. ChatGPT reads discovery endpoints.

2. POST → `/oauth/focused/register` → returns `client_id`.

3. Stored in `core_connections`.

**Phase 2 – User Authorization (Per User)**

1. ChatGPT redirects user → `/oauth/focused/authorize`.

2. Backend renders consent screen (`https://www.priority-guard.com/oauth/focused/consent`).

3. User approves → authorization code (10 min TTL).

4. ChatGPT POST `/oauth/focused/token` → receives JWT \+ refresh token.

5. Tokens encrypted in `oauth_access_tokens`.

**Phase 3 – Tool Invocation (Each Call)**

1. ChatGPT sends `Authorization: Bearer <token>`.

2. Backend validates signature \+ scope.

3. If expired → auto refresh via `grant_type=refresh_token`.

4. User never re-authorizes manually.

---

#### **10.1D Consent Screen UI Design**

**URL:** `https://www.priority-guard.com/oauth/focused/consent`

* Displays “Focused” \+ Priority Guardian branding.

* Plain-language scopes.

* Privacy policy link \+ legal notice.

* Buttons: **Allow** / **Deny**.

* Localized EN \+ DE.

* WCAG 2.1 AA accessible \+ mobile responsive.

---

#### **10.1E Frontend Security & Content Security Policy (CSP)**

* Single-bundle HTML/JS builds (no external CDNs or scripts).

CSP in manifest:

 `connect_domains: ["https://www.priority-guard.com"]`  
`resource_domains: ["https://www.priority-guard.com"]`

*   
* No HTML \<form\> tags or browser storage APIs.

* Fonts \= system defaults (SF Pro, Roboto).

* WCAG 2.1 AA tested (light \+ dark modes).

* EN \+ DE text bundled in build.

* **TLS 1.3 \+ HSTS** enforced on all routes.

---

### **10.2 Shortcut Installation**

| Endpoint | Method | Purpose |
| ----- | ----- | ----- |
| `/shortcut/focused/install` | GET | Redirects user to official iCloud Shortcut and logs click. |
| `/shortcut/focused/confirm` | POST | Sets `apple_shortcut_installed = true`. |

---

### **10.3 Webhooks**

| Endpoint | Method | Purpose |
| ----- | ----- | ----- |
| `/webhook/focused/google_calendar/{user_id}` | POST | Receives Google Calendar push events; validates idempotency (24 h Redis TTL). |

**Renewal Strategy (Multi-Layer)**  
 1️⃣ Event-Driven → renew on Google expiration notice (\< 48 h).  
 2️⃣ Daily Cron (3 AM) → renew channels expiring within 2 days.  
 3️⃣ Emergency Polling → fallback if silent \> 1 h.

---

### **10.4 Health Check**

| Endpoint | Method | Purpose |
| ----- | ----- | ----- |
| `/api/focused/health` | GET | Returns `200 OK` with JSON status for OpenAI store review \+ uptime monitoring. |

---

## **⚙️ 11\. Conflict Detection Algorithm**

### **11.1 Overlap Detection Logic**

**Two events overlap if:** `(A_start < B_end) AND (A_end > B_start)`

### **11.2 Deduplication via SHA256**

**Hash Generation:**

conflict\_hash \= SHA256({  
  "focus\_block": event\_id,  
  "overlaps": sorted(\[overlapping\_event\_ids\])  
})

**Behavior:**

* Same Focus Block \+ same overlaps \= same hash  
* Store hash in `focused_conflict_cache`  
* Skip alert if hash already exists

**Prevents spam:**

* Day 1: Alert user ✅  
* Day 2-N: Hash exists → skip alert ✅

---

## **🎯 12\. Onboarding State Machine (6 Stages)**

| Stage | Name | Requirement to Advance |
| ----- | ----- | ----- |
| 0 | Welcome | User clicks "Get Started" |
| 1 | OAuth: ChatGPT OAuth consent and Google Calendar connection must both complete for google\_connected \= true and sdk\_authenticated \= true. | `google_connected = true sdk_authenticated = true` |
| 2 | Educate about Logic | User clicks "Got it" |
| 3 | Focus Keywords | User sets keywords (or uses defaults) |
| 4 | Educate about Focus Modes | User clicks "Continue" |
| 5 | Install Shortcut | `apple_shortcut_installed = true` |
| 6 | Complete | `onboarding_complete = true` |

**Error Handling:**

* OAuth failure → Reset to Stage 1  
* Shortcut failure → Reset to Stage 5  
* User can retry at any stage

---

## **📋 13\. Data Flow Summary**

**Tool Invocation Flow:**

1️⃣ ChatGPT calls MCP tool with `Authorization: Bearer <access_token>`

2️⃣ Backend validates token (signature, expiration, revocation, scope)

* If expired → Return 401  
* ChatGPT auto-exchanges refresh token via `POST /oauth/token` (grant\_type=refresh\_token)  
* Backend issues new access \+ refresh tokens, revokes old refresh token  
* ChatGPT retries original tool call with new access token

3️⃣ Backend executes tool using stored Google OAuth tokens

4️⃣ For calendar operations:

* Backend calls Google Calendar API  
* If Google token expired → Auto-refresh using stored refresh token  
* Backend returns structured content \+ component to ChatGPT

**Background Automation Flow:**

5️⃣ Google Calendar webhook fires → backend receives event

6️⃣ Backend validates webhook idempotency (Redis key, 24hr TTL)

7️⃣ Event updates focused\_focus\_sessions and cache

8️⃣ Every 30 days → Celery job recomputes focus\_pattern\_cache

9️⃣ AI context injection: precomputed summaries only (best times, alignment scores)

🔟 When Focus Block starts → run\_focus\_mode() triggers Apple Shortcut

---

## **🧱 14\. User Offboarding & Data Deletion**

### **14.1 Two Paths**

| Type | Trigger | Result |
| ----- | ----- | ----- |
| **A. Disconnect** | User revokes OAuth or removes SDK app |  Revoke Google OAuth tokens (existing):Connection marked `revoked`, data retained for reconnection  Revoke ChatGPT OAuth tokens via `/oauth/revoke`  Delete from `oauth_access_tokens` and `oauth_authorization_codes`  Mark connection as `revoked` in `core_connections` Both inbound (ChatGPT) and outbound (Google) OAuth tokens are revoked separately; each connection is tracked individually in core\_connections using connection\_type.  |
| **B. Delete Data** | User requests "Delete my Focused data" | All Focused (sdk-app-specific) tables erased, other apps unaffected CASCADE DELETE from `oauth_access_tokens` and `oauth_authorization_codes`  Keep `core_users` and `core_users.deleted_at` timestamp   |

### **14.2 Partial Offboarding**

**When user stops using Focused but keeps other SDK apps:**

* Core tables (users, connections, consents) remain  
* Only Focused-specific tables deleted  
* OAuth tokens kept if other apps use them  
* Graceful isolation between app modules

## **15\. OAuth Provider Implementation & Security Requirements**

### **15.1 "OAuth Security Requirements"** :

* HTTPS enforcement  
* **Sensitive-data logging rule:** Access and refresh tokens are never logged in any form (plain-text or hashed). All logs contain only request IDs and non-identifying metadata.  
* PKCE implementation  
* RS256 signing (not HS256)  
* 90-day key rotation schedule  
* Rate limiting configuration  
* CORS settings  
* HTML consent screen requirement

  **Rate Limiting Configuration**

| Endpoint | Limit | Window | Action on Exceeded |
| ----- | ----- | ----- | ----- |
| `/oauth/token` | 5 req/s | Per IP | 429 with Retry-After header |
| `/oauth/register` | 10 req/min | Per IP | 429 Too Many Requests |
| `/oauth/authorize` | 20 req/min | Per user\_id | Temporary lock (5 min) |
| `/oauth/revoke` | 10 req/min | Per user\_id | 429 Too Many Requests |

**Implementation:**

* Use Redis counters with sliding window  
* Key format: `ratelimit:{endpoint}:{identifier}`  
* TTL matches window duration


### **15.2 Dynamic Client Registration Security**

* Signature verification OR IP whitelist required  
* Rate limiting: 10/min per IP  
* Failed registration logging (30 days retention)  
* Check the “Security Requirements for /oauth/register” in 10.1B

 

### 15.3 **Backend OAuth Token Bookkeeping (Backend Only)**

*The backend (FastAPI \+ database) manages all OAuth token state.*

The backend maintains:

* `oauth_access_tokens` table (encrypted at rest)

* `oauth_authorization_codes` (10-minute TTL)

* refresh tokens & rotation

* token expiration (`expires_at`)

* token revocation (`revoked_at`)

* optional usage tracking (`last_used_at`)

* token cleanup via Celery jobs

* introspection logic if implemented (`/oauth/introspect`)

### **Backend Responsibilities**

* Issue access tokens

* Issue refresh tokens

* Sign JWTs with RS256 private key

* Serve JWKS (public keys) to MCP server

* Validate tokens for backend-protected endpoints

* Maintain token lifecycle state

* Perform cleanup, rotation, expiry checks

### **MCP server dependency**

The MCP server uses ONLY:

* JWKS endpoint (stateless verification), or

* optional introspection endpoint (simple JSON response)

MCP server never touches:

* `oauth_access_tokens` table

* token revocation flags

* token usage timestamps

* token refresh logic

## **16\. Other Security Requirements**

### **16.1. MCP Server Logging & Async Error Handling**

• All MCP servers (Focused and future Priority Guardian apps) comply with OpenAI SDK logging rules.  
• STDIO output is restricted to structured JSON-RPC messages only – no `print()` or `console.log()` statements are used.  
• Server-side logs use the application logger (`logging.info()` in Python / `console.error()` in Node.js) so that diagnostic messages do not interfere with ChatGPT’s message transport.  
• All asynchronous operations are wrapped in try/catch (or try/except) blocks with explicit error responses to prevent silent failures.  
• External API calls include descriptive User-Agent headers (e.g., `FocusedApp/1.0 (+https://priority-guard.com)`).  
---

## **✅ TL;DR — MVP1 Must-Haves**

| Category | Components | Status |
| ----- | ----- | ----- |
| **Identity & OAuth** | `core_users`, `core_connections` | ✅ |
| **Consents** | `core_consents` | ✅ |
| **Logging** | `core_tool_audit_log` | ✅ |
| **Focused Data** | 7 app-specific tables | ✅ |
| **Automation** | Celery \+ Redis job queue (4 job types) | ✅ |
| **Caching** | Redis-only with RDB persistence | ✅ |
| **API Endpoints** | OAuth, webhooks, health checks | ✅ |
| **Conflict Detection** | SHA256 deduplication | ✅ |
| **Onboarding** | 6-stage state machine | ✅ |

---

## **🎯 Production Readiness Checklist**

Architecture & Design

\[x\] Architecture decisions finalized  

\[x\] Database schema complete 

\[x\] Tool specifications defined  

\[x\] Caching strategy documented 

\[x\] Job infrastructure specified 

\[x\] API endpoints mapped 

\[x\] Conflict detection algorithm defined 

\[x\] Onboarding flow designed 

\[x\] Data retention policy documented 

\[x\] Offboarding procedures defined

**OAuth Provider Infrastructure:**

- [ ] 7 OAuth endpoints implemented  
- [ ] JWKS with RSA-2048 key pair  
- [ ] Cryptographic authorization code generation  
- [ ] PKCE validation logic  
- [ ] JWT signing (RS256)  
- [ ] Token expiration enforcement (1hr)  
- [ ] Token revocation support  
- [ ] Dynamic client registration  
- [ ] Consent screen UI (mobile-responsive)

  **Design Checklist (Add to Production Readiness):**

- [ ] Consent screen HTML created  
- [ ] Priority Guardian logo added  
- [ ] Mobile responsive (320px \- 1920px)  
- [ ] Accessible (WCAG 2.1 AA)  
- [ ] Privacy Policy link included  
- [ ] Tested on iOS Safari, Android Chrome, Desktop browsers  
- [ ] Rate limiting on token endpoint

  **Database & Data:**

- [ ] 2 new OAuth tables with indices  
- [ ] `core_connections` extended for bidirectional OAuth  
- [ ] Cascade deletion rules updated  
- [ ] Automated cleanup job (expired codes/tokens)  
  **Testing:**  
- [ ] OAuth flow tested with MCP Inspector  
- [ ] ChatGPT Developer Mode end-to-end test  
- [ ] Token validation performance tested  
- [ ] Security audit passed

  ## 

- [ ] Test both discovery endpoints return valid JSON  
- [ ] Test token refresh flow (if implemented)  
- [ ] Test rate limiting triggers 429 responses  
- [ ] Test consent screen on mobile \+ desktop  
- [ ] Test /oauth/register rate limiting with load test  
    
  \*\*Reliability Patterns\*\* ⚠️ Required for MVP1   
  \[ \] Webhook idempotency implemented (Redis-based)   
  \[ \] Exponential backoff on all Google API calls   
  \[ \] Token refresh retry logic with distributed locks   
  \[ \] User-Agent header on all external requests   
  \[ \] UNIQUE database constraints (business logic)   
  \[ \] Structured logging with request IDs  
  \*\*Deferred Until Scale\*\* ✅ Add when needed    
  \[ \] Performance database indices (add at 10K+ users)   
  \[ \] PgBouncer connection pooling (add at 10K+ users)   
  \[ \] Comprehensive observability stack (add at 5K+ users)   
  \[ \] Multi-region deployment (add at 100K+ users) 

            **Ready for implementation.** 🚀

