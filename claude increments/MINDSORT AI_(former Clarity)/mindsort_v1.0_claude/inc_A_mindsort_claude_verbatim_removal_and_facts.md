# Increment Briefing: Inc A — MindSort AI · Claude: remove verbatim fields, replace assistant_guidance with workflow facts

**Date:** 2026-12-20
**App:** MindSort AI · Claude (`mcp_server/mindsort_claude/`) + shared MindSort tools (`mcp_server/clarity/tools/`)
**Trigger:** Claude Directory rejection (automated, ~2026-12-16)
**Follow-up:** Inc B (full audit, production-readiness verification, resubmission). Inc B is the final verification gate. Known compliance requirements apply in THIS increment from the start.

---

## 0. Rejection notice (verbatim, the binding requirement)

> "Tool requires the user's exact words: A tool that does a real job in your submission has a required field for the user's own messages, copied word for word. This shows in the field's description in the tool schema, with wording such as 'exact' or 'do not paraphrase'. Remove that field, or have it ask only for what the tool needs to do its job and not for the user's own words. Then submit a new version that says what changed."

Governing policy: Anthropic Software Directory Policy **§1.E**: only collect data from the user's context that is necessary for the function, and no extraneous conversation data "even for logging purposes". It applies whether or not the data is stored. Already captured as row R6b in `doc/Claude_Compliance/CLAUDE_COMPLIANCE_REQUIREMENTS_CANONICAL.md`.

Offending fields (live, required, `minLength: 1`):
- `organize_thoughts.user_thoughts_exhausted_verbatim`
- `start_prioritization_flow.user_prioritization_criterion_verbatim`
- `start_prioritization_flow.user_priorities_verbatim`

## 1. Read first (canonical guidance — read fresh, flag anything outdated or contradicting the code)

Claude side:
- `doc/Claude_Compliance/CLAUDE_COMPLIANCE_REQUIREMENTS_CANONICAL.md` (incl. Dec 2026 renumbering, R6b)
- `doc/Claude_Compliance/MCP_TOOLDESCR_COMPLIANCE.md`
- `doc/structural_guideline_claude_vs_openai_MindSortAI.md` and `doc/structural_guideline_claude_vs_openai.md`
- `doc/Claude_Compliance/audit results/MINDSORT_CLAUDE_MCP_TOOL_AUDIT_2026-08-24.md` (this increment closes findings A, C, D for the Claude surface)

Precedent, the pattern to copy:
- PG Inc 09 (W4), verified at `b006d29`: `mcp_server/priority_guardian_claude/response_adapter_dupl.py` and `claude_result_facts.py`. On Claude, `assistant_guidance` is never forwarded. Claude reads facts derived only from structured, non-text fields. PG-Claude was approved after resubmission and is live in production (confirmed by owner 2026-12-20), with this pattern.

Shared / ops:
- Shared Backend — Architecture, Data Flow, Storage Strategy (project KB); Data Retention Strategy
- `doc/OPERATIONS_PREDEPLOY.md` before ANY commit; `doc/OPERATIONS_PRESUBMISSION.md` (informs Inc B, but read it now so nothing here conflicts)
- Testing baseline doc (current known-red set)

If any of these is missing, unreadable or contradicts the code: STOP and report it with a proposed fix. Do not silently work around it.

## 2. Decisions already made (binding, do not re-open)

| Topic | Decision |
|---|---|
| Verbatim fields | Remove from **shared** schemas, handlers, descriptions, errors, guidance texts. Both platforms. MindSort·ChatGPT is neither live nor in review. |
| `assistant_guidance` on Claude | PG Inc 09 pattern: Claude-side adapter drops it. A MindSort-specific facts module builds model-visible text from structured fields only. Shared handlers keep their guidance for ChatGPT (minus references to removed fields). |
| Thought-completion gate | **Preserve.** It is part of the MindSort method, not overwrite protection. |
| `<board_data>` injection boundary, delimiter escaping, size bounds, `openai/*` meta strip | **Preserve unchanged.** |
| Skills over MCP, MCP elicitation, widget-based selection | **Out of scope.** Only revisit if the functional tests (§6) show a concrete failure, and then propose it to me first. |
| Full architectural inversion (Claude as leading shared layer) | Deferred, separate increment after approval. |
| OAuth / discovery / auth / config surface | **Untouched** (ADR_005 lock). |
| Deployment control | Feature branch `inc-a-mindsort-claude`; autoDeploy stays on; merge to the deployed branch only with my approval (see §3, G0). |

## 3. Gates before any code change

**G0 — Deployment control (amended 2026-12-20: feature branch instead of disabling autoDeploy).** autoDeploy on the MindSort-Claude Render service (`srv-d90din3sq97s7399nbl0`, `priorities-guard-mindsort-claude-mcp`) stays ON. All Inc A work happens on branch `inc-a-mindsort-claude`. Before the first push of that branch, confirm via the Render API which branch auto-deploy watches. Record the currently deployed commit hash. Nothing is merged or pushed to the watched branch until the G2 baseline is recorded with that hash. Merging (= deploying) only with my explicit approval.

**G1 — Runtime independence (evidence only, no change). DONE 2026-12-20:** no runtime dependency on the ChatGPT service; Render env verified by owner (ENV=production; CLARITY_JWKS_URL, CLARITY_BACKEND_URL, INTERNAL_API_SECRET set). Remaining: same host grep across the imported `clarity/` modules. Original requirement: Confirm that MindSort-Claude has no runtime dependency on the MindSort·ChatGPT MCP service: only the backend (OAuth, JWKS proxy, `/api/clarity/*`) and shared code imports. List the env vars the Claude service needs today, including any `CLARITY_*` vars required by shared persistence/config (see `inc_persistence_env_contract.md`). Report this. Do NOT suspend the ChatGPT service. That's my decision after your report.

**G2 — Baseline. DROPPED 2026-12-21 by owner decision:** the owner's historical test results serve as the comparison point; no scripted baseline runs. The functional tests on the NEW version (§6) remain the release gate. Original text: Run the functional scenarios (§6) against the **currently deployed verbatim version** and record the results. This is the comparison point, not the quality bar.

## 4. Deliverables

### D1 — Remove the verbatim requirement completely
- Remove the three fields from the shared input schemas and `required` lists, the handler provenance gates that reject on empty verbatim, and the guidance/error constants built around them.
- Remove or rewrite every text that references them or asks for the user's words: shared tool descriptions (ChatGPT text too, e.g. "contains the user's exact words", "Store the user's exact answer", "Update user_prioritization_criterion_verbatim…"), Claude description overrides and schema-description patches in `tools_list_dupl.py`, error and guidance strings, docstrings.
- Investigate WHY the fields existed (they steered the model to ask the user instead of inventing input) and state in the report what now carries that function (D2/D3).
- **Acceptance:** zero occurrences on any Claude-visible surface (descriptions, schema property descriptions, tool results, errors) and in shared tool text of `_verbatim`, "verbatim", "exact words", "do not paraphrase", "user's own words", "preserve the user's wording", "copy-paste". Provide the grep commands and their output.

### D2 — Structured inputs that keep the workflow functional
- **Thought-completion:** keep the existing booleans and the server-side check on them. Rewrite their descriptions as functional preconditions ("when it should be invoked"), not behavioural commands.
- **Prioritisation criterion (decided 2026-12-20: per priority):** the criterion is established with the user **for each priority**. `priorities[].reason` (`blocker` / `goal-aligned` / `relief`) IS the criterion. Do NOT add a new top-level criterion field. Remove the verbatim criterion field; `reason` stays required per priority, and its description states it is the criterion category the user chose for that priority. **Decided 2026-12-20: no enum enforcement on `reason`** (stays free text, non-empty), unless the functional tests show a real flow problem. Its description must never ask for the user's own words.
- **Priority selection:** targets stay the structured `priorities` entries (name, or item_index + parent_name, plus rank).
- **Explicit limitation, documented in known limitations (and ADR if one applies):** booleans and enums set by Claude are model-reported, not independent evidence of user confirmation. Server-verified state (board exists, valid targets, max 3, valid transitions) is deterministic; user confirmation is not.
- **DECISION POINT — stop and ask me first:** if making each priority's criterion available across turns (e.g. in D3 facts) requires persisting `reason` where it isn't persisted today, that is a data-model/storage change with GDPR/retention impact. First verify whether it is already persisted; then propose, do not implement.

### D3 — Claude surface: guidance → workflow-state facts (PG pattern)
- `mindsort_claude/response_adapter_dupl.py` must never forward `assistant_guidance` (not into `content`, not into `structuredContent`), on success AND error paths.
- New MindSort facts module: builds model-visible text **only from structured, non-text fields** (never from a guidance string, mirroring PG's `_guidance_dict` rule). It describes **workflow state** precisely enough that Claude can infer the next step. Examples of the kind of information: board exists or not, cluster count, priorities set (count and ranks), criterion if known, operation outcome, error code in plain terms, what the tools can do. No imperative, sequencing, tone or "say this" content.
- Handlers' own `content` text that Claude reads (e.g. "Provenance validation failed: …") is part of this surface. Review it.
- Keep the `<board_data>` boundary and all existing injection and size defences intact. Show they still apply.

### D4 — Claude-visible description sweep (rejection-adjacent)
- **Resolved 2026-12-20:** "Results are displayed to the user in an interactive widget, do not repeat them" is added by the claude.ai host, not by our server. Evidence: absent from repo and deployed commit `72e325f`; absent in Claude Code's live view; present in claude.ai on exactly the 4 widget-producing tools and absent on `read_board_before_editing` and `delete_my_data`. Record this; no code change.
- Check all 6 Claude-advertised tools' descriptions after D1/D2 against the same checklist. Fix findings that are clearly in the same class as the rejection or the 2026-08-24 audit. Anything else: list it for Inc B rather than expanding scope.

### D5 — Documentation
- Update: known limitations, `structural_guideline_claude_vs_openai_MindSortAI.md` (model-visible channel now facts-based), the canonical requirements doc (R6b status, with commit hash), the 2026-08-24 audit (closed findings).
- Draft the resubmission change note: what was removed, what replaced it, that no conversation text is requested or stored.

## 4b. Implementation Approach — Copy and Adjust, Never Rewrite
- The guidance-to-facts adapter and facts module start from PG Inc 09's `response_adapter_dupl.py` and `claude_result_facts.py`. Copy them, then adjust for MindSort's result fields. Do not design a new mechanism.
- MindSort's existing adapter defences (`<board_data>` boundary, escaping, size bounds, `_clean_top_meta`) are kept as they are and merged with the copied pattern. Do not rewrite them.
- Annotate any new `_dupl` file the same way the existing duplicates are annotated (what it was copied from, and why).

## 5. Constraints
- Production-readiness in increment context: no new data collected or stored (GDPR/retention unchanged or better); no added latency on tool calls beyond trivial facts formatting; behaviour under load unchanged.
- Shared code changes are limited to D1/D2. ChatGPT's remaining coaching text stays (it is the future ChatGPT override layer) except where it references removed fields.
- Minimal, consistent with established patterns (PG Inc 09, existing dupl annotations).
- Read `OPERATIONS_PREDEPLOY.md` before every commit.

## 6. Tests

### Unit tests
- Schemas: verbatim fields absent; no new top-level criterion field; `priorities[].reason` required (non-empty) per priority; booleans still required.
- Handlers: no rejection on missing verbatim; completion gate still enforced; invalid criterion, targets, >3 priorities and invalid transitions rejected; no persistence on rejected calls.
- Adapter: `assistant_guidance` never present in Claude `content` or `structuredContent` on success and error paths, for all 6 tools; facts output contains no imperative/instructional phrasing (define the denylist); facts never derived from guidance text (prove with a guidance string containing a canary phrase that must not appear).
- `<board_data>` boundary and escaping tests still green.
- Full suite: known-red baseline unchanged, zero new failures.
- For every new test, state which bug would still pass it.

### Integration tests
- Authenticated tools/list against a running Claude server: the descriptions and schemas served match the source, and pass the D1 grep checks on the wire.
- Authenticated persist + retrieve round trip (existing live-marked check) still green.

### Functional acceptance tests (release gate, run at G2 on the OLD version and again on the NEW version)

| Scenario | Expected |
|---|---|
| User still has more thoughts | No premature organisation |
| User says they're finished | Board is generated |
| User asks for prioritisation without a criterion | Criterion is established with the user before each priority |
| User hasn't selected priorities | No fabricated selection persisted |
| User changes their mind | Board stays consistent |
| User returns to a saved board | Correct board loaded and edited |
| User explicitly asks for immediate organisation | No unnecessary coaching loop |

**Decided 2026-12-20: manual tests only, in claude.ai (no API harness, no API key).** The owner runs the conversations; you prepare and evaluate them.

Run counts (critical = premature organisation, no fabricated selection, criterion established):
| | Critical scenarios (3) | Other scenarios (4) |
|---|---|---|
| Baseline (old version) | 3 runs each | 1 run each |
| New version | 5 runs each | 3 runs each |
≈ 40 conversations in total.

Thresholds (engineering thresholds, not Anthropic requirements): fabricated user decisions persisted = 0; premature organisation = 0; invalid transitions accepted = 0; all other runs pass; known compliance violations = 0. Matching a poor baseline is NOT a pass. State explicitly in the report that this sample size can reveal failures but cannot prove reliability.

- **Define "fabricated decision" operationally:** a persisted priority, criterion or completion that the user did not state in the transcript. Verify against the backend's persisted board state, not the model's narration.
- **Your job:** write a step-by-step test script per scenario (exact user messages to type, what to observe, when to stop); tell the owner how to start each run fresh (new conversation); after each run, check the persisted board state on the test account and record pass/fail. Runs use a dedicated MindSort test account, never the owner's real board (`organize_thoughts` overwrites without undo).
- Record transcripts and results so the comparison is auditable.
- If the new version fails a threshold: diagnose WHY (log, don't guess), report, and propose the smallest compliant control. Do not add controls on your own.

## 7. Definition of done
- D1–D5 complete. Every claim verifiable via `git show <hash>:<path>`. Each round ends with a commit hash. Uncommitted work is not done.
- G0/G1 evidence reported; baseline vs new results table.
- Decision points surfaced explicitly, not buried.
- No deploy to production without my explicit approval.
- Explicit list of what you did NOT verify.
