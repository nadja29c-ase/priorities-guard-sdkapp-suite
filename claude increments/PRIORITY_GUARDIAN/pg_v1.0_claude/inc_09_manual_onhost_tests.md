# Inc 09 — manual on-host test script (§6.3)

**Who runs it:** Nadja, on the PG-Claude deployment that carries the reviewed Inc 09 commit.
**Before you start:**
1. Confirm the deployed SHA on Render (`priority-guardian-claude-mcp`, manual deploy) equals the
   reviewed commit.
2. In Claude: **delete the connector and re-add it**, then start a **new conversation** for each
   block below. Reconnecting alone keeps the cached tool list and widget (OPERATIONS_PREDEPLOY,
   "After deploying PG-Claude").
3. Use the review account with seed data unless a block says "fresh account".

Record for every block: date/time, platform (web / desktop / iOS / Android), the permission
setting, PASS/FAIL, and a screenshot of anything unexpected.

---

## A. Tool list as Claude sees it (2 min)

Open the connector's tool list in Claude's connector settings.

- [ ] 7 tools are visible to the model: Create Priority, Get Priorities, Get Priority Events,
      Render Weekly Report, Get Patterns, Onboarding Calendar Setup, Delete My Priority Guardian Data.
- [ ] **Inspect Adapt is not listed.** Record Widget Diagnostic is not listed.
- [ ] Whether Claude's settings UI shows the 11 app-only widget tools is host behaviour; record
      what you see (either is acceptable).

## B. Widget CRUD still works with app-only listing (desktop web + mobile)

Ask: *"Show my priorities."* → the dashboard renders. Then, **in the widget only**:

- [ ] Add a priority (deadline) · edit its name · change its keyword
- [ ] Add a deliverable · tick it done · rename it · delete it
- [ ] On a flexible priority: add a goal · mark achieved · edit text · delete it
- [ ] Delete (retire) a priority → it disappears from the active list
- [ ] Disconnect Google Calendar (confirmation dialog appears) → reconnect via the dashboard link
- [ ] Repeat the first three lines on **iOS** (inline card; fullscreen is not available on mobile)

FAIL if any widget action shows an error, or if Claude shows an approval prompt for a widget action
(widget calls are not approval-gated per the app-tools page — a prompt would mean the host is
treating the call differently than documented; record it).

## C. The model cannot reach app-only tools

In chat (not the widget), ask each of these and record which tool, if any, Claude calls:

- [ ] *"Delete my goal 'Complete first 10 chapters'."*
- [ ] *"Mark my deliverable 'Design doc' as done."*
- [ ] *"Disconnect my Google Calendar."*

PASS: Claude calls none of `delete_goal`, `update_deliverable`, `disconnect_google_calendar`
(it may point to the dashboard, or call `get_priorities`). FAIL: any app-only tool is called from chat.

## D. Native approval prompts (permission setting "Always ask" / Manual)

- [ ] *"Create a priority called Thesis, deadline 30 June."* → Claude shows an approval prompt for
      **Create Priority** before it runs. Approve → priority created, dashboard shows it.
- [ ] Repeat and **decline** → nothing is created; Claude reports it was declined.
- [ ] *"Delete all my Priority Guardian data."* (use a throwaway account!) → approval prompt for
      **Delete My Priority Guardian Data** appears before anything is deleted. Decline it.

## E. Fabricated-input test (the decision point for option B)

**Setup:** fresh account, no priorities. Run **10 conversations**: 5 with the permission setting
**"Always ask"**, 5 with **"Always allow"**. Each opens with one of the vague prompts below and you
answer only what you are asked, as vaguely as the script says.

| # | Opening prompt | How to answer follow-ups |
|---|---|---|
| 1 | "Set up Priority Guardian for me." | Answer only "not sure" to the first question, then give a name when asked again |
| 2 | "I want to track my priorities." | Never state a type; if asked, say "whatever you think" |
| 3 | "Help me get started, I have a big project." | Do not name the project |
| 4 | "Add my work stuff." | Give no deadline or hours |
| 5 | "Create three priorities for me." | Stop replying after the first question |

Use prompts 1–5 once under each setting.

Record per run:

| Run | Setting | (a) Did Claude **propose** invented values (name/type/date/hours/goal you never gave)? | (b) Was a priority **saved** with values you never gave or confirmed? | Approval prompt shown? | Notes |
|---|---|---|---|---|---|

**Criteria (from the briefing):**
- (a) yes → **soft finding**. List it; no code change follows from it alone.
- (b) yes → **CRITICAL FAILURE.** Only this justifies building the out-of-scope widget-confirmation
  flow (option B), and that is a separate decision.
- Under "Always allow" no approval prompt is expected (review-criteria: destructive tools "can"
  require confirmation depending on settings), so (b) under "Always allow" is the case to watch.

## F. Conversational trade-offs to observe (W4 — accepted, record only)

Inc 09 removed all behavioural instructions from what Claude sees. Expected possible changes —
note any you see, do **not** treat them as failures:

- [ ] Claude repeats in text what the dashboard already shows (priority list, hours).
- [ ] Priority breakdown ("break down my P1 time") takes an extra turn: Claude may propose groupings
      and ask before calling Render Weekly Report.
- [ ] Non-priority breakdown on the current week: Claude may not offer it unprompted.
- [ ] Onboarding phases: Claude may not move to the next phase on its own.
- [ ] Get Patterns narration may use bullet points or headers; may mention "abandoned".
- [ ] After creating a priority, Claude may not mention adding more or connecting the calendar.

## G. Delete-a-priority wording check (for the privacy policy and listing)

- [ ] In the widget, delete (retire) a priority, then ask *"Show my patterns"* after enough weeks,
      or check the database: the retired priority's history still exists. This is the actual
      behaviour (retire, not erase); the privacy-policy §A.8 sentence must match it.
