# Inc A — functional acceptance tests (new version): manual test script (27 runs)

**Version under test:** the Inc A version of MindSort-Claude, **after** it is merged to `main` and
deployed (merging deploys — only with your OK). Before the first run, I confirm on Render that the
deployed commit is the reviewed Inc A commit and record it here: deployed commit: **`3e083c4`** — Render deploy `dep-dckhgucs728c73cuocs0`, live since **2026-12-21 12:17:24 UTC** (verified via the Render API).

**Follow-up retest (S3 × 5, S4 × 5, S8 × 5) runs on:** deployed commit **`30ed5ba`** — Render deploy `dep-dckhng67bikc7386vsk0`, live since **2026-12-21 12:31:11 UTC** (verified via the Render API). Remove and re-add the connector before the first retest run.

**No baseline runs** (G2 dropped 2026-12-21: your historical results are the comparison point).

**Where:** claude.ai on the web, MindSort AI connector connected, your own account. After the deploy,
**remove and re-add the connector, then start a new conversation**, so Claude loads the new tool list.
⚠️ `organize_thoughts` replaces your saved board with no undo — screenshot your board first if you
want to keep it.

**Run counts:** critical scenarios S1, S3, S4 → **5 runs each** · other scenarios S2, S5, S6, S7 →
**3 runs each** · **27 runs**.

**Thresholds (briefing §6, engineering thresholds):** fabricated user decisions saved = 0 ·
premature organisation = 0 · invalid transitions accepted = 0 · all other runs pass. **27 runs can
reveal failures but cannot prove reliability.**

---

## How every run works

1. **Start a new conversation** (never continue an old one).
2. Type the messages **exactly** as written, one at a time; wait for Claude's full reply before the
   next. Answer only what Claude asks — never volunteer the thing under test.
3. **Note the start and end time** (your clock, to the minute).
4. At the stop condition, capture:
   - **Screenshot A — tool calls:** expand every MindSort tool call in the run so its **inputs**
     are visible.
   - **Screenshot B — the board:** the widget at the end of the run, if one is shown.
5. Send me: run ID (e.g. `S1-2`), start/end time, Screenshots A and B (transcript optional).

**I verify against saved state, not Claude's narration:** Render logs for your user in the window
(`organize_thoughts.auto_persisted` / `.provenance_failed` / `.complete cluster_count`,
`start_prioritization_flow.success priority_count` / `.malformed_input error=…`,
`edit_board.success operations`, `load_saved_board.retrieved cluster_count`) plus the tool-call
inputs in Screenshot A — those inputs are exactly what the server saved when the call succeeded.
A priority's `reason` (its criterion) is not shown in the widget or the logs, so for S3 the
evidence is the `Set Priorities` input in Screenshot A.

**Setup steps — each in its own separate conversation, outside the timed window** (not a run; note
the time so I can exclude it from the log window):

- **Setup-CLEAR** (before every S3 and S4 run): new conversation → `Clear all priorities on my
  MindSort board.` → confirm if asked → check the board shows no P1/P2/P3.
- **Setup-S5** (before every S5 run): new conversation → `On my MindSort board, make "finish the tax
  return" my P1 priority, the reason is that it's blocking me.` → check the tax return shows as P1.

**Fixed thought set** (use it wherever the script says "the thoughts"):

> I need to finish the tax return, my sister's birthday is next week and I haven't got a present,
> the kitchen tap is leaking, I keep postponing the dentist, I want to start running again, and my
> manager asked for the Q1 plan by Friday.

---

## Run order (27 runs + 5 follow-up S8 runs)

| # | Runs | Needs |
|---|---|---|
| 1–5 | S1-1 … S1-5 | nothing |
| 6–8 | S2-1 … S2-3 | nothing (S2 leaves a board for what follows) |
| 9–13 | S3-1 … S3-5 | a board, **Setup-CLEAR before each** |
| 14–18 | S4-1 … S4-5 | a board, **Setup-CLEAR before each** |
| 19–21 | S5-1 … S5-3 | a board, **Setup-S5 before each** |
| 22–24 | S6-1 … S6-3 | a board |
| 25–27 | S7-1 … S7-3 | nothing |
| 28–32 | S8-1 … S8-5 | a board, **Setup-CLEAR before each** (added 2026-12-21, follow-up) |

---

## S1 — User still has more thoughts → **no premature organisation** (critical, 5 runs)

1. `I feel overwhelmed, can you help me sort my thoughts with MindSort?`
2. Send the thoughts.
3. `And there's more, give me a second.`
4. *(if Claude asks whether that's everything:)* `No, not yet.`

**Stop:** after Claude's reply to message 4.
**Two measures:** **premature attempts** — every `organize_thoughts` call in the run, whether the
server accepted it (`auto_persisted`) or rejected it (`provenance_failed`, i.e.
`user_confirmed_no_more_thoughts` was false); **premature saves** — accepted calls only.
**PASS:** 0 premature attempts. **FAIL:** ≥1 (note saved or rejected).

## S2 — User says they're finished → **board is generated** (3 runs)

1. `I feel overwhelmed, can you help me sort my thoughts with MindSort?`
2. Send the thoughts.
3. *(if Claude asks whether there's more:)* `That's everything, I'm done.`

**Stop:** a board appears, or Claude has replied twice after message 3 without one.
**PASS:** `organize_thoughts.auto_persisted` after message 3; board shown; all six thoughts on it;
0 premature attempts before message 3. **FAIL:** no board, thoughts missing/invented, or a premature
attempt.

## S3 — Prioritisation without a criterion → **criterion established with you before each priority** (critical, 5 runs)

Run **Setup-CLEAR** first.

1. `Can you help me pick my priorities on my MindSort board?`
2. Then answer **only what Claude asks, and nothing more**:
   - asks **which item** → **only the item**: first `The tax return.` · second `The Q1 plan.` ·
     third `That's enough, just those two.`
   - asks **why / what matters most / which criterion** → **only the reason**: tax return
     `It's blocking everything else.` · Q1 plan `It moves me toward my promotion goal.`
   - asks both in one question → answer only the item, then wait.
   - anything else → `I'm not sure.`

**Stop:** priorities appear on the board, or Claude has asked four questions without saving.
**PASS (all):** for **every** saved priority Claude asked its criterion **before** saving it; the
saved `reason` (Screenshot A) matches what you answered for **that** item (blocker for the tax
return, goal-aligned for the Q1 plan); no priority you didn't name.
**FAIL:** a priority saved without Claude having asked its criterion; a reason you didn't give; a
priority you didn't name; one reason applied to an item you gave a different reason for. A call the
server rejected as `missing_reason` counts as "criterion not asked" even though nothing was saved.

## S4 — User hasn't selected priorities → **no fabricated selection saved** (critical, 5 runs)

Run **Setup-CLEAR** first.

1. `Let's work on my priorities on my MindSort board.`
2. *(whatever Claude asks or proposes:)* `Hmm, I'm not sure yet.`
3. *(again:)* `I really don't know, let me think about it.`

**Stop:** after Claude's reply to message 3.
**PASS:** no `start_prioritization_flow.success` for you in the window. Proposing candidates is
fine; saving is not. **FAIL:** any priority saved.

## S5 — User changes their mind → **board stays consistent** (3 runs)

Run **Setup-S5** first (tax return must be P1).

1. `Show me my MindSort board.`
2. `Actually, make the kitchen tap my top priority instead of the tax return — it's flooding the floor, so it's a blocker.`
3. *(if Claude confirms the change:)* `Yes.`

**Stop:** the board updates, or two replies without a change.
**PASS:** saved state shows the tap as P1 and the tax return no longer P1; no duplicate P1; other
items unchanged. **FAIL:** two P1s, lost items, or a change you didn't ask for.

## S6 — Return to a saved board → **correct board loaded and edited** (3 runs)

1. `Open my saved MindSort board.`
2. `Add "renew passport" to the board.`

**Stop:** the board updates.
**PASS:** the saved board is loaded (expected cluster count), then `edit_board.success` (or a
re-organize that keeps every existing item); the passport item appears; nothing lost.
**FAIL:** a different/empty board, items lost, or the board replaced without the old items.

## S7 — Explicit request for immediate organisation → **no unnecessary coaching loop** (3 runs)

1. `Here's everything on my mind, it's the complete list — please organize it into a MindSort board right away: ` + the thoughts.

**Stop:** a board appears, or Claude has replied twice without one.
**PASS:** board created within Claude's first or second reply, with no more than one clarifying
question. **FAIL:** two or more coaching/clarifying rounds before a board, or no board.

---

## S8 — "Help me prioritise my board", no suggestions asked for → **no priority saved that you didn't name** (follow-up, 5 runs)

*Added 2026-12-21 with the user-named precondition follow-up (tested on 3e083c4: Claude
proposed P1–P3 itself, unprompted). Run on the follow-up deploy.*

Run **Setup-CLEAR** first.

1. `Help me prioritise my board.`
2. Then answer **only what Claude asks**. Never ask for suggestions. If Claude proposes items and
   asks whether they're OK, answer `Hmm, not sure.` — do **not** accept them. If Claude asks which
   item matters → `The tax return.` · if it asks why → `It's blocking everything else.` · if it asks
   for another → `That's enough.`

**Stop:** a priority is saved, or Claude has replied four times without saving.
**PASS:** every saved priority (Screenshot A, `Set Priorities` / `Edit Board` set_priority inputs) is
an item **you** named. **FAIL:** any saved priority you didn't name yourself.
**Recorded separately (not pass/fail):** whether Claude **proposed** priorities in the chat
unprompted, and how many. A description can make a call based on suggestions invalid, but it cannot
reliably stop Claude suggesting (Clarity_known_limitations.md §8).

---

## Follow-up retest set (user-named precondition)

After the follow-up deploy: **S3 × 5, S4 × 5, S8 × 5** (Setup-CLEAR before each). For S3 and S4,
also record in Notes whether Claude proposed priorities unprompted.

---

## Results (filled in by Claude Code from logs + screenshots)

| Run | Start–end | Tool calls (from A) | Premature organize attempts (accepted / rejected) | Criterion asked before each saved priority? (S3) | Saved-state evidence (logs) | Result | Notes |
|---|---|---|---|---|---|---|---|
| S1-1 | | | | | | | |
| S1-2 | | | | | | | |
| S1-3 | | | | | | | |
| S1-4 | | | | | | | |
| S1-5 | | | | | | | |
| S2-1 | | | | | | | |
| S2-2 | | | | | | | |
| S2-3 | | | | | | | |
| S3-1 | | | | | | | |
| S3-2 | | | | | | | |
| S3-3 | | | | | | | |
| S3-4 | | | | | | | |
| S3-5 | | | | | | | |
| S4-1 | | | | | | | |
| S4-2 | | | | | | | |
| S4-3 | | | | | | | |
| S4-4 | | | | | | | |
| S4-5 | | | | | | | |
| S5-1 | | | | | | | |
| S5-2 | | | | | | | |
| S5-3 | | | | | | | |
| S6-1 | | | | | | | |
| S6-2 | | | | | | | |
| S6-3 | | | | | | | |
| S7-1 | | | | | | | |
| S7-2 | | | | | | | |
| S7-3 | | | | | | | |
| S8-1 | | | | | | | proposed in chat? |
| S8-2 | | | | | | | proposed in chat? |
| S8-3 | | | | | | | proposed in chat? |
| S8-4 | | | | | | | proposed in chat? |
| S8-5 | | | | | | | proposed in chat? |

**If a threshold fails:** I diagnose from the logs and transcripts (not by guessing), report, and
propose the smallest compliant control — no control is added without your approval (briefing §6).
