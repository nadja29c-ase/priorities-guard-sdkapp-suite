# Increment Briefing: Inc B — MindSort AI · Claude: full final audit, production readiness, clean-up, resubmission package

**Date:** 2026-12-21
**App:** MindSort AI · Claude (`mcp_server/mindsort_claude/`) + the shared MindSort code it runs (`mcp_server/clarity/`) + the backend parts it depends on (`backend/apps/clarity`, OAuth, persistence)
**Live in production:** `30ed5ba` (Inc A + follow-up), deployed 2026-12-21 12:31 UTC, verified by owner in claude.ai
**Goal:** MindSort AI · Claude passes the Claude Directory on resubmission. Nothing known is left open.

**Scope rule — FULL, not partial (owner decision):** every finding ends in exactly one of three states, recorded in the report: **fixed** (with commit hash), **decided by owner** (with the decision), or **not applicable** (with the reason). Nothing is deferred silently. "Candidate for later" is not an allowed end state unless the owner decided it.

---

## 0. Context you must not re-derive

- Rejection 2026-12-16: "Tool requires the user's exact words" (Policy §1.E). Fixed by Inc A (`c227427`, `3e083c4`, `30ed5ba`), live.
- PG-Claude passed review with the Inc 09 pattern (no `assistant_guidance` on Claude, facts from structured fields). MindSort now uses the same pattern (`claude_result_facts_dupl.py`).
- The "Results are displayed to the user in an interactive widget, do not repeat them" line is added by the claude.ai host to widget tools, not by our server. Not a finding.
- Known limitation (accepted): preconditions (completion booleans, user-named priorities) are model-reported, not server-verifiable.
- MindSort·ChatGPT is neither live nor in review. Shared changes are allowed where a finding requires them; state the ChatGPT impact for each one.

- **Correction 2026-12-22 (OAuth path):** MindSort-Claude signs in through the root authorization server — protected-resource metadata `authorization_servers: ["https://www.priority-guard.com"]`, endpoints `https://www.priority-guard.com/oauth/pg/*`, scope `clarity.write` (ADR_005 Shape #3). `/oauth/mindsort/*` belongs to MindSort-OpenAI (Shape #2) and is not on the Claude path. The `/oauth/*` proxy routes on the MCP host are live but unused (audit F26).

## 1. Read first (canonical guidance — read fresh)

**Anthropic, current versions. Re-fetch, don't rely on the August captures.** Directory Policy, Directory Terms, connector pre-submission checklist (review criteria), submission guide, app-tools / MCP Apps docs, design guidelines, authentication, testing. `CLAUDE_COMPLIANCE_REQUIREMENTS_CANONICAL.md` marks several sources as **UNVERIFIED against the December bytes**. Re-verify every row that cites them, and update the doc: row status, current citation, date.

**Repo:**
- `doc/Claude_Compliance/CLAUDE_COMPLIANCE_REQUIREMENTS_CANONICAL.md`, `MCP_TOOLDESCR_COMPLIANCE.md` (v3 method)
- `doc/Claude_Compliance/audit results/MINDSORT_CLAUDE_MCP_TOOL_AUDIT_2026-08-24.md` (method reference; the new audit replaces it, it does not extend it)
- `doc/structural_guideline_claude_vs_openai_MindSortAI.md`, `doc/structural_guideline_claude_vs_openai.md`
- `doc/OPERATIONS_PRESUBMISSION.md`, `OPERATIONS_PREDEPLOY.md` (before ANY commit), `OPERATIONS_USERDATA_ERASURE.md`, `OPERATIONS_MIGRATIONS.md`
- `doc/legal/pg_data_retention_and_permission_surface.md` (pattern for a per-app retention and permission surface)
- `doc/Shared_Backend_Architecture_Data_Flow_Storage_Strategy.md`, `doc/Data_Retention_Strategy_Shared_Backend.csv` (both predate MindSort and Claude: report contradictions, don't follow them)
- `doc/pg_doc/INVESTIGATION_PG_CLAUDE_MCP_400_2026-12-17.md` (protocol-version 400s)
- `Clarity_known_limitations.md`, the Inc A briefing and report

**Not in the repo (ask the owner, don't guess):** the published privacy policy (EN + DE; URL), the Terms of Service, the "Shared Backend Data Retention Strategy v1.0" PDF, the Scalability & TAM doc, the current directory listing content (name, description, example prompts, screenshots, support/privacy URLs). Request each at the start. If one isn't available, record it as missing canonical input and state what that leaves unverified.

STOP rule: if a canonical doc contradicts the code or current Anthropic text, stop and report with a proposed fix. Don't work around it.

## 2. Phases (each phase ends with a report and a commit hash)

**Phase 1 — Audit (no code changes).** Produce `doc/Claude_Compliance/audit results/MINDSORT_CLAUDE_FINAL_AUDIT_2026-12.md`: every requirement, its evidence, and its verdict. Include the explicit list of every file read in full. The project rule applies: for a compliance assessment, read the WHOLE relevant codebase, not samples. If you couldn't read something, say so.
**Phase 2 — Fixes** for every finding, after the owner decides the decision points (§8).
**Phase 3 — Final verification and submission package** (§7).

## 3. Workstream A — Full compliance audit (every Claude-visible surface)

Audit against the current Directory Policy (all of §1–§5, incl. §1.B high-risk, §1.D–§1.G data, §2.A–§2.G instructions, §3.A privacy policy, §3.H material changes, §4, §5.E annotations), the pre-submission checklist (every item), and the MCP Apps / app-tools rules. Surfaces:

1. **`tools/list`**, captured three ways: source, authenticated raw wire (production), and host-exposed in claude.ai (the owner can paste it). Check names, titles, descriptions, every schema property description, `required`, annotations (`readOnlyHint`, `destructiveHint`, `openWorldHint` — accurate for each tool?), `_meta`.
2. **Every result path of all 6 tools**, success AND every error branch: facts text, handler `content` text, `structuredContent` (what the widget gets), `_meta`. Trace each branch through the code. Nothing instructional, no user-authored text outside the `<board_data>` boundary, no OpenAI-only keys.
3. **Resources / widget (MCP App):** the resource, CSP/domains, UI copy, model-visible vs UI-only payloads, any widget-initiated tool calls (APP1/APP2 rows), behaviour when the widget isn't rendered.
4. **Prompts, resources list, server instructions:** whatever the server advertises, even if empty.
5. **OAuth / discovery / transport:** every A-row in the canonical doc (PKCE S256, resource indicators, audience, DCR, token validation, scope enforcement, Origin validation, CORS), the 401 + `WWW-Authenticate` behaviour, and HTTP status behaviour. **Read-only audit: the ADR_005 lock still applies.** Any change here is a decision point (§8).
6. **Data minimisation in practice (§1.E, §1.G):** what the server receives, stores, logs (structlog fields, Render logs, Better Stack) and forwards, per tool. Confirm no conversation text beyond what each tool needs. Note: `thought_items` and `cluster_name` are user content the tool needs for its job. Confirm nothing beyond that.
7. **Listing content** (from the owner): description accurate to the functionality (§2.B), no claims the code doesn't back up, privacy policy and support links valid, example prompts consistent with the tools.
8. **Re-verify the Inc A claims independently.** No verbatim, "exact", or "own words" wording anywhere Claude can see. Guard D present. Guidance never forwarded.

## 4. Workstream B — Privacy policy and data retention (GDPR)

1. **Inventory from the code:** every MindSort data item stored (table `clarity_clusters` and its columns, incl. clusters JSON, priorities with free-text `reason`, `thoughts_exhausted`, `correctly_clustered`, `content_hash`, timestamps), identity data (`core_users`, OAuth tables used by MindSort-Claude), logs, and processors (Render, Better Stack, Anthropic as host).
2. **Compare with the published privacy policy (EN + DE):** what's collected, purpose, legal basis, retention period, deletion routes (`delete_my_data`, account deletion via mindsort@priority-guard.com, the 6-month inactivity cleanup), processors, international transfers. Every gap is a finding, with the exact proposed wording. **The owner changes the published policy; you don't.**
3. **Verify the retention controls exist in code, not just in docs:** does the inactivity cleanup actually cover `clarity_clusters`? Does `delete_my_data` delete everything the policy says it deletes (incl. history/snapshots)? Find the code and the schedule/cron, and show the evidence.
4. **Update the retention artifacts:** add the `clarity_clusters` and MindSort-Claude rows to the retention table (Claude Code can't edit Drive: produce the rows and the owner pastes them, or the owner decides the repo copy becomes canonical — decision point §8). Create `doc/legal/mindsort_data_retention_and_permission_surface.md` following the PG pattern.

## 5. Workstream C — Production readiness (increment → product → suite context)

1. **Scalability** against the Scalability & TAM doc: Render plan/instance size, workers/concurrency, DB connection pooling, HTTP client reuse and timeouts, JWKS cache, payload size bounds (the adapter's 40k projection), behaviour at the expected user scale. State the assumptions.
2. **Load and latency:** baseline from production logs (`tool.timing` p50/p95/max per tool over the available window). Then a load test. **Target and volume are a decision point (§8). Never load-test production without explicit approval.** Report the error rate and latency under load against stated targets.
3. **The protocol-version 400s** (`mcp` 1.12.4 rejects Claude's newer `MCP-Protocol-Version`; ~33% of requests 400 on PG-Claude per the 12-17 investigation). Measure the rate on MindSort-Claude. Assess the directory health-badge risk. The fix (an `mcp` upgrade) touches the shared `poetry.lock` for ALL services → decision point (§8), with a cross-service test and deploy plan.
4. **Error handling and resilience:** backend down, DB timeout, JWKS failure, malformed input — trace each and confirm the user-facing result is truthful and nothing is half-saved.
5. **Observability:** the events needed to diagnose production issues exist and contain no user content.
6. **Security:** secrets handling, dependency versions with known CVEs, Origin/CORS posture, rate limiting (present or not, and the risk).

## 6. Workstream D — Clean-up (all of it)

1. `mcp_server/clarity/tests/test_www_authenticate.py` imports the non-existent `build_unauthorized_error`. Find out WHY (renamed? behaviour removed?) before deciding: fix the test against the current function, or remove it if its behaviour is covered elsewhere (prove that coverage). After this, the suite must collect without `--continue-on-collection-errors`.
2. `CLARITY_CLAUDE_INTERNAL_API_SECRET` is read in `mindsort_claude/config.py:269` and used nowhere. Decide with evidence: remove it, or wire persistence to the Claude namespace. Config surface → decision point (§8).
3. Two backend URLs for one backend (`CLARITY_BACKEND_URL` for persistence, `CLARITY_CLAUDE_BACKEND_URL` for OAuth proxying). A mismatch would break one path silently. Propose the fix (single source, or a boot-time equality guard) → decision point (§8).
4. `TOOL_SCOPES` contains `save_board`, which has no tool (audit finding F). Remove it, or show why it must stay.
5. The 3 known-red MindSort-Claude shim tests: root-cause each and fix it, or document it as obsolete with evidence. Also triage every MindSort-related test in the 326/15 known-red set.
6. **Outdated docs:** update the MindSort structural guideline (pre-implementation wording; §4 adapter; §7 "zero touches to clarity/"), the testing baseline doc (replace with the 1749b77 + Inc A numbers and the correct collection command), the canonical requirements doc (December re-verification), `DUPL_DIVERGENCE_SWEEP` (add `claude_result_facts_dupl.py` and the new override sections), README, and the Inc A report status. The Drive docs: produce the updated text for the owner, or the decision in §8.
7. Run the DUPL divergence check for every `_dupl` file Inc A touched against its source.

## 7. Workstream E — Final verification and submission package

1. Full regression: `tests` + `mcp_server`, with known-red unchanged or reduced and zero new failures. Report the exact counts.
2. Functional record: S1–S8 results (owner runs in claude.ai), recorded in the test script with dates and the deployed commit.
3. `OPERATIONS_PRESUBMISSION.md`: run every item and record the evidence.
4. Deployed-commit verification: the Render live deploy equals the final reviewed hash. `tools/list` on the wire equals the source at that hash.
5. Change note for the resubmission (based on `1fd622d`): what changed since the rejected version, accurate to the final hash.
6. Listing review: the final text the owner pastes into the portal, consistent with the tools and the privacy policy.
7. §3.H: list every material change since the last submitted version (tools, descriptions, data practices).

## 8. Decision points — stop and ask, with a recommendation and its trade-offs

- OAuth/config changes (ADR_005 lock): any A-row finding, the secret (D2), the backend URL (D3)
- `mcp` SDK upgrade for the protocol-version 400s (shared `poetry.lock`, all services)
- Load test target and volume
- Privacy policy wording changes (the owner publishes them)
- Where the canonical retention docs live (Drive vs repo)
- Any shared `clarity/` change that alters ChatGPT behaviour
- Any finding where the fix would change the MindSort user flow

## 9. Constraints

- Copy and adjust, never rewrite: follow the PG Inc 09 / PG audit patterns and the existing `_dupl` annotations.
- No new data collected or stored. Retention unchanged or stricter.
- Deploy gate: pushing to `main` deploys MindSort-Claude automatically. Push only after the owner has reviewed the hash. Work on a feature branch.
- Every claim verifiable via `git show <hash>:<path>`. Every round ends with a commit hash. Uncommitted work is not done.

## 10. Tests

**Unit:** every code fix gets a test that fails without the fix (show the mutation check). For each new test, state which bug would still pass it.
**Integration:** authenticated `tools/list` on the wire equals the source; the 401 + `WWW-Authenticate` contract; persist → retrieve → delete round trip, incl. the retention/deletion paths verified in §4; the load test (owner-approved target).
**Functional (owner, claude.ai):** S1–S8 on the final deployed hash.

## 11. Definition of done

- The Phase 1 audit doc is complete. Every finding is in one of the three end states (fixed / decided / not applicable).
- Workstreams A–E are complete, with evidence. Decision points were raised explicitly, not buried.
- The final hash is reviewed by the owner, deployed, and verified live.
- The submission package is ready: change note, listing text, presubmission checklist.
- An explicit list of what you did NOT verify, and why.
