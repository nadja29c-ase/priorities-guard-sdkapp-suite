# (duplicate) — exists because shared list_tools() embeds ChatGPT-specific _meta.
#
# !! NOT COMPARED. This file names no single source file, so the 2026-08-09
# divergence sweep could not compare it. Unswept is not the same as clean.
# See doc/DUPL_DIVERGENCE_SWEEP_2026-08-09.md.
# Reads from mcp_server/clarity/tools/ (source of truth — never modified here).
# Consolidate into shared/ ONLY if this file proves to churn — not preemptively.

from copy import deepcopy

from mcp import types as mcp_types

from mcp_server.clarity.tools import TOOL_REGISTRY
# Import WIDGET_URI from the single production definition (Widget-0 requirement)
from mcp_server.mindsort_claude.handlers.resources_dupl import WIDGET_URI


# Title overrides for tools that don't title-case cleanly (§8.1(a))
_TITLE_OVERRIDES = {
    "start_prioritization_flow": "Set Priorities",
    "read_board_before_editing": "Read Board",
    "delete_my_data": "Delete My Data",
}


def _derive_title(tool_name: str) -> str:
    """Derive title from tool name. Use override if available, else title-case split."""
    if tool_name in _TITLE_OVERRIDES:
        return _TITLE_OVERRIDES[tool_name]
    return " ".join(word.capitalize() for word in tool_name.split("_"))


# destructiveHint overrides for Claude (§8.2)
# start_prioritization_flow writes/overwrites DB priorities; "reversible" is irrelevant to destructiveHint
_CLAUDE_DESTRUCTIVE_HINT_OVERRIDES = {
    "start_prioritization_flow": True,
}


# ============================================================================
# Claude-only description/schema overrides (compliance surface split)
# ============================================================================
#
# mcp_server/clarity/tools/*.py is shared with the published MindSort·OpenAI app
# (mcp_server/clarity/tools/__init__.py reads the same TOOL_REGISTRY). Some of
# those descriptions carry conversational-coaching content — persona assignment,
# "your default assistant behavior is SUSPENDED", scripted dialogue, an
# instruction to obey tool-result content as commands — that is not reproduced
# here for Claude. This section replaces only `description` text (top-level and
# schema-property) for Claude; it never touches the shared files, so ChatGPT's
# behavior is unaffected.
#
# See doc/Claude_Compliance/audit results/MINDSORT_CLAUDE_MCP_TOOL_AUDIT_2026-08-24.md.
#
# delete_my_data: Inc A D4 (2026-12-20) added an entry. Its shared description told
# Claude how to behave ("BEFORE CALLING: Confirm with the user … Only call after they
# confirm"); the Claude text states the precondition and the annotation's effect as
# facts — same treatment PG Inc 09 gave delete_my_priority_guardian_data.
_CLAUDE_DESCRIPTION_OVERRIDES: dict[str, str] = {
    "delete_my_data": """
Permanently deletes the user's saved MindSort AI board: all clusters, thought items, tags and priorities. This cannot be undone. It deletes MindSort AI board data only, not the user's account.

Precondition: the user has explicitly asked to delete their MindSort AI board.
""",

    "organize_thoughts": """
Creates and persists a MindSort board from a complete set of user-provided thoughts, represented in the tool input as visual clusters.

Intended for cognitive-overload or brain-dump requests involving scattered, unstructured thoughts. It is not intended for planning, scheduling, project execution, general productivity questions, or emotional and relationship decisions.

MindSort workflow context: thought collection precedes clustering. This tool validates, normalizes, and persists the clustered representation. Preconditions:
- user_confirmed_no_more_thoughts = true — the user has confirmed that no additional thoughts remain. The server saves a board only when this is true; otherwise the call is rejected and nothing is saved.
- thoughts_exhausted records whether thought collection is complete (true) or the board is an in-progress snapshot (false).
- clusters contains the complete thought set to be placed on the board.

Completion is established by an explicit statement from the user that no additional thoughts remain. Silence and item count are not completion.

The tool also supports replacing or reclustering an existing board from a complete merged thought set. A successful call overwrites the saved board and has no undo.
""",

    "load_saved_board": """
Retrieves the user's saved MindSort board and displays it through the board widget.

Used for explicit board-display requests, such as viewing, showing, or loading the board. It is not a general context-retrieval tool and is not used for planning or unrelated task execution.

For existing-board data needed before merging or reclustering, use read_board_before_editing. For targeted board modifications, use edit_board.

The result represents one of four states: backend error, no saved board, an intentionally empty saved board, or a saved board containing clusters.
""",

    "read_board_before_editing": """
Retrieves the user's saved MindSort board data without rendering the board widget.

Used when the existing board contents are required to construct a complete merged or reclustered board before an organize_thoughts call—for example, when adding many thoughts or reorganizing existing clusters.

It is not used for displaying the board, general context retrieval, planning, or unrelated requests. Explicit board-display requests use load_saved_board. Targeted additions, renames, deletions, tags, or priority changes use edit_board.

The result states whether a saved board exists and whether it is empty, and contains the complete board text (cluster and subcluster names, thought items, tags) inside a <board_data> block. A board too large to show in full is reported as such, with cluster names and item counts only.
""",

    "start_prioritization_flow": """
Applies and persists up to three user-selected priority assignments on an existing MindSort board. The saved board is fetched automatically.

MindSort prioritization uses a criterion the user chooses for each priority—progress toward a goal, removal of a blocker, or relief—and board targets the user selects. This tool records those decisions; it does not infer or choose priorities.

Preconditions: each assignment is a board target the user selected, with the criterion the user chose for that priority as its reason (blocker, goal-aligned or relief). Each priority can have its own criterion. Each target is one the user named themselves. A target the assistant proposed and the user only accepted is not a user-named priority.

Priorities named in a call are set. Priorities already on the board but not named in the call are kept, unless their rank is assigned to a different target in the same call. An empty priorities list clears all priorities. Maximum: three assignments; each rank (P1, P2, P3) once.

Cluster and subcluster targets are identified with name. Individual thought-item targets are identified with item_index and parent_name.
""",

    "edit_board": """
Performs targeted modifications on an existing MindSort board. Supported changes include adding a small number of items, renaming or deleting board elements, adding or removing tags, setting or clearing priorities, and applying batches of specific operations.

The saved board is fetched automatically; no board payload is accepted. A call without a saved board is rejected.

This tool is appropriate for:
- One to three targeted additions with known destination clusters
- Specific renames, deletions, tags, or priority changes
- Several clearly specified operations supplied through the operations array
- Reassigning or swapping priorities already present on the board

Four or more new thoughts, ambiguous placement, or requests to reorganize the board require the complete-board flow: read_board_before_editing followed by organize_thoughts.

Initial priority selection based on a prioritization criterion uses start_prioritization_flow rather than edit_board. For set_priority, the same precondition applies: each target is one the user named themselves; a target the assistant proposed and the user only accepted is not a user-named priority. set_priority records the rank only: re-ranking a target keeps the criterion already stored for it, and a target without an existing priority gets no criterion. Priorities with a criterion are set through start_prioritization_flow.

Thought items can be targeted by their text as it appears on the board (matching ignores letter case and leading or trailing spaces), with parent_name when the same text appears in more than one place. If both text and item_index are supplied, item_index takes precedence.
""",
}

# Claude-only schema *property description* patches, applied after deepcopy() of the shared
# input_schema. Each path is walked from the schema root; only the "description" string at
# that path is replaced. type/enum/required/pattern/additionalProperties/minLength/maxLength
# are never touched here — they stay sourced from the shared registry, so there is nothing
# to drift out of sync with its validation rules.
_CLAUDE_SCHEMA_DESCRIPTION_PATCHES: dict[str, dict[tuple, str]] = {
    # Inc A review (2026-12-21): the shared text said "the exact text of the thought item".
    # "exact" is the wording the automated Directory check flags, and it was inaccurate —
    # matching ignores case and leading/trailing spaces only (board_utils.normalize_name:
    # strip().lower()). ChatGPT keeps the shared text.
    "edit_board": {
        ("properties", "operations"): (
            "Batch mode: several operations applied in order. A call uses either operation "
            "(single) or operations (batch); a call with both is rejected. If any operation "
            "fails, none of the batch is saved."
        ),
        # Inc A follow-up (2026-12-21): set_priority carries the same user-named
        # precondition as start_prioritization_flow, so suggested priorities are not a
        # valid input on either tool. Description-only.
        ("properties", "rank"): (
            "Rank for the set_priority operation (P1, P2 or P3). The target is one the user "
            "named themselves; a target the assistant proposed and the user only accepted is "
            "not a user-named priority."
        ),
        ("properties", "operations", "items", "properties", "rank"): (
            "Rank for a set_priority operation (P1, P2 or P3). The target is one the user "
            "named themselves; a target the assistant proposed and the user only accepted is "
            "not a user-named priority."
        ),
        ("properties", "text"): (
            "For add_thought_item: the text to add. For set_priority, clear_priority and "
            "delete_thought_item: the text of the thought item to target, as it appears on the "
            "board — an alternative to item_index. Matching ignores letter case and leading "
            "or trailing spaces. If item_index is also provided, item_index takes precedence; "
            "parent_name narrows the match when the same text appears in more than one cluster."
        ),
        ("properties", "operations", "items", "properties", "text"): (
            "For add_thought_item: the text to add. For set_priority, clear_priority and "
            "delete_thought_item: the text of the thought item to target, as it appears on the "
            "board (matching ignores letter case and leading or trailing spaces). item_index takes "
            "precedence if both are provided."
        ),
    },
    "organize_thoughts": {
        ("properties", "thoughts_exhausted"): (
            "True when the user has explicitly indicated that the thought-collection "
            "stage is complete; false saves the board as an in-progress snapshot. "
            "Silence or item count does not establish completion."
        ),
        ("properties", "user_confirmed_no_more_thoughts"): (
            "True when the user explicitly confirms that no additional thoughts remain. "
            "The confirmation is user-provided rather than inferred. Required to be true "
            "for the board to be saved."
        ),
        # Inc B (F08): the shared texts said "Aim for at least 2" (subclusters with fewer are
        # rejected), "Use only these values" and "Only tag when user intent is clear and
        # dominant" (directives). Stated as the actual input rules, Claude-only.
        ("properties", "clusters", "items", "properties", "thought_items"): (
            "Direct thought items of the cluster. A cluster with exactly one item and no "
            "subclusters is moved into an Unclustered cluster by the server."
        ),
        ("properties", "clusters", "items", "properties", "subclusters"): (
            "Optional nested groupings within the cluster."
        ),
        ("properties", "clusters", "items", "properties", "subclusters", "items", "properties", "thought_items"): (
            "Thought items in this subcluster. Minimum 2; a subcluster with fewer items is rejected."
        ),
        ("properties", "clusters", "items", "properties", "tags"): (
            "Optional, up to 3. A tag marks the dominant kind of attention a cluster needs."
        ),
        ("properties", "clusters", "items", "properties", "tags", "items"): (
            "Allowed values: align, automate, decide, delegate, learn, research, test. "
            "decide = choices needing resolution, research = unknowns to investigate, "
            "test = assumptions to validate, delegate = work for others, automate = repetitive "
            "work, learn = skill gaps, align = needs discussion with others. Values outside "
            "this list are dropped."
        ),
        ("properties", "clusters", "items", "properties", "subclusters", "items", "properties", "tags"): (
            "Optional, up to 3. A tag marks the dominant kind of attention a subcluster needs."
        ),
        ("properties", "clusters", "items", "properties", "subclusters", "items", "properties", "tags", "items"): (
            "Allowed values: align, automate, decide, delegate, learn, research, test (meanings "
            "as for cluster tags). Values outside this list are dropped."
        ),
        ("properties", "clusters", "items", "properties", "cluster_name"): (
            "Name representing the common theme of the contained thought items. "
            "Specific theme names are preferred over broad labels such as Work, "
            "Personal, Health, or Tasks. User wording is retained when it already "
            "identifies the theme clearly."
        ),
    },
    "start_prioritization_flow": {
        ("properties", "priorities"): (
            "Priority assignments to set (maximum 3). Each target is one the user named themselves. A target the assistant proposed and the user only accepted is not a user-named priority. "
            "Assignments already on the board "
            "but not listed here are kept unless their rank is given to another target in "
            "this call; an empty list clears all priorities. Cluster and subcluster targets "
            "use name; thought-item targets use item_index with parent_name."
        ),
        ("properties", "priorities", "items", "properties", "reason"): (
            "The prioritization criterion the user chose for this priority, as a category: "
            "blocker (removing an obstacle), goal-aligned (progress toward a stated goal) or "
            "relief (reducing mental load or stress). Each priority has its own criterion."
        ),
    },
}


def _patch_schema_descriptions(schema: dict, patches: dict[tuple, str]) -> dict:
    """
    Apply description-only patches to a deep-copied input_schema, by path.

    Only the "description" string at each path is replaced. Every other schema
    keyword at that path — type, enum, required, pattern, additionalProperties,
    minLength, maxLength, items — is left exactly as the shared registry defined
    it, so there is nothing here to drift out of sync with its validation rules.
    """
    for path, new_description in patches.items():
        node = schema
        for key in path:
            node = node[key]
        node["description"] = new_description
    return schema


# ============================================================================
# Widget-producing tools (Widget-0)
# ============================================================================
# These tools get _meta.ui.resourceUri pointing to the Claude widget.
# Verified from clarity/tools/ register_tool() blocks — do not guess.
# See inc_03_widget0.md "Widget-producing tools" section.
#
# Tools that produce widget output:
#   - organize_thoughts: WIDGET_URI
#   - load_saved_board: WIDGET_URI
#   - start_prioritization_flow: WIDGET_URI
#   - edit_board: WIDGET_URI
#
# Tools that do NOT produce widget output (keep _meta=None):
#   - read_board_before_editing: explicitly "Never produces widget"
#   - delete_my_data: no widget output
_WIDGET_PRODUCING_TOOLS = {
    "organize_thoughts",
    "load_saved_board",
    "start_prioritization_flow",
    "edit_board",
}


# ============================================================================
# Advertisement allowlist — what MindSort-Claude tells Claude exists
# ============================================================================
# THE CONTRACT THIS FILE PREVIOUSLY LACKED. Advertisement used to be derived
# implicitly from "whatever is in the shared TOOL_REGISTRY", so a tool added to
# shared code for EITHER platform was silently advertised on the OTHER. That is
# how `_diagnostic_tiny_widget` — an OpenAI-only diagnostic (inc_91, 1bbd16c) —
# came to be advertised to Claude while being absent from Claude's TOOL_SCOPES,
# i.e. advertised but guaranteed to 403 at scope enforcement.
#
# ALLOWLIST, NOT AN EXCLUSION SET OR A registry∩TOOL_SCOPES INTERSECTION.
# Failure asymmetry is the reason: a mistake here fails as OMISSION (an intended
# tool doesn't appear — loud, caught in the first test conversation), never as
# OVER-EXPOSURE (a tool appears that shouldn't — the failure that actually
# happened, and stayed invisible for six weeks until a compliance audit).
#
# Advertisement and authorization are DISTINCT concerns and are deliberately not
# conflated: TOOL_SCOPES answers "may this caller invoke it?"; this set answers
# "should Claude know it exists?". Adding a Claude tool therefore needs BOTH.
#
# Do NOT replace this with a naming convention (e.g. skipping "_"-prefixed
# names) — that is brittle and semantic by accident.
CLAUDE_ADVERTISED_TOOLS = {
    "organize_thoughts",
    "load_saved_board",
    "read_board_before_editing",
    "start_prioritization_flow",
    "edit_board",
    "delete_my_data",
}


async def list_tools_for_claude() -> list[mcp_types.Tool]:
    """
    Build MCP Tool list from registry for Claude.

    Rules:
    - Advertises ONLY tools named in CLAUDE_ADVERTISED_TOOLS — deliberately a
      subset of the shared registry, which also carries OpenAI-only tools
    - Derives title from tool name
    - Applies destructiveHint overrides for Claude
    - Widget-producing tools get _meta.ui.resourceUri; others get _meta=None
    - Returns tools sorted by name for deterministic output
    """
    tools = []

    # Sort by name for deterministic output
    for tool_def in sorted(TOOL_REGISTRY.values(), key=lambda t: t.name):
        # Advertisement allowlist — see CLAUDE_ADVERTISED_TOOLS above.
        # Anything in the shared registry that Claude does not claim is skipped.
        if tool_def.name not in CLAUDE_ADVERTISED_TOOLS:
            continue

        # Build annotations (camelCase kwargs, snake_case sources)
        annotations = mcp_types.ToolAnnotations(
            title=_derive_title(tool_def.name),
            readOnlyHint=tool_def.read_only_hint,
            destructiveHint=_CLAUDE_DESTRUCTIVE_HINT_OVERRIDES.get(
                tool_def.name, tool_def.destructive_hint
            ),
            openWorldHint=tool_def.open_world_hint,
        )

        # Widget-producing tools get _meta.ui.resourceUri (Widget-0)
        # Non-widget tools keep _meta=None
        if tool_def.name in _WIDGET_PRODUCING_TOOLS:
            tool_meta = {"ui": {"resourceUri": WIDGET_URI}}
        else:
            tool_meta = None

        # Claude-only description/schema overrides — see block above. Falls through to
        # the shared registry's text for any tool/field with no override entry.
        description = _CLAUDE_DESCRIPTION_OVERRIDES.get(tool_def.name, tool_def.description)
        input_schema = deepcopy(tool_def.input_schema)
        if tool_def.name in _CLAUDE_SCHEMA_DESCRIPTION_PATCHES:
            input_schema = _patch_schema_descriptions(
                input_schema, _CLAUDE_SCHEMA_DESCRIPTION_PATCHES[tool_def.name]
            )

        tool = mcp_types.Tool(
            name=tool_def.name,
            description=description,
            inputSchema=input_schema,
            _meta=tool_meta,
        )

        # Set annotations unconditionally (PG pattern; annotations is a declared SDK field)
        tool.annotations = annotations

        tools.append(tool)

    return tools
