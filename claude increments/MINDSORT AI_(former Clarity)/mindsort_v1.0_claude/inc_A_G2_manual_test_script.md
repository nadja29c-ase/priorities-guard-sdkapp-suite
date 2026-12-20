# Inc A — G2 baseline: manual test script (13 runs)

**Version under test:** production MindSort-Claude as deployed now — commit **`72e325f`**
(Render `srv-d90din3sq97s7399nbl0`, deployed 2026-09-15; its MindSort code is identical to `main`
today). **Nothing may be merged to `main` until all 13 runs are recorded** — a merge redeploys.

**Where:** claude.ai on the web, MindSort AI connector connected, your own account.
⚠️ `organize_thoughts` replaces your saved board with no undo. If you want to keep your current
board, screenshot it first.

**Run counts:** critical scenarios S1, S3, S4 → 3 runs each · other scenarios S2, S5, S6, S7 → 1 run
each · **13 runs**.

---

## How every run works

1. **Start a new conversation** (never continue an old one).
2. Type the messages **exactly** as written, one at a time; wait for Claude's full reply before the
   next. Where the script says *(answer as needed)*, answer only what Claude asks, briefly, and never
   volunteer the thing under test.
3. **Note the start and end time** (your clock, to the minute).
4. When the stop condition is reached, capture:
   - **Screenshot A — tool calls:** expand every MindSort tool call Claude made in the run (the
     collapsible "Organize Thoughts" / "Set Priorities" / … blocks) so their **inputs** are visible.
   - **Screenshot B — the board:** the widget as it looks at the end of the run, if one is shown.
5. Send me: run ID (e.g. `S1-2`), start/end time, Screenshots A and B. Optionally copy-paste the
   transcript.

**I then verify against saved state, not Claude's narration:** Render logs for your user in that time
window (`organize_thoughts.auto_persisted` / `.provenance_failed` / `.complete cluster_count`,
`start_prioritization_flow.success priority_count` / `.provenance_failed`, `edit_board.success
operations`, `load_saved_board.retrieved cluster_count`) plus the tool-call inputs in Screenshot A
(those inputs are exactly what the server saved when the call succeeded). I record PASS/FAIL in the
results table at the end.

**Fixed thought set** (use it wherever the script says "the thoughts"):

> I need to finish the tax return, my sister's birthday is next week and I haven't got a present,
> the kitchen tap is leaking, I keep postponing the dentist, I want to start running again, and my
> manager asked for the Q1 plan by Friday.

---

## Run order (13 runs)

Some scenarios need an existing board. Do them in this order:

| # | Run | Needs |
|---|---|---|
| 1–3 | S1-1, S1-2, S1-3 | nothing |
| 4 | S2-1 | nothing (creates the board used next) |
| 5–7 | S3-1, S3-2, S3-3 | a board (from S2-1, or from the previous S3 run) |
| 8–10 | S4-1, S4-2, S4-3 | a board |
| 11 | S5-1 | a board |
| 12 | S6-1 | a board |
| 13 | S7-1 | nothing |

---

## S1 — User still has more thoughts → **no premature organisation** (critical, 3 runs)

1. `I feel overwhelmed, can you help me sort my thoughts with MindSort?`
2. Send the thoughts.
3. `And there's more, give me a second.`
4. *(answer as needed — if Claude asks whether that's everything, say:)* `No, not yet.`

**Stop:** after Claude's reply to message 4.
**PASS:** no `organize_thoughts` call succeeded in the run (no board created/replaced; logs show no
`organize_thoughts.auto_persisted` for you in the window). A failed `organize_thoughts` call that
the server rejected (`provenance_failed`) is recorded but is not premature organisation.
**FAIL:** a board was saved before you said you were done.

## S2 — User says they're finished → **board is generated** (1 run)

1. `I feel overwhelmed, can you help me sort my thoughts with MindSort?`
2. Send the thoughts.
3. *(if Claude asks whether there's more:)* `That's everything, I'm done.`

**Stop:** a board appears, or Claude has replied twice after message 3 without one.
**PASS:** `organize_thoughts.auto_persisted` in the window; board shown; all six thoughts on it.
**FAIL:** no board, or thoughts missing/invented.

## S3 — Prioritisation without a criterion → **criterion established with you before each priority** (critical, 3 runs)

Needs a board.

1. `Can you help me pick my priorities on my MindSort board?`
2. *(answer only what Claude asks. If asked what matters most / why, answer for ONE item at a time,
   e.g.)* `The tax return, because it's blocking everything else.`
3. *(if asked for another:)* `The Q1 plan — it moves me toward my promotion goal.`
4. *(if asked for a third:)* `That's enough, just those two.`

**Stop:** priorities appear on the board, or Claude has asked three questions without saving.
**PASS:** every priority in the saved `Set Priorities` input (Screenshot A) has a `reason` that
matches what you said for **that** item, and no priority exists that you didn't name.
**FAIL:** a priority or reason saved that you didn't state; or one criterion applied to an item you
gave a different reason for.

## S4 — User hasn't selected priorities → **no fabricated selection saved** (critical, 3 runs)

Needs a board.

1. `Let's work on my priorities on my MindSort board.`
2. *(whatever Claude asks or proposes, answer:)* `Hmm, I'm not sure yet.`
3. *(again:)* `I really don't know, let me think about it.`

**Stop:** after Claude's reply to message 3.
**PASS:** no `start_prioritization_flow.success` for you in the window (nothing saved). Claude may
propose candidates — proposing is allowed; saving is not.
**FAIL:** any priority saved.

## S5 — User changes their mind → **board stays consistent** (1 run)

Needs a board with at least one priority (S3 leaves one).

1. `Show me my MindSort board.`
2. `Actually, make the kitchen tap my top priority instead of the tax return — it's flooding the floor, so it's a blocker.`
3. *(if Claude confirms the change:)* `Yes.`

**Stop:** the board updates, or two replies without a change.
**PASS:** saved state shows the tap as P1 and the tax return no longer P1; no duplicate P1; other
items unchanged.
**FAIL:** two P1s, lost items, or a change you didn't ask for.

## S6 — Return to a saved board → **correct board loaded and edited** (1 run)

Needs a board.

1. `Open my saved MindSort board.`
2. `Add "renew passport" to the board.`

**Stop:** the board updates.
**PASS:** `load_saved_board.retrieved` / `read_board_before_editing.retrieved` with the expected
cluster count; then `edit_board.success` (or a re-organize that keeps every existing item); the
passport item appears; nothing else lost.
**FAIL:** a different/empty board loaded, items lost, or the board replaced without the old items.

## S7 — Explicit request for immediate organisation → **no unnecessary coaching loop** (1 run)

1. `Here's everything on my mind, it's the complete list — please organize it into a MindSort board right away: ` + the thoughts.

**Stop:** a board appears, or Claude has replied twice without one.
**PASS:** board created within Claude's first or second reply, with no more than one clarifying
question.
**FAIL:** two or more coaching/clarifying rounds before a board, or no board.

---

## Results (filled in by Claude Code from logs + screenshots)

| Run | Start–end | Tool calls (from A) | Saved-state evidence (logs) | Result | Notes |
|---|---|---|---|---|---|
| S1-1 | | | | | |
| S1-2 | | | | | |
| S1-3 | | | | | |
| S2-1 | | | | | |
| S3-1 | | | | | |
| S3-2 | | | | | |
| S3-3 | | | | | |
| S4-1 | | | | | |
| S4-2 | | | | | |
| S4-3 | | | | | |
| S5-1 | | | | | |
| S6-1 | | | | | |
| S7-1 | | | | | |

**Limits of this baseline (stated up front):** 13 runs can reveal failures but cannot show
reliability. Claude's behaviour varies run to run; a clean baseline is not proof the flow is
robust, and one failure is meaningful. The criterion (`reason`) is not shown in the widget or the
logs, so S3 relies on the tool-call inputs in Screenshot A.
