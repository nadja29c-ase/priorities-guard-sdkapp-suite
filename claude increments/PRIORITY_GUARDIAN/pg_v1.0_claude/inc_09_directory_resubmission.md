# Increment 09 — PG Claude: Anthropic Directory Resubmission

**Surface:** Priority Guardian **Claude** MCP server only (`mcp_server/priority_guardian_claude/`).
**Primary objective:** Pass Anthropic's Connectors Directory review on resubmission — the full review, not only the three previous rejection reasons.
**Out of scope:** ChatGPT surface behavior, MindSort AI (separate increment), new features, speculative safeguards (incl. a widget "propose → confirm" flow), refactoring beyond what compliance requires.
**Date:** 2026-12-17

---

## 0. Read before starting (mandatory)

1. `CLAUDE.md`
2. `doc/Claude_Compliance/CLAUDE_COMPLIANCE_REQUIREMENTS_CANONICAL.md` — **known stale** (sources captured 2026-08-04). Section 3 below supersedes it where they conflict. Updating it is part of this increment (§4 W7).
3. `doc/structural_guideline_claude_vs_openai.md`
4. `doc/Claude_Compliance/MCP_TOOLDESCR_COMPLIANCE.md` and `doc/Claude_Compliance/audit results/PG_CLAUDE_MCP_TOOL_AUDIT_2026-08-24.md`
5. `doc/DUPL_DIVERGENCE_SWEEP_2026-08-09.md` — the `_dupl` files are NOT copies; read the actual code.
6. `doc/ADR/ADR_008_data_ownership_and_deletion_model.md` and any ADR touching tool visibility / widget tools.
7. `doc/legal/pg_data_retention_and_permission_surface.md`
8. `doc/OPERATIONS_PREDEPLOY.md` — **before any commit**. `doc/OPERATIONS_PRESUBMISSION.md` — **before declaring done**. Check both for additional tasks.

---

## 1. Background — why this increment exists

The Claude listing `priority-guardian` was rejected automatically on 2026-12-16 ("breaks the directory policy or terms"). Reasons, verbatim:

1. **Tool requires the user's exact words:** "A tool that does a real job in your submission has a required field for the user's own messages, copied word for word. This shows in the field's description in the tool schema, with wording such as 'exact' or 'do not paraphrase'. Remove that field, or have it ask only for what the tool needs to do its job and not for the user's own words."
2. **Undescribed server tools that send or delete:** "A bundled or unlisted server in your plugin brings tools that send, publish, delete, pay or change access, and your README, manifest and component descriptions do not describe them."
3. **Listing checked as a small plugin:** plugin.json (name/slug, one-liner, author, links), README.md (description), .mcp.json (server address). For a *connector* submission these are generated from the portal listing fields — **no files are to be added to the repo for this.**

Resubmission re-runs **every** automated check. This increment therefore also covers the other high-risk findings from the 2026-12-17 requirements refresh (§3).

### Why the verbatim fields exist (understand before removing)
They were introduced on ChatGPT because the model invented user input and called `create_priority` without actually asking the user. The fields are a behavioral gate only — `create_priority` never sends them to the backend; `inspect_adapt` persists nothing. On Claude they must go. Agreed mitigation for fabricated input on Claude: Claude's native tool-approval prompt (`destructiveHint=True` on `create_priority`, already set via override) + factual precondition statements in the description. A stronger widget-confirmation flow is **explicitly out of scope** unless the on-host test in §6.3 fails its critical criterion.

---

## 2. Verified current state (Claude's review, working tree, 2026-12-17 — re-verify against HEAD)

- `tools_list_dupl.py::list_tools_for_claude` lists only `visibility == "public"` tools. Claude overrides exist for descriptions, schema *property descriptions only* (enforced by `test_schema_patches_preserve_validation`), `readOnlyHint`, `destructiveHint`.
- `create_priority` (Claude schema): requires `user_priority_name_verbatim`, `user_priority_type_verbatim`; flexible path requires `user_goal_verbatim` at handler level. `user_priority_name_verbatim` description is still unpatched ("Copy-paste user's exact words…"). The Claude description override still says "user's exact words". Provenance error guidance strings (`GUIDANCE_EMPTY_*_VERBATIM`) instruct the model to store the user's "exact answer".
- `inspect_adapt`: requires `user_reflection_verbatim`, `user_action_verbatim`; persists nothing; echoes input back.
- `handlers/tools_dupl.py::call_tool_request` resolves names against the **full** `TOOL_REGISTRY` with no visibility check → all 12 private widget tools are callable through the Claude `/mcp` endpoint while absent from `tools/list`.
- Claude widget (`widget-react/src/App.tsx`, `components/ConnectionStatus.tsx`) calls via `callServerTool`: `get_priorities`, `add_priority`, `update_priority`, `delete_priority`, `add_deliverable`, `update_deliverable`, `delete_deliverable`, `add_goal`, `update_goal`, `delete_goal`, `connect_google_calendar`, `disconnect_google_calendar`. `record_widget_diagnostic` was **not** seen in those two files (other components not checked).
- `response_adapter_dupl.py::adapt_tool_result` prepends `assistant_guidance` (behavioral instructions) to the Claude-visible `content` text.
- Shared descriptions used unchanged on Claude contain behavioral directives (e.g. `get_priorities`, `get_patterns`, `onboarding_calendar_setup` partially overridden; `delete_my_priority_guardian_data` "BEFORE CALLING…/Do NOT call…"). Many `assistant_guidance` strings contain directives such as "IMMEDIATELY call…", "Do NOT ask for confirmation", "You MUST end your response with…", tone scripts.
- Privacy policy (live, `fulfilling-productivity.com/pg-privacy-policy`, v3.4, updated 2026-08-20) covers Claude/Anthropic, deletion, current-week event data sent to the runtime. **No change planned (D5 = verification only).**

---

## 3. Current requirements (refresh 2026-12-17) — authoritative for this increment

Sources (official): Software Directory Policy (reissued **2026-10-27**) https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy · Directory Terms (2026-03-16, unchanged) https://support.claude.com/en/articles/13145338-anthropic-software-directory-terms · Publish https://claude.com/docs/directory/publish · Submission https://claude.com/docs/connectors/building/submission · Pre-submission checklist (formerly review-criteria) https://claude.com/docs/connectors/building/review-criteria · App tools https://claude.com/docs/connectors/building/mcp-apps/app-tools · Design guidelines https://claude.com/docs/connectors/building/mcp-apps/design-guidelines · Plugin pre-submission checklist / security scan https://claude.com/docs/plugins/pre-submission-checklist · MCP Apps spec (ext-apps 2026-01-26) https://github.com/modelcontextprotocol/ext-apps/blob/main/specification/2026-01-26/apps.mdx

Requirements relevant to code:

- **R1 Data minimization** (Policy 1.E/1.G; checklist "don't collect conversation data beyond what the tool needs"): no input field may request the user's own messages verbatim. No description/schema/error text may use "exact", "verbatim", "copy-paste", "do not paraphrase", "preserve the user's wording", "pass it unchanged" or equivalents to request user wording.
- **R2 Descriptions describe what the tool does, not how Claude should behave** (checklist "Avoid prompt-injection patterns"; Policy 2.A–2.G). Applies to tool descriptions, schema property descriptions, **and tool results**. Policy 2.B: descriptions must precisely match actual functionality.
- **R3 Annotations** (Policy 5.E; checklist): every tool has `title`; `readOnlyHint: true` for read-only; `destructiveHint: true` for tools that modify or delete data. "Read-only tools can run without per-call confirmation, and destructive tools always prompt."
- **R4 App-only tools are listed, not hidden** (MCP Apps spec): widget-only tools appear in `tools/list` with `_meta.ui.visibility: ["app"]`; hosts hide them from the model and MUST reject app calls to tools whose visibility lacks `"app"`. No Anthropic page confirms Claude permits widget calls to tools **absent** from `tools/list` — do not rely on it.
- **R5 Widget calls have no approval prompt** (app-tools page: "When your view calls your own server's tools with `app.callServerTool`, the user doesn't see the prompt"). Server-side authorization is the only control for widget-invoked writes/deletes.
- **R6 Disclosure** of everything that sends / publishes / deletes / pays / changes access, in plain words, in the listing description (functions as README). Handled by Claude/Nadja from your capability inventory (§5 deliverable D-b).
- **R7 Functional quality:** actionable errors, proportionate response sizes; separate read and write tools; names ≤ 64 chars.

---

## 4. Workstreams and requirements

### W1 — Exhaustive verbatim audit and removal (D1) — mandatory
- Audit **every tool registered in `TOOL_REGISTRY` and every tool callable through the Claude `/mcp` endpoint** (not only model-visible ones): input schemas (all nesting levels), top-level descriptions, property descriptions, validation/provenance error texts, `assistant_guidance`, `content` text and any other result text reachable on Claude.
- On the Claude surface: remove all user-wording/verbatim requirements (R1). `create_priority` must accept and validate calls based on the functional fields only (name, type, and type-specific fields per existing backend rules). Functional validation and its error clarity must be preserved.
- Preconditions that guard against fabricated input stay, phrased as **facts about the tool's requirements**, not as directives to the model (R2). Example of the intended register (wording is yours): "Requires a priority name and type that the user has provided."
- ChatGPT surface: **unchanged** (published app; its verbatim gate stays).
- Note: the existing invariant "Claude schema patches change descriptions only" (`test_schema_patches_preserve_validation`) will no longer hold for `create_priority`. Replace it with an invariant that still guarantees the Claude schema cannot silently drift from shared validation rules for every field that remains. Document the change and its reason where the invariant is documented.

### W2 — Remove `inspect_adapt` from Claude (D2) — approved
- Not listed in Claude `tools/list`, and calls to it through the Claude endpoint are rejected.
- ChatGPT unchanged.

### W3 — Tool visibility, annotations, authorization (D3) — mandatory
- Every tool the Claude widget calls is declared in Claude `tools/list` as app-only (R4) with correct `title`, `readOnlyHint`, `destructiveHint` (R3). Tools neither the model nor the Claude widget needs are **not callable** through the Claude endpoint (closes the dispatcher's "any registry name" path for Claude).
- **Three mechanisms — evaluate each separately and report:** (a) discoverability (`tools/list`), (b) model visibility (`_meta.ui.visibility`), (c) server-side authorization (dispatcher + backend). (a)/(b) are not access control.
- **Authorization verification (verify, do not change unless a gap is proven):** for every write/delete/access-changing tool reachable on Claude, verify end-to-end (MCP handler → backend route → service/query) that: the JWT is validated, the required scope is enforced, and the target record (priority, goal, deliverable, calendar connection) is constrained to the token's user. **If a gap is found: stop, report evidence (file:line, request path, reproduction), propose the fix, wait for approval.**
- Existing confirmation UI in the widget (delete, disconnect) stays. Editing in the widget stays.

### W4 — Noncompliant behavioral instructions (D4) — included
- On Claude: tool descriptions, property descriptions and everything placed into Claude-visible results contain **what the tool does, its inputs/outputs, factual preconditions and factual state** — not directives about conversation behavior, tone, scripted dialogue, call sequencing imperatives ("IMMEDIATELY call", "Do NOT ask for confirmation", "You MUST end your response…", "No user confirmation needed"), or what Claude should say.
- Functional prerequisites and validation must be **preserved**, expressed factually (e.g. "Returns events for the current week only", "Requires a connected Google Calendar", "The dashboard widget displays these priorities").
- Scope: Claude tool overrides and `response_adapter_dupl.py` behavior on Claude. Shared handlers and the ChatGPT adapter/output stay unchanged.
- Expect regressions in conversational quality on Claude (e.g. widget content being repeated in text, breakdown flow needing an extra user turn). These are accepted trade-offs; list each observed one in the report. Do not reintroduce directives to compensate.

### W5 — `record_widget_diagnostic` — investigate; change only if justified
- Determine whether **any** Claude widget component, bundled build output (`widget-react` build, `widgets/pg-dashboard-claude.html`) or shared dependency invokes it.
- Compare its actual logged payload (`data` object, `ua`, `user_id_prefix`, correlation id) against `doc/legal/pg_data_retention_and_permission_surface.md` and the Data Retention Strategy.
- If not used on Claude: not listed and not callable on Claude. If used: it must be listed per R4 with correct annotations and its payload must be justified against R1 — report before deciding.

### W5b — Privacy policy (D5) — verification only
- Verify that the live PG privacy policy v3.4 statements match the implementation after this increment (data categories, Claude identification, current-week event data sent to the runtime, deletion paths incl. `delete_my_priority_guardian_data`, retention). Report mismatches; do **not** edit the policy.

### W6 — Full pre-submission compliance audit — mandatory
- Audit the post-change Claude surface against **every** requirement in §3 and in the official pre-submission checklist (fetch the live page; if you cannot fetch, say so and list what Nadja must fetch for you). Produce a requirement-by-requirement table: requirement · source URL · status (PASS/FAIL/N/A/UNVERIFIED) · evidence (file:line or test name).
- Read **all** files in scope; do not skim. State explicitly any file you did not read.

### W7 — Living artifact update — mandatory
- Update `CLAUDE_COMPLIANCE_REQUIREMENTS_CANONICAL.md` with the §3 requirements and sources, dated, with superseded statements struck rather than silently deleted. Update `sources_raw/MANIFEST.json` for any source you re-fetch. Flag anything in the doc you could not verify.

---

## 5. Constraints

- **Implementation approach — copy and adjust, never rewrite.** Use the existing Claude override pattern; do not restructure shared tools or the shared registry. Shared handler changes are allowed only if strictly needed for W1/W2 and must be provably behavior-neutral for ChatGPT.
- ChatGPT surface (`mcp_server/priority_guardian/`): `tools/list` output and tool results **byte-identical** before/after.
- No new features. No widget confirmation flow. No MindSort changes.
- Production-readiness at increment scope: no new latency on tool calls beyond noise; no new DB writes; no logging of user-authored text; GDPR/retention unchanged or better; existing security behavior (A22 auth middleware, body limits, origin validation) untouched.
- Adjacent issues found: **report, do not fix.**

---

## 6. Tests

### 6.1 Unit tests
- Claude `tools/list`: no schema/description at any nesting level contains the R1 phrase set (case-insensitive) — test runs over **all** listed tools, so new tools are covered automatically.
- Claude `tools/list`: no description contains the R2 directive phrase set defined by you (document the list); same test over Claude-visible result texts for every tool's success and error paths (fixtures).
- `create_priority` on Claude: valid deadline and flexible calls succeed without any verbatim field; each missing functional field yields a clear, factual error.
- `inspect_adapt` absent from Claude `tools/list` and rejected by the Claude dispatcher.
- Every widget-called tool is listed with `_meta.ui.visibility == ["app"]`, a `title`, and correct `readOnlyHint`/`destructiveHint`; every write/delete tool has `destructiveHint: true`; every read-only tool `readOnlyHint: true`.
- Claude dispatcher rejects any tool name not in the Claude-callable set.
- Replacement for `test_schema_patches_preserve_validation` (see W1).
- ChatGPT: snapshot test asserting `list_tools()` output and representative tool results are byte-identical to the pre-increment baseline (capture baseline at HEAD before changing anything).
- For each test, state which bug would still pass it.

### 6.2 Integration tests
- Authorization (W3): for each write/delete/access-changing tool reachable on Claude, cross-user attempts (user A's token, user B's record id) are rejected; missing/insufficient scope rejected; expired token → 401 at middleware (existing A22 behavior unchanged).
- Full Claude `/mcp` request path (middleware stack → dispatcher → handler → backend) for `create_priority`, one widget write, one widget delete, `delete_my_priority_guardian_data`.
- Run the existing suite; report baseline vs. after.

### 6.3 Manual on-host tests (Nadja executes on dev deployment; you write the script)
- Widget CRUD on Claude still works after tools are listed as app-only (desktop + mobile).
- Model cannot see app-only tools (ask Claude to delete a goal directly; it must not call `delete_goal`).
- **Fabricated-input test** (8–10 scripted onboarding conversations with vague users, with Claude approval set to "Always ask" and to "Always allow"). Record per run:
  - (a) model *proposes* invented priority data → soft finding;
  - (b) invented data is *persisted without user confirmation* → **critical failure**; only this would justify the out-of-scope widget-confirmation flow (separate decision).
- Native approval prompt for `create_priority` and `delete_my_priority_guardian_data` appears under "Always ask".

---

## 7. Deliverables

- D-a: Commit hash(es) for every round. Uncommitted work is not done. Reviews are performed against `git show <hash>:<path>`.
- D-b: **Capability inventory** for the listing disclosure: every tool callable on Claude · visibility · annotations · what it does in plain words · whether it sends / publishes / deletes / pays / changes access (explicit yes/no per category) · external systems touched (Google Calendar read; Google token revocation).
- D-c: W1 audit table (tool · location · finding · action) — including tools with no findings.
- D-d: W3 three-mechanism report + authorization verification evidence.
- D-e: W4 list of removed/rewritten instructions and observed conversational trade-offs.
- D-f: W5 investigation result; W5b privacy-policy verification result.
- D-g: W6 compliance table.
- D-h: OPERATIONS_PREDEPLOY / OPERATIONS_PRESUBMISSION checklist results.
- D-i: Manual test script for §6.3.
- D-j: **Explicit list of what you did NOT verify.**
- Deployment verification (after Nadja deploys): deployed SHA on Render matches the reviewed commit; live Claude `tools/list` fetched and compared against D-b.
