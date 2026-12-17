# Inc 09 — PG-Claude Directory Resubmission — Report

**Briefing:** `inc_09_directory_resubmission.md` (2026-12-17). **Surface:** `mcp_server/priority_guardian_claude/` only.
**Date:** 2026-12-17.

## D-a. Commits (review against `git show <hash>:<path>`)

| Round | Commit | Content |
|---|---|---|
| 0 | `166df34` | ChatGPT byte-identity baseline (captured at `83e22a0`, before any Inc 09 change) |
| 1 | `0f457bd` | W1–W5 code, tests, W7 source re-capture + canonical doc |
| 1-report | `36cd2f1` | report + manual test script |
| briefing | `e1ad139` | Inc 09 briefing |
| 2 | `9ffa353` | review fixes F1 (delete-data description), F2 (D-b disconnect) |

**ChatGPT surface:** byte-identical to the `166df34` baseline after round 1 —
`tests/unit/mcp_pg/test_chatgpt_surface_unchanged.py` passes (tools/list for all 20 tools + 34
dispatched results). No file under `mcp_server/priority_guardian/` changed.

**Not deployed.** PG-Claude is manual-deploy (`autoDeploy: no`, read from the Render API today). Deploy is Nadja's step (§7).

---

## What changed (all Claude-only)

| File | Change |
|---|---|
| `tools_list_dupl.py` | Explicit Claude surface: 7 model tools, 11 app-only tools (`_meta.ui.visibility ["app"]`), 2 excluded. Every listed tool carries a visibility. All 7 model-visible descriptions + `delete_priority` rewritten in a factual register. New schema-drift invariant source data. |
| `create_priority_claude.py` (new) | Claude schema without the 3 verbatim properties (required `["name","type"]`); factual validation of functional fields; delegates to the shared handler (one backend path). |
| `handlers/tools_dupl.py` | Rejects any name outside the Claude surface **before auth**, same response as an unknown name; routes `create_priority` to the Claude handler; passes tool name/arguments to the adapter. |
| `response_adapter_dupl.py` | **Never forwards `assistant_guidance`.** Claude text = facts (from structured fields) + handler summary + data JSON. |
| `claude_result_facts.py` (new) | Per-tool factual statements derived only from structured values (counts, keywords, week flags, error codes) — never from a guidance string. Onboarding scripts replaced by factual explanations. |

---

## D-b. Capability inventory (for the listing description)

All tools require sign-in (OAuth 2.0, scope `pg.access`). No tool sends messages/email, publishes
content, or makes payments.

| Tool (title) | Who calls it | Annotations (ro / destr / openWorld) | What it does, plainly | Send | Publish | Delete | Pay | Change access | External systems |
|---|---|---|---|---|---|---|---|---|---|
| Create Priority | Claude (model) | F / **T** / F | Creates one priority (name, type, keyword; deadline, or weekly hours + checkpoint + goal) | no | no | no | no | no | — |
| Get Priorities | Claude + widget | F / **T** / T | Returns priorities, deliverables, goals, current-week hours, calendar status. Side effects: updates the calendar connection's last-used time; may create weekly snapshot rows | no | no | no | no | no | Google Calendar (read, current week); may refresh PG's expired Google token (session maintenance, not an access change) |
| Get Priority Events | Claude | T / F / T | Returns the current week's calendar events (titles, descriptions, times) for one priority | no | no | no | no | no | Google Calendar (read) |
| Render Weekly Report | Claude | T / F / T | Returns the weekly time report; for the current week includes non-priority event titles/descriptions | no | no | no | no | no | Google Calendar (read) |
| Get Patterns | Claude | T / F / F | Returns patterns computed from stored weekly snapshots | no | no | no | no | no | — |
| Onboarding Calendar Setup | Claude | T / F / T | Returns onboarding information plus the user's priorities / current-week data | no | no | no | no | no | Google Calendar (read) |
| Delete My Priority Guardian Data | Claude | F / **T** / T | Permanently deletes all PG data; revokes Google Calendar access at Google | no | no | **YES** | no | **YES** (revokes Google token; deletes PG authorization data) | Google token revocation |
| Add Priority | widget | F / T / F | Creates a priority from the dashboard | no | no | no | no | no | — |
| Update Priority | widget | F / T / F | Edits name/dates/hours/keyword (keywords swap if taken) | no | no | no | no | no | — |
| Delete Priority | widget | F / T / F | **Retires** a priority (status retired, keyword freed); deliverables, goals, history kept | no | no | **YES** (retire — soft) | no | no | — |
| Add Deliverable | widget | F / T / F | Adds a deliverable to a deadline priority | no | no | no | no | no | — |
| Update Deliverable | widget | F / T / F | Renames / marks done | no | no | no | no | no | — |
| Delete Deliverable | widget | F / T / F | Permanently deletes a deliverable | no | no | **YES** | no | no | — |
| Add Goal | widget | F / T / F | Adds a goal to a flexible priority (max 3) | no | no | no | no | no | — |
| Update Goal | widget | F / T / F | Edits text / marks achieved | no | no | no | no | no | — |
| Delete Goal | widget | F / T / F | Permanently deletes a goal | no | no | **YES** | no | no | — |
| Connect Google Calendar | widget | F / T / T | Returns connection status, or a one-time link (priority-guard.com) to grant read access to Google Calendar | no | no | no | no | **YES** (starts granting calendar read access) | Google OAuth |
| Disconnect Google Calendar | widget | F / T / T | **Revokes Priority Guardian's Google OAuth token at Google** (best-effort; `offboarding_router.py:107-117` → `revoke_google_access`), then marks the calendar connection revoked. Priorities and history are kept | no | no | no (no PG data deleted; connection marked revoked) | no | **YES** — revokes PG's access to the user's Google Calendar at Google | Google OAuth token revocation |

**Google side effects, re-checked per row (round 2):** only Delete My Priority Guardian Data and Disconnect Google Calendar revoke PG's Google token; Connect Google Calendar starts a grant that the user completes on Google's consent screen. The calendar-reading tools (Get Priorities, Get Priority Events, Render Weekly Report, Onboarding Calendar Setup) only read events and may refresh an expired token (`google_token_management.py:200-204`). No other tool calls Google.

Widget calls (`app.callServerTool`) show **no** approval prompt (app-tools page). Model calls to
destructive tools can show Claude's prompt depending on the user's permission setting.

---

## D-c. W1 audit — every tool in `TOOL_REGISTRY` (20) on the Claude surface

Scope audited per tool: input schema (all levels, incl. property names), top-level description,
property descriptions, validation/provenance error texts, `assistant_guidance`, `content` text.
Shared code is unchanged; "action" is what Claude now sees.

| Tool | Location | Finding (before) | Action |
|---|---|---|---|
| create_priority | shared `INPUT_SCHEMA` | 3 verbatim props (2 required; goal required by handler for flexible) | Claude schema removes all 3 (`create_priority_claude.CLAUDE_REMOVED_PROPERTIES`) |
| create_priority | Claude description override | "user's exact words"; "DO NOT CALL unless…" | Rewritten (facts + "Requires values the user has provided") |
| create_priority | Claude property patches | "Preserve the user's wording"; derived-from-verbatim wording | Replaced by factual descriptions |
| create_priority | provenance errors (`GUIDANCE_EMPTY_*_VERBATIM`) | "store their exact answer", "Ask: …" | Unreachable on Claude (Claude validation runs first); Claude errors are factual and name the field |
| create_priority | success guidance (`next_steps`, ONBOARDING_COMPLETION_GUIDANCE) | scripted dialogue, "Do NOT repeat…" | Not forwarded; facts: remaining slots, next keyword, dashboard, calendar status |
| create_priority | backend errors | "Tell the user…", "Do not guess…" | Facts per error code (max reached, keyword conflict, validation) |
| inspect_adapt | schema + guidance | `user_reflection_verbatim`, `user_action_verbatim`; scripts | **Removed from Claude** (not listed, rejected) |
| record_widget_diagnostic | — | no verbatim; not used by Claude widget | **Removed from Claude** (W5) |
| get_priorities | description; guidance | "Call this tool / Do NOT call"; "Do not repeat… guide them through onboarding" | Description rewritten; guidance not forwarded; facts added |
| get_priority_events | description; guidance | "Call ONLY…"; "IMMEDIATELY call render_weekly_report… Do NOT ask for confirmation" | Rewritten; facts state what render_weekly_report accepts |
| render_weekly_report | description; guidance | Call lists; tone/framing rules, "NEVER interpret/judge" | Rewritten; facts (week status, non-priority hours, breakdown availability) |
| get_patterns | description; guidance | "If you already called it…"; narration/style rules | Rewritten; facts only |
| onboarding_calendar_setup | guidance | scripts incl. "You MUST end your response with…" | Replaced by factual onboarding content |
| delete_my_priority_guardian_data | description; guidance | "BEFORE CALLING: Confirm… Only call after…"; tone | Precondition stated as fact; guidance not forwarded (summary text was already factual) |
| add/update priority, add/update/delete deliverable, add/update/delete goal, connect/disconnect calendar | descriptions; guidance; errors | No verbatim; short factual guidance | Guidance not forwarded; summaries kept; descriptions unchanged |
| delete_priority | description | **"Delete a priority and its deliverables" — inaccurate** (backend retires; keeps deliverables) | Claude description corrected (Policy 2.B) |

### Description vs. backend route — every Claude-listed tool (Policy 2.B)

| Tool | Claim checked | Backend / handler evidence | Result |
|---|---|---|---|
| create_priority | creates one priority; max 3; type-specific fields required | POST `/priorities` (`priorities_router.py` create); `MAX_PRIORITIES_REACHED`; Claude `validate()` | matches |
| get_priorities | returns priorities + hours + calendar status; updates last-used; may create snapshots | GET `/priorities`, GET `/calendar/time-allocation` (`calendar_service.py:460,498`), POST `/snapshots/ensure` | matches |
| get_priority_events | current-week events for one priority; past week → error | GET `/weekly-report` (`get_priority_events.py`, `priority_breakdown_unavailable`) | matches |
| render_weekly_report | weekly report; current week default; breakdown current week only | GET `/weekly-report`; `semantic_breakdown_unavailable` for past weeks | matches |
| get_patterns | patterns; ≥4 completed weeks | GET `/patterns`; `INSUFFICIENT_WEEKS` branch | matches |
| onboarding_calendar_setup | phase info + user data; requires priority + connected calendar | GET `/priorities`, GET `/weekly-report`; "isn't connected yet" / "Set up at least one priority" errors | matches |
| delete_my_priority_guardian_data | deletes listed categories; revokes Google; keeps audit record + shared identity; **round 2:** approval wording now conditional on the user's permission setting (was an unconditional promise of a prompt — false under "Always allow") | POST `/delete-data` (`offboarding_service.py` user-filtered deletes); handler `deleted_categories` / `retained_categories` | matches |
| add_priority | adds a priority | POST `/priorities` | matches |
| update_priority | edits fields; keywords swap if taken | PUT `/priorities/{id}` — "3-step atomic swap" | matches |
| **delete_priority** | ~~"Delete a priority and its deliverables"~~ → retires; keyword freed; deliverables/goals/history kept | DELETE `/priorities/{id}` — status `retired`, keyword cleared, nothing else removed | **was false — fixed (Claude override)** |
| add_deliverable | deadline priorities only | POST `/priorities/{id}/deliverables` — 422 if `type != "deadline"` | matches |
| update_deliverable | rename / done | PUT `/deliverables/{id}` | matches |
| delete_deliverable | deletes a deliverable | DELETE `/deliverables/{id}` — `session.delete` (hard) | matches |
| add_goal | flexible only; max 3 | POST `/priorities/{id}/goals` — 422 non-flexible, 409 at 3 | matches |
| update_goal | text / achieved | PUT `/goals/{id}` | matches |
| delete_goal | deletes a goal | DELETE `/goals/{id}` — `session.delete` (hard) | matches |
| connect_google_calendar | status, or a one-time connect link | GET `/google/connection-status`, POST `/google/initiate-connection` (token bound to user) | matches |
| disconnect_google_calendar | revokes access; no data deleted | POST `/disconnect` — revokes Google token, marks connection revoked | matches |

Static scan of every `ToolUsageError` and `TextContent(text=…)` literal in the handlers of all 18
Claude tools against the R1/R2 phrase sets: **all clean**, including paths no test case reaches.

---

## D-d. W3 — three mechanisms, evaluated separately

| Mechanism | Before | After | Evidence |
|---|---|---|---|
| (a) Discoverability — `tools/list` | 8 public tools; 12 widget tools absent | 18 tools: 7 model + 11 app-only; `inspect_adapt`, `record_widget_diagnostic` absent | `test_list_tools_returns_public_tools_only`, `test_tools_list_over_the_wire_is_the_claude_surface` |
| (b) Model visibility — `_meta.ui.visibility` | none set | `["app"]` app-only · `["model"]` model tools · `["model","app"]` get_priorities. Destructive model tools (create, delete-all) lack `"app"` → widget can't call them unprompted | `test_visibility_and_annotations`, `test_destructive_model_tools_are_not_widget_callable`, `test_widget_called_tools_match_app_visible_surface` |
| (c) Server-side authorization | dispatcher resolved **any** registry name | dispatcher rejects names outside the Claude surface before auth | `test_dispatcher_rejects_every_name_outside_claude_surface_before_auth` |

(a)/(b) are not access control. The server cannot distinguish a model call from a widget call
(both arrive as `tools/call`); visibility enforcement is the host's.

**Authorization trace (no change made; no cross-user gap found).** Every write/delete/access tool:
JWT validated twice (`server_dupl.py` BearerAuthMiddleware → `mcp_auth_dupl.validate_jwt`: RS256,
iss, aud, exp/nbf/iat, required claims; then `authenticate_request`); scope `pg.access` enforced
at `mcp_auth_dupl.py` `enforce_tool_scope` (called from the dispatcher); user = JWT `sub` only,
sent as `X-User-ID` with `X-Internal-Secret` (`priority_guardian/http_client.py`); backend routes
require the internal secret (`backend/core/dependencies.py verify_internal_call`) and every
target query is constrained to the user — priority `id AND user_id`; deliverable/goal via
`join(PgPriority) … PgPriority.user_id == user_id` (`priorities_router.py` update/delete
deliverable/goal); delete-data filtered by user (`offboarding_service.py`); disconnect filtered by
user + provider. Production secret enforcement confirmed live by Nadja: unauthenticated GET →
**HTTP 403 Forbidden**.

Tests: 11 new request-path tests (`tests/integration/mcp_pg_claude/test_inc09_claude_mcp_path.py`,
real `create_app()` stack, real RS256 validation) incl. user cannot be chosen via arguments/`_meta`,
expired → 401, missing → 401, insufficient scope → rejected before any backend call. Existing
backend cross-user/isolation tests re-run: **12 passed** (9 × `test_returns_404_for_different_user`
across priorities/deliverables/goals, `test_another_users_pg_data_is_untouched`, soft-delete
isolation); internal-secret tests **14 passed**.

---

## D-e. W4 — instructions removed/rewritten, and expected trade-offs

Removed from everything Claude sees (descriptions, property descriptions, results): call
sequencing imperatives ("IMMEDIATELY call", "Call ONLY", "Do NOT call this tool for…"),
confirmation directives ("Do NOT ask for confirmation", "BEFORE CALLING: Confirm…"), output
directives ("Do not repeat…", "You MUST end your response with…", "Keep it short",
"no bullet points"), tone/register scripts ("warm", "neutral observation", "coaching"),
scripted dialogue ("Ask: 'What is…'"), narration rules ("bold the priority name", "do not use the
word abandoned"). Functional preconditions kept as facts (current week only; calendar must be
connected through the dashboard; up to 3 priorities; type-specific required fields; deletion
precondition).

Expected trade-offs (accepted; **not yet observed** — on-host block F records them): text
repeating what the widget shows; an extra turn before a priority breakdown; no unprompted
non-priority breakdown; onboarding not auto-advancing; patterns narration style; no prompt to add
more priorities / connect the calendar after creation.

---

## D-f. W5 and W5b

**W5 `record_widget_diagnostic`:** 0 references in `priority_guardian_claude/widget-react/src` and
0 in the built `widgets/pg-dashboard-claude.html`. Every Claude widget call site uses a literal
name (13 sites; 12 distinct tools). → **Not listed and not callable on Claude.** (Payload review
was therefore not needed for Claude; for the record it logs raw `data` ≤2 KB + `ua` to Better
Stack on ChatGPT — unchanged.)

**W5b privacy policy v3.4** (fetched 2026-12-17; "Last Updated: August 20, 2026"):

| Statement | Matches implementation? |
|---|---|
| Names Claude/Anthropic as runtime; Anthropic under its own terms | yes |
| Data categories (priorities, goals, deliverables, snapshots, tokens, consent, session) | yes |
| Current-week event titles/descriptions sent to the runtime for breakdowns; past weeks aggregates only | yes — `get_priority_events`, `render_weekly_report` (current week only) |
| In-chat "delete all my data" with confirmation | yes — `delete_my_priority_guardian_data` + Claude's approval prompt |
| §A.8 "Ask Claude to delete a specific priority" / "disconnect your Google Calendar" | **MISMATCH** — on Claude these are widget-only (Nadja correcting in Framer) |
| §A.8 "Delete a priority" | **MISMATCH (new)** — deleting a priority **retires** it; its goals, deliverables and history are kept until delete-all or account deletion. The corrected sentence should say "retire/remove from your active priorities", or state the retention. |
| Front matter "published Nov 3, 2026" vs "Last Updated Aug 20, 2026" | inconsistency, cosmetic |
| Intro typo "with thin the Priority Guard Suite" | cosmetic |

---

## D-g. W6 — compliance table (post-change Claude surface)

Sources re-captured 2026-12-17 (`doc/Claude_Compliance/sources_raw/2026-12-17/`). Policy =
Software Directory Policy (dated Oct 27, 2026 on the HTML page); CL = Connector pre-submission
checklist; AT = app-tools; SUB = submission page.

| Requirement | Source | Status | Evidence |
|---|---|---|---|
| 1.A AUP / high-risk | Policy §1A | PASS | productivity tool; no high-risk domain |
| 1.B high-risk HITL disclosure | Policy §1B | N/A | not high-risk |
| 1.C no guardrail evasion | Policy §1C | PASS | no such behaviour; directives removed |
| 1.D privacy | Policy §1D | PASS (see W5b mismatches) | privacy policy v3.4 |
| 1.E collect only what's needed; no extraneous conversation data, even in logs | Policy §1E · CL | PASS | verbatim fields gone (`test_create_priority_claude_schema_has_no_verbatim_fields`, `…never_sends_verbatim_slots_to_backend`); inspect_adapt removed; `create_priority` logs no user text. Note: current-week event titles/descriptions are returned to Claude for breakdowns — necessary for that feature and disclosed |
| 1.F IP | Policy §1F | PASS | — |
| 1.G no memory/chat-history access; no profiles | Policy §1G | PASS | no such access |
| 2.A narrow, what + when | Policy §2A | PASS | rewritten descriptions ("Intended for / Not intended for") |
| 2.B precise match | Policy §2B | PASS after fix | all 18 checked against backend routes (table in D-c); `delete_priority` was false and is corrected |
| 2.C no conflict | Policy §2C | PASS | — |
| 2.D no coercing calls | Policy §2D · CL | PASS | no call imperatives (R2 tests); results state capabilities factually |
| 2.E–2.G | Policy | PASS | R2 tests; no hidden/encoded text |
| Describe, don't direct (descriptions AND results) | CL | PASS | `test_r2_*` (descriptions + all results), `test_shared_guidance_text_never_reaches_claude` |
| No user-words fields (rejection reason 1) | rejection notice | PASS | `test_r1_*` over whole tools/list + all results |
| Undescribed send/delete tools (rejection reason 2) | rejection notice | PASS in code (all listed with annotations) · listing disclosure PENDING | D-b → Nadja writes listing text |
| 3.A privacy policy accurate | Policy §3A | **FAIL until §A.8 edited** | W5b |
| 3.B contact · 3.C docs · 3.D test account · 3.E 3 examples | Policy §3 | UNVERIFIED | listing/portal items |
| 3.F own endpoints | Policy §3F · CL | PASS | first-party backend; connect link on priority-guard.com |
| 3.H material changes | Policy §3H | N/A now | applies after inclusion |
| 3.I design guidelines | Policy §3I | UNVERIFIED | widget unchanged this increment |
| 4.A–4.E unsupported uses | Policy §4 | PASS | none apply |
| 5.A helpful errors | Policy §5A · CL | PARTIAL | Claude create_priority + all shared tool errors are specific; dispatcher's unexpected-exception path returns generic "Something went wrong. Please try again." |
| 5.B token frugality / proportionate responses | Policy §5B · CL | **RISK** | current-week `render_weekly_report` puts all non-priority events (titles+descriptions) into Claude's content; documented `MAX_LIST_ITEMS=10` trimming is not implemented (2 known-red tests). Busy calendars → large responses. Reported, not fixed (no new features) |
| 5.C names ≤ 64 | Policy §5C | PASS | `test_visibility_and_annotations` |
| 5.D OAuth 2.0 | Policy §5D | PASS | existing |
| 5.E annotations (title, readOnlyHint, destructiveHint) | Policy §5E · CL · SUB | PASS | `test_visibility_and_annotations` (every tool) |
| 5.F Streamable HTTP | Policy §5F | PASS | stateless streamable HTTP |
| Separate read/write tools | CL | PASS | no catch-all tool |
| Every tool succeeds with valid params | CL | PASS in harness · UNVERIFIED live | 25 success paths |
| Widget-only tools listed with `visibility: ["app"]` | MCP Apps spec (⚠️SILENT in Anthropic sources) | PASS | D-d |
| Widget writes authorized server-side | AT | PASS | D-d |
| Exercise every tool in Inspector + custom connector | CL · SUB | UNVERIFIED | Nadja (§6.3) |
| Carousel screenshots, allowed link URIs | SUB | UNVERIFIED | portal; consider declaring `https://www.priority-guard.com` (connect link) |

---

## Tests

**New:** `tests/unit/mcp_pg_claude/test_inc09_claude_surface.py` (25), harness
`claude_surface_harness.py`, `tests/integration/mcp_pg_claude/test_inc09_claude_mcp_path.py` (11).
Each test's docstring states which bug would still pass it. R1/R2 phrase sets are documented at
the top of the unit file.
**Non-vacuity (mutation) checks, all reverted, tree verified clean:** re-forwarding guidance → 3
fail · reopening the dispatcher → 4 fail · restoring the verbatim description → 2 fail · app-only
tool made model-visible → 1 fails · removing deadline validation → 1 fails.

**Deliberately rewritten existing tests (they pinned behaviour this increment changes):**
`test_scaffold.py` — `test_list_tools_returns_public_tools_only`,
`test_list_tools_annotations_match_registry`, `test_non_widget_tools_have_no_meta` (known-red →
green), `test_adapter_moves_string_guidance_to_content`, `…_dict_guidance…`,
`…_handles_no_meta…`, `…_includes_data_in_content`, `…_handles_empty_data`,
`…_handles_missing_data_key`, `…_handles_non_dict_data` (all now assert guidance is NOT forwarded).
`test_claude_description_overrides.py` — `test_claude_tools_match_shared_public_visibility_set`,
`test_description_overrides_drop_coaching_markers_for_claude` (inspect_adapt entry removed),
`test_non_overridden_tools_are_byte_identical_to_shared`; **removed**
`test_schema_patches_change_only_description`, replaced by
`test_claude_schemas_cannot_drift_from_shared_validation` (covers every listed tool; removal only
via a declared map).

**Full suite vs. the 341 known-red at `166df34`:** 326 failed + 14 errors = **340**, 3379 passed. **New failures: 0.** Fixed: `test_scaffold.py::test_non_widget_tools_have_no_meta`. (An earlier run showed 2 new failures — `test_bearer_auth_parity` correlation-id tests — caused by the new integration file caching structlog loggers; fixed in that file, see Known issues. A further run was invalidated by my overlapping a second pytest session on the shared test DB, which drops all tables at session end; the clean re-run above ran alone.)

---

## D-h. OPERATIONS_PREDEPLOY / OPERATIONS_PRESUBMISSION

PREDEPLOY: read · stash list checked before/after every overwrite (unchanged) · explicit staging
only (unrelated working-tree changes left out) · no amend · PG-Claude `autoDeploy: no` read from
the API · no widget bundle or `WIDGET_URI` change · no dependency change.
PRESUBMISSION (applicable items): changed files — 0 bare `except`, 0 hardcoded production
domains, 0 secrets; `INTERNAL_API_SECRET` enforced in production (live 403, Nadja). ChatGPT-only
items (ui.domain origin, redirect_domains, text scaling, ChatGPT smoke test) N/A. Render `ENV`,
latency under load, post-deploy smoke test: Nadja / on-host.

---

## Known issues — deferred (not in Inc 09, per decision)

**H1 — tool ids steer requests to other backend routes (self-only).** Shared widget handlers
interpolate ids into backend paths without validation:
`update_priority.py:137`, `delete_priority.py:100`, `add_deliverable.py:100`,
`update_deliverable.py:110`, `delete_deliverable.py:100`, `add_goal.py:100`, `update_goal.py:106`,
`delete_goal.py:99`. httpx resolves `../` (verified: `goal_id="../../clarity/x"` →
`/api/clarity/x`). The request still carries the caller's own `X-User-ID` and the internal
secret, so every route checked stays scoped to the caller. Reachable: POST routes that accept the
tool's fixed body (e.g. the unauthenticated Focused admin endpoint). Routes requiring a specific
body (e.g. `/reconcile-user`: `jwt_user_id`, `openai_subject`) reject the fixed bodies with 422;
PUT/DELETE tools cannot reach POST-only routes. **Unverified:** whether `/delete-data` accepts an
arbitrary POST body. Live on ChatGPT and Claude. Fix shape: UUID-validate ids before building
paths, across every handler that builds a URL from a tool argument (completeness to be proven).

**Focused admin endpoint without auth.** `backend/apps/focused/routers/admin_router.py:20`
(`POST /api/focused/admin/clean_eventdescr`, mounted `backend/main.py:368`) — runs the 72-hour
description cleanup early, all users. Separate ticket: unmount the router. Not exercised against
production.

**Response size (Policy 5.B).** See W6 row 5.B.

**Test fragility (pre-existing class).** Tests that capture logs with `structlog.testing` silently
capture nothing if a module logger was cached earlier in the run (same mechanism as the 6
known-red `test_resource_uri_sanitisation` tests). The new integration file disables logger
caching for its own duration and restores the config, after it was found to turn two
`test_bearer_auth_parity` tests red in the full run.

---

## D-j. Not verified

- Anything on a live host: tool list in Claude, widget CRUD with app-only listing, model not
  calling app-only tools, approval prompts, fabricated-input runs (all §6.3 — script:
  `inc_09_manual_onhost_tests.md`).
- That Claude's host enforces `_meta.ui.visibility` (hides app-only tools from the model; rejects
  widget calls to model-only tools) — spec says it must; no Anthropic page says it does.
- Backend ownership queries were traced by reading code and by existing integration tests; no
  cross-user test exists for `/disconnect`, `/google/*`, `/snapshots/ensure`,
  `/calendar/time-allocation` (they take no record id; user comes from the header only).
- Deployed env values other than the internal secret (`ENV`, `PG_CLAUDE_AUDIENCE/ISSUER`).
- Google connect callback (`/auth/google/start` + callback) user binding.
- Canonical doc rows sourced only from authentication, design-guidelines, transparent-theming,
  cross-compatibility, instance-supersession, lazy-authentication, submission, testing — these
  pages changed since August and their rows were **not** re-verified against the December bytes
  (flagged in the doc).
- Raw December captures are fetch-only (not paste-corroborated); the policy's "Oct 27, 2026" date is
  from the HTML page only.
- Files read for this increment: all files listed in briefing §0 except
  `doc/ADR/ADR_008_data_ownership_and_deletion_model.md`,
  `doc/legal/pg_data_retention_and_permission_surface.md`,
  `doc/Claude_Compliance/MCP_TOOLDESCR_COMPLIANCE.md` and
  `doc/Claude_Compliance/audit results/PG_CLAUDE_MCP_TOOL_AUDIT_2026-08-24.md`, which I did
  **not** read in full; the canonical doc was read in its header, §1–§5 and §8 structure, not
  every row.
