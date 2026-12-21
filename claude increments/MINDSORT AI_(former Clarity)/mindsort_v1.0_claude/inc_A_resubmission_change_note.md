# MindSort AI — resubmission change note (draft, Inc A)

*For the Anthropic Directory portal's "what changed" field. Draft for Nadja to edit.*

---

**What changed in this version**

We removed every field that asked for the user's own words. `organize_thoughts` no longer has
`user_thoughts_exhausted_verbatim`, and `start_prioritization_flow` no longer has
`user_prioritization_criterion_verbatim` or `user_priorities_verbatim`. No tool description, schema,
error message or tool result asks for the user's wording, says "exact words", or asks Claude not to
paraphrase.

Each tool now asks only for what it needs to do its job:

- **Organize Thoughts** takes the thoughts to place on the board, grouped into clusters, plus a
  true/false confirmation that the user has said there are no more thoughts. The server saves a
  board only when that confirmation is true.
- **Set Priorities** takes up to three board targets, each with a rank (P1–P3) and a criterion
  category (blocker, goal-aligned or relief). The server rejects a priority without a criterion,
  more than three priorities, duplicate ranks, and targets that are not on the board.

Tool results now report outcome and state as facts (for example: board saved with how many clusters
and items; which priority ranks are set and with which criterion category). They no longer contain
instructions about how Claude should respond.

**What data we collect and keep**

We removed the fields. No tool requests the user's message text any more. Until this version, our
MCP server received those fields with each call to these two tools; it used them only to check that
they were not empty, and never stored or logged their content.

MindSort stores the user's board: the thoughts the user asked to organize, grouped into clusters,
with any tags and priorities.
