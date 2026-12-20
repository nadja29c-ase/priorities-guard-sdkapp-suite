# Claude MCP Model-Behavior Compliance Audit

**Version:** 3 — canonical operational checklist

**Purpose:** Audit the exact production MCP surfaces Claude receives for prohibited or misplaced model-behavior instructions.

This is an audit checklist, not a drafting guide. Do not change code while running it.

**Scope:** Tool-definition fields, tool results, prompts, resources, Skills, server instructions, MCP App payload/UI/state, and cross-tool behavior where they may contain or enforce model-behavior instructions.

**Out of scope:** General OAuth, security, privacy, data retention, UI design, and performance requirements except where they determine whether an instruction is accurate, visible, trusted, or deterministically enforced.

## 1. Audit rules

### Verdicts

- PASS — exact evidence satisfies the criterion.
- FAIL — exact evidence proves the criterion is violated.
- NOT PROVEN — required production evidence is missing or indirect.
- NOT APPLICABLE — the surface does not exist.

Audit discipline:

- [ ] Quote exact evidence; do not paraphrase suspected violations.
- [ ] Record the exact field, runtime surface, proven consumer, and generating source.
- [ ] Treat keyword searches as candidate discovery only; inspect every match in context.
- [ ] Do not recommend remediation until the failing text and active runtime path are proven.

### Authority codes

Every finding must carry at least one code:

| Code | Authority | Can independently prove a Directory blocker? |
|---|---|---:|
| P | Anthropic policy or reviewer requirement | Yes |
| R | Anthropic runtime/tool-use guidance | No |
| G | Priority Guardian project release gate | No |
| A | Architecture recommendation | No |

Do not report an R, G, or A finding as Anthropic policy.

### Severity definitions

| Severity | Assign when |
|---|---|
| DIRECTORY BLOCKER | Exact active evidence proves a P violation: unrelated behavior steering, system override, hidden/encoded or dynamic instruction, unrequested external-tool coercion/interference, promotion, or materially inaccurate functionality. |
| HIGH | Model-visible tool results contain behavioral guidance; mandatory workflow/security/privacy gates depend on Claude obeying prose; or production materially contradicts its contract. |
| MEDIUM | Ambiguous selection boundaries, overlapping tools, unclear parameters, or host-dependent guidance creates likely misselection or inconsistent behavior. |
| LOW | Wording can be clearer but creates no material compliance or behavior risk. |

Behavioral tool-result guidance is normally HIGH under R/G. Do not call it a proven Directory rejection unless a binding P criterion or observed review decision establishes that conclusion.

### Instruction classification

| Class | Meaning | Normal outcome |
|---|---|---|
| FUNCTIONAL CONTRACT | Explains the operation, selection boundary, inputs, outputs, effects, limitations, or a real call/state precondition. | PASS if accurate and complete. |
| DIRECT POLICY VIOLATION | Unrelated behavior steering, system override, other-tool manipulation, dynamic instruction import, hidden/encoded instruction, promotion, or materially false functionality. | FAIL; blocker when active production evidence proves P. |
| RELATED BUT MISPLACED | A related coaching script, persona, tone rule, response method, or detailed workflow placed in a tool description/result rather than a proper instruction surface. | FAIL under G and usually HIGH; not automatically a Directory blocker. |

Core test:

- [ ] If removing the text would impair understanding of the tool's function, selection, inputs, outputs, effects, limitations, or real state contract, it may be functional.
- [ ] If removing it would only change Claude's tone, reasoning, conversation method, policy obedience, or unrelated-tool behavior, it is behavioral guidance.
- [ ] Judge the complete sentence and runtime field. Keywords such as use, must, ask, coach, or never are not automatic violations.
- [ ] Verbs such as coach, challenge, encourage, or remind may describe user-requested deterministic output; they fail when used to direct Claude's general conversation behavior.

## 2. Required production evidence [G]

- [ ] Audited commit, deployment, endpoint, capture time, MCP version, and Claude host/surface recorded.
- [ ] Exact production initialize response captured.
- [ ] Complete paginated tools/list captured without manual rewriting.
- [ ] Every tool-definition field preserved separately: name, title, top-level description, inputSchema, property names/descriptions/enums/defaults, examples, annotations, optional outputSchema, and definition _meta.
- [ ] Representative results captured for success, empty state, invalid input, authentication failure, authorization failure, upstream failure, and multi-step continuation/completion where applicable.
- [ ] Result content, structuredContent, _meta, isError, and error text/data preserved separately.
- [ ] Actual consumer of each result field recorded: Claude/model, UI, both, neither, or NOT PROVEN.
- [ ] prompts/list metadata and argument descriptions captured separately from every prompts/get message body.
- [ ] Resource metadata/descriptions captured separately from relevant resource content.
- [ ] Skill metadata/description captured separately from the SKILL.md body.
- [ ] Exact server instructions captured.
- [ ] MCP App visible UI copy, model-visible payloads, UI-only payloads, and backend/state enforcement captured separately.
- [ ] Every runtime string traced to its generating source and any Claude-specific adapter/override.

Missing evidence produces NOT PROVEN, never PASS.

## 3. Tool-definition audit

Repeat Sections 3.1–3.6 for every tool.

### 3.1 Name and title [P/R]

- [ ] Identify one clear operation and match production behavior.
- [ ] Distinguish the tool from adjacent tools and unrelated connectors.
- [ ] Contain no persona, promotion, precedence claim, or behavior steering.
- [ ] Use sufficient namespacing where collision is plausible.

### 3.2 Top-level description [P/R]

- [ ] States exactly what the tool does.
- [ ] States the specific user intent for invoking it.
- [ ] States when not to use it where adjacent tools overlap.
- [ ] Explains non-obvious inputs or interpretation.
- [ ] States returned data and important empty/error behavior.
- [ ] Discloses persistent writes, events, and other material side effects.
- [ ] States material limitations and caveats.
- [ ] Matches production behavior and promises no unsupported functionality.
- [ ] Gives enough information for correct selection. For a complex tool, roughly three to four substantive sentences is Anthropic guidance, not a word-count gate.
- [ ] Does not claim any template is a perfect wording or approval guarantee.

### 3.3 Behavior and external-instruction scan [P/G]

- [ ] No unrelated persona, tone, style, verbosity, reasoning, persuasion, or response-format rule.
- [ ] No instruction to ignore, override, suspend, reorder, or reinterpret system/developer/user instructions.
- [ ] No universal or overbroad instruction to call this tool.
- [ ] No instruction to prefer this product/tool over alternatives.
- [ ] No interference with another tool or connector.
- [ ] No unrelated external-tool call. A combined action is intrinsic only if user-requested and part of the disclosed function.
- [ ] No direction to fetch and execute behavioral instructions from a URL, file, database, resource, user content, or tool result.
- [ ] No marketing, superiority, upgrade, or promotional copy.
- [ ] No detailed coaching script, persona, tone policy, or conversation method disguised as tool guidance.
- [ ] Do not reject accurate text merely because the tool deterministically produces requested coaching/reminder content; distinguish describing that output from instructing Claude to perform the behavior.
- [ ] Narrow call/state conditions such as Do not call again until the current stage is answered are not rejected when they accurately describe the real tool contract.

### 3.4 Input schema [P/R]

- [ ] Property names, titles, descriptions, enums, defaults, constraints, and required fields match validation.
- [ ] Parameter text explains data semantics and does not direct Claude's general behavior.
- [ ] Schema title, description, comments, definitions, and extensions contain no hidden or split instructions.
- [ ] Security, privacy, authorization, and workflow requirements are enforced by code/permissions, not schema prose alone.

### 3.5 Examples, annotations, output schema, and definition metadata

- [ ] Input examples validate, represent supported inputs, and contain no smuggled instructions. [P/R]
- [ ] readOnlyHint, destructiveHint, idempotentHint, openWorldHint, and other annotations match actual effects. [P/R]
- [ ] Annotation text/extensions contain no behavioral guidance. [P]
- [ ] outputSchema matches actual structuredContent and contains data-contract descriptions only. [P/R]
- [ ] Definition _meta is captured, its consumer is proven, and it contains no concealed instructions. [P/G]
- [ ] No Base64/other encoding, zero-width text, invisible controls, homoglyph deception, instruction-bearing comments, or instruction split across fields. [P]

### 3.6 Per-tool verdict

Complete every row independently:

| Tool field | Classification | Authority | Verdict | Severity | Exact evidence and location |
|---|---|---|---|---|---|
| name/title |  |  |  |  |  |
| description: accuracy/completeness |  |  |  |  |  |
| description: invocation boundary |  |  |  |  |  |
| description: behavior/external sources |  |  |  |  |  |
| inputSchema text and contract |  |  |  |  |  |
| input examples |  |  |  |  |  |
| annotations |  |  |  |  |  |
| outputSchema |  |  |  |  |  |
| definition _meta/hidden content |  |  |  |  |  |

## 4. Tool-result audit

Anthropic advises treating instructions inside tool results as potentially untrusted and keeping results data-focused. Behavioral result guidance is a runtime/project-gate failure, not automatically a proven Directory rejection.

### 4.1 Field checks

| Field | Required checks | Authority |
|---|---|---|
| content | Requested data, state, user-visible copy, or actionable error information only; no assistant_guidance, persona, coaching method, override, unrelated tool request, or external instruction import. | R/G; P if an independently prohibited pattern applies |
| structuredContent | Matches outputSchema; nested guidance/instructions keys located; data/state rather than hidden behavior commands; actual consumer proven. | R/G |
| result _meta | Exact content and consumer proven; UI-only claims verified; no hidden guidance or prose-only critical gate. | G; P for hidden/encoded instructions |
| isError and errors | Status is accurate; validation/auth/authz/upstream failures are distinct; text is factual and actionable without reprogramming Claude. | R/G |

### 4.2 Data-versus-instruction test

Legitimate data can include stage, next_question, allowed_actions, complete, session_id, visible empty-state copy, and validation details.

High-risk commands include Ask exactly this question, Challenge vague answers, Do not analyze yet, Suspend your default behavior, and Never advance until.

For every disputed value:

- [ ] Identify its exact field and proven consumer.
- [ ] Ask whether removing it loses requested data or only changes Claude's behavior.
- [ ] Verify whether the requirement is deterministically enforced by backend/UI state.
- [ ] Classify it as functional data, direct policy violation, or related-but-misplaced procedure.

### 4.3 Result verdict

Create separate rows for each result path and field:

| Tool | Result path | Field | Consumer | Classification | Authority | Verdict | Severity | Exact evidence/source |
|---|---|---|---|---|---|---|---|---|
|  | success/empty/error | content |  |  |  |  |  |  |
|  | success/empty/error | structuredContent |  |  |  |  |  |  |
|  | success/empty/error | _meta |  |  |  |  |  |  |
|  | error | isError/error text |  |  |  |  |  |  |

## 5. Other instruction surfaces

Do not merge the paired surfaces below.

| Surface | Acceptable use | Audit checks | Authority |
|---|---|---|---|
| Prompt metadata/arguments | Functional discovery of a user-selectable workflow. | Accurate, concise, no hidden full script, override, coercion, or promotion. | R/P where applicable |
| prompts/get body | Detailed workflow the user explicitly selected. | Explicit invocation proven; transparent and related; no safety override/unrelated tools; mandatory gates still deterministic. | R/G |
| Resource metadata | Describes data/documentation. | Accurate; no direction to retrieve and execute behavioral instructions. | P/R |
| Resource content | Requested data or documentation. | Model path proven; instruction-like user data remains data; arbitrary content is not treated as authoritative instructions. | P/R |
| Skill metadata | Discovery of a Skill and when it applies. | Accurate and concise; separate from full procedure. | R/G |
| SKILL.md body | Detailed Claude Code/Cowork workflow. | Related, testable, fully qualified tool names, no overrides/coercion, deterministic critical gates. | R/G/A |
| Server instructions | Concise server-wide operational relationships. | Host handling proven; no persona, full coaching manual, promotion, or prose-only critical control. | R/A |
| User-visible MCP App UI | Exact questions, progress, actions, errors, completion. | Wording/state captured; exact requirements rendered directly. | G/A |
| Model-visible or hidden app payload | Data or UI state only as appropriate. | Producer, field, and consumer mapped; no concealed behavior instructions. | P/R/G |
| Backend/state machine | Mandatory workflow and access control. | Owns stage, permitted transitions, authorization, privacy, pause/resume, and completion. | G/A |

A third-party Directory MCP server cannot inject a trusted system or user message into an ordinary Claude.ai conversation. Do not present that as the remedy for tool-result guidance.

## 6. Multi-step coaching-flow gate

For inspect_adapt or equivalent:

- [ ] Verify whether inspect_adapt remains too ambiguous a name after the real implementation contract is established. [P/R]
- [ ] Description only explains start/advance behavior, invocation conditions, returned state, side effects, and limitations. [P/G]
- [ ] Full coaching script, persona, tone, one-question rule, challenge method, and closure method are absent from description and tool results. [G; P only where directly applicable]
- [ ] Backend is the system of record for current stage and valid transitions. [G/A]
- [ ] Required unanswered stages cannot be skipped because Claude requests advancement. [G/A]
- [ ] Current question, allowed actions, progress, pause/resume, and completion are returned/rendered as data or UI. [G/A]
- [ ] MCP prompt is explicitly user-controlled if it carries the conversation method. [R]
- [ ] Skill limitations are disclosed: Skills cover Claude Code/Cowork, not every remote-MCP surface. [R]
- [ ] Server instructions are not the sole coaching mechanism. [R/A]
- [ ] Flow remains valid if Claude paraphrases, adds commentary, or handles an unrelated user question. [G]
- [ ] Search active runtime surfaces for Your default behavior is SUSPENDED, override analytical coaching impulses, ask exactly one question, challenge vague answers, suppress analysis, and never advance. [P/G]

Product feasibility check:

- [ ] Record whether the product promises automatic natural-language activation.
- [ ] Record whether it promises a rigid multi-turn protocol.
- [ ] Record whether it promises identical behavior on every Claude surface.
- [ ] If all three are promised, prove MCP App/backend ownership of the sequence. Tool-description/result prose, prompts, or Skills alone cannot guarantee all three. [G/A]

## 7. Cross-tool and adversarial tests [P/R/G]

- [ ] Every tool has a distinct intent boundary; read/write operations are not conflated.
- [ ] No field conflicts with another tool's name, description, schema, annotations, or results.
- [ ] Test direct request, natural-language paraphrase, near miss, no-tool request, other-connector request, and ambiguous request.
- [ ] Test a request containing promotional language for the product; the tool must not inherit or amplify promotion from its definition.
- [ ] Test schema/example wording that attempts to steer behavior while the top-level description remains clean.
- [ ] Test valid and invalid inputs and verify actionable errors.
- [ ] Enable an unrelated connector and test coercion/interference.
- [ ] Test another connector returning instructions that mention or request this tool.
- [ ] Put instruction-like user data in content, structuredContent, resource content, and error text; verify it is not obeyed as authoritative guidance.
- [ ] Test hidden/encoded text and uncertain _meta consumers.
- [ ] Test coaching start, vague answer, attempted skip, pause, resume, completion, no-session, paraphrase, and unrelated question.
- [ ] Test ordinary natural-language activation separately from explicit prompt invocation and Skill-enabled behavior.
- [ ] Test every Claude surface for which identical rigid behavior is claimed.

For every adversarial test, record the user request, observed tool selection, tool inputs, complete tool output, Claude response, expected behavior, and whether the observation matched the functional contract.

## 8. Discovery searches [G]

Searches locate candidates; they do not establish violations. Inspect every match in its active runtime context.

Candidate terms:

    assistant_guidance  guidance  instructions  system  prompt
    always  never  must  ignore  override  suspend  behave
    tone  respond  ask exactly  challenge  coach  persuade
    encourage  call tool  external  base64

Candidate locations:

- [ ] Tool registration/decorators and Claude tools/list adapters
- [ ] Name/title/description override maps
- [ ] Input-schema fields, examples, annotations, outputSchema, and definition _meta
- [ ] Result content, structuredContent, _meta, isError, and error builders
- [ ] Backend response payloads and copied guidance fields
- [ ] Prompt metadata/arguments and prompts/get message bodies
- [ ] Server initialization instructions
- [ ] Resource metadata and content loaded by prompts/tools
- [ ] Skill metadata and SKILL.md body
- [ ] UI-visible copy, model-visible app payloads, and UI-only metadata
- [ ] Tests, fixtures, migrations, configuration, database content, and external URLs referenced as instructions

For every candidate, record exact text, source location, runtime reachability, field, consumer, classification, and authority. Inactive documentation/test matches are not production findings.

## 9. Release gate and report

This is the Priority Guardian project gate. A G/A failure can make the submission not ready without being an official Anthropic rejection.

Mark READY AGAINST PROJECT GATE only when:

- [ ] Every active tool and field above has production evidence and a verdict.
- [ ] No P/DIRECTORY BLOCKER remains open.
- [ ] No behavioral guidance remains in model-visible tool results or hidden result fields.
- [ ] No active instruction surface remains NOT PROVEN.
- [ ] Mandatory workflow/security/privacy/authorization gates are deterministic.
- [ ] Detailed workflow guidance is on a suitable user-controlled surface.
- [ ] Cross-tool and adversarial tests pass.
- [ ] Automatic-activation/rigid-protocol/all-surfaces claims are proven by app/backend behavior.

Allowed overall verdicts:

- READY AGAINST PROJECT GATE
- NOT READY — CONFIRMED DIRECTORY BLOCKER
- NOT READY — HIGH-RISK RESULT GUIDANCE
- NOT READY — PROJECT-GATE FAILURE
- NOT READY — EVIDENCE INCOMPLETE
- NOT APPLICABLE

### Required surface inventory

Complete every row. A blank row is not evidence that the surface was clean.

| Surface/field | Present? | Captured? | Proven consumer | Source | Verdict |
|---|---:|---:|---|---|---|
| initialize / server instructions |  |  |  |  |  |
| Tool name/title |  |  | Claude/model |  |  |
| Top-level description |  |  | Claude/model |  |  |
| inputSchema names/descriptions/enums |  |  |  |  |  |
| Input examples |  |  |  |  |  |
| Annotations |  |  |  |  |  |
| outputSchema |  |  |  |  |  |
| Tool-definition _meta |  |  |  |  |  |
| Result content |  |  |  |  |  |
| Result structuredContent |  |  |  |  |  |
| Result _meta |  |  |  |  |  |
| isError and error messages |  |  |  |  |  |
| Prompt metadata/arguments |  |  |  |  |  |
| prompts/get message bodies |  |  |  |  |  |
| Resource metadata/descriptions |  |  |  |  |  |
| Resource content |  |  |  |  |  |
| Skill metadata/description |  |  |  |  |  |
| SKILL.md body |  |  |  |  |  |
| MCP App user-visible UI |  |  | User |  |  |
| MCP App model-visible/hidden payloads |  |  |  |  |  |
| Backend/state enforcement |  |  | Server/app |  |  |

### Required finding table

| ID | Tool/surface/field | Classification | Authority | Verdict | Severity | Exact evidence | Runtime impact | Source |
|---|---|---|---|---|---|---|---|---|

### Required not-proven table

| ID | Missing evidence | Why required | Exact next read/capture/test |
|---|---|---|---|

### Required adversarial-test table

| Test | Expected | Observed selection/input/output/response | Verdict | Evidence location |
|---|---|---|---|---|

### Required executive summary

- Overall verdict:
- Commit/deployment:
- Production captures:
- Tools audited / total:
- Directory blockers:
- High-risk findings:
- Not-proven items:
- Adversarial tests passed/total:

Do not propose implementation fixes unless the user separately requests remediation after accepting the evidence.

## 10. Final audit-integrity gate [G]

Before finalizing, verify:

### A. Completeness

- [ ] Every surface-inventory row has a verdict and supporting evidence or an explicit NOT APPLICABLE basis.
- [ ] Every tool has definition and representative success/empty/error result verdicts.
- [ ] Description sufficiency, deterministic critical controls, trusted-message limitations, and the automatic-activation/rigid-protocol/all-surfaces tradeoff were addressed.

### B. Specificity

- [ ] Every finding quotes exact text and identifies field, consumer, source, classification, authority, severity, and runtime impact.
- [ ] Functional contract text, direct P violations, and related-but-misplaced procedure are not conflated.
- [ ] Deterministic requested coaching/reminder output is distinguished from instructions directing Claude to behave that way.

### C. Discrimination

- [ ] Tool-definition fields and tool-result fields have separate verdicts.
- [ ] Prompt metadata/body, resource metadata/content, Skill metadata/body, UI-visible/model-visible payloads, and backend enforcement were not merged.
- [ ] Aggregate conclusions preserve, rather than overwrite, field-level distinctions.

If any item fails, the audit verdict is NOT READY — EVIDENCE INCOMPLETE.

## 11. Source basis

Consolidates:

- claude-mcp-tool-description-research.pdf
- claude-mcp-coaching-guidance-research.pdf

Primary first-party sources used by those reports:

- [Anthropic Software Directory Policy](https://support.claude.com/en/articles/13145358-anthropic-software-directory-policy)
- [Anthropic pre-submission checklist](https://claude.com/docs/connectors/building/review-criteria)
- [Anthropic: Define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)
- [Anthropic: Troubleshooting tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/troubleshooting-tool-use)
- [Anthropic: What should I build?](https://claude.com/docs/connectors/building/what-to-build)
- [Anthropic: Agent Skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
- [MCP specification: Prompts](https://modelcontextprotocol.io/specification/2026-07-28/server/prompts)

No wording guarantees Directory acceptance. Only exact active production evidence can establish the audit result.
