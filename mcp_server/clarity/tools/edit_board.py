"""
Edit Board Tool.

Single-operation mutations on an existing board.
Handles priorities, renames, and deletes.

Self-registers at import time.
"""

from typing import List, Optional
import copy

import structlog
from mcp import types as mcp_types
from pydantic import BaseModel, ValidationError, field_validator

from .base import ToolDefinition
from . import register_tool
from ..handlers.resources import WIDGET_URI
from ..tool_logic import enrich_clusters
from .board_utils import (
    VALID_RANKS,
    ALLOWED_TAGS,
    MAX_TAGS_PER_CONTAINER,
    MAX_ITEM_LENGTH,
    PriorityInput,
    apply_priorities,
    clear_all_priorities,
    compute_content_hash,
    normalize_name,
    match_all_by_name,
)
from ..persistence import get_cluster, persist_cluster
from ..log_safety import validation_error_summary, exception_type, build_error_codes, error_code

logger = structlog.get_logger(__name__)

# ============================================================================
# Constants
# ============================================================================

VALID_OPERATIONS = {
    "set_priority",
    "clear_priority",
    "rename_cluster",
    "rename_subcluster",
    "delete_cluster",
    "delete_subcluster",
    "delete_thought_item",
    "clear_all_priorities",
    "add_thought_item",
    "add_tag",
    "remove_tag",
}

# ============================================================================
# Error Messages
# ============================================================================

ERROR_BACKEND_UNAVAILABLE = "Your board could not be loaded right now, so no edits were saved. Please try again in a moment."
ERROR_NO_BOARD = "No board found. Create one with organize_thoughts first."
ERROR_INVALID_OPERATION = "Invalid operation. Supported: set_priority, clear_priority, rename_cluster, rename_subcluster, delete_cluster, delete_subcluster, delete_thought_item, clear_all_priorities, add_thought_item, add_tag, remove_tag"
ERROR_MISSING_TARGET = "Target not specified. Provide target_name or item_index + parent_name."
ERROR_CLUSTER_NOT_FOUND = "Cluster '{name}' not found."
ERROR_SUBCLUSTER_NOT_FOUND = "Subcluster '{name}' not found in '{parent}'."
ERROR_ITEM_NOT_FOUND = "Item index {index} not found in '{parent}'."
ERROR_MISSING_NEW_NAME = "new_name required for rename operation."
ERROR_MISSING_RANK = "rank required for set_priority operation."
ERROR_PARENT_NOT_FOUND = "Parent '{parent}' not found."
ERROR_MISSING_TEXT = "text required for add_thought_item operation."
ERROR_MISSING_TAG = "tag required for add_tag/remove_tag operation."
ERROR_INVALID_TAG = f"Invalid tag. Must be one of: {', '.join(sorted(ALLOWED_TAGS))}"
ERROR_TAG_LIMIT = "'{name}' already has 3 tags (maximum). Remove a tag first."
ERROR_TAG_NOT_FOUND = "Tag '{tag}' not found on '{name}'."
ERROR_AMBIGUOUS_NAME = "'{name}' exists as both a cluster and subcluster. Please rename one to make it unique."
# Raised when >1 container of the SAME type matches after normalization. Covers both
# case variants ("Foo"/"foo") and exact duplicates ("Tasks"/"Tasks" under different
# parents) — after normalization those are the same condition: one key, several
# stored entries. Distinct from ERROR_AMBIGUOUS_NAME, which is the CROSS-type case.
ERROR_DUPLICATE_NAME = (
    "More than one {kind} on your board matches '{name}'. Names that differ only by "
    "capitalisation or surrounding spaces are treated as the same name. Rename one so "
    "they are distinct, then try again."
)
ERROR_NAME_COLLISION = "A cluster named '{name}' already exists. Choose a different name."
ERROR_SUBCLUSTER_NAME_COLLISION = "A subcluster named '{name}' already exists in '{parent}'. Choose a different name."
ERROR_TEXT_TOO_LONG = f"Text exceeds maximum length of {MAX_ITEM_LENGTH} characters."
ERROR_MIXED_MODE = "Use 'operation' (single) OR 'operations' (batch), not both."
ERROR_NO_OPERATION = "Provide 'operation' (single) or 'operations' (batch)."
ERROR_EMPTY_BATCH = "Batch operations list cannot be empty."
ERROR_ITEM_TEXT_NOT_FOUND = "Thought item '{text}' not found on board."
ERROR_ITEM_TEXT_AMBIGUOUS = "'{text}' found in multiple containers ({parents}). Provide parent_name to disambiguate."
ERROR_TOO_MANY_ADDITIONS = (
    "Too many items to add at once. edit_board is for 1–3 targeted additions. "
    "For 4 or more new thoughts, use read_board_before_editing → merge → organize_thoughts."
)

# ============================================================================
# Tool Metadata
# ============================================================================

NAME = "edit_board"

DESCRIPTION = """
CRITICAL PRECONDITION: Only call this tool if a board has been confirmed to exist in the current conversation — via a prior successful call to load_saved_board, read_board_before_editing, or organize_thoughts in THIS session. Do not assume a board exists based on user intent or context. If no board is confirmed, do not call edit_board.

PURPOSE: Targeted, surgical edits to an existing board. Use for specific changes: add items, rename clusters, delete items, set priorities. Supports single operations and batches of multiple operations in one call.
Do NOT use this when the user wants to add many new thoughts or recluster the board. For that, use read_board_before_editing → merge thoughts → organize_thoughts.
Use this when user wants to MODIFY their current board, NOT CREATE A NEW ONE.

WHEN TO CALL:
- User says "add X to Y" (use add_thought_item) — for 1–3 targeted additions where you know exactly which cluster each item belongs to.
- User says "add these items to my board" with a short specific list of 1–3 items → use add_thought_item in batch mode via operations array.
- If the user wants to add 4 or more new thoughts, or the items don't clearly map to existing clusters, do NOT use edit_board. Use read_board_before_editing → merge → organize_thoughts instead. Adding many new thoughts is a reclustering operation, not a surgical edit.
- Use this for any targeted edits, even when multiple specific edits are requested at once.
- User says "tag X as research" (use add_tag)
- User says "remove the research tag from X" (use remove_tag)
- To target a specific thought item (set/clear priority, delete):
  Use text="exact item text" (case-insensitive, whitespace-tolerant).
  Prefer text over item_index — you usually do not know item_index.
  If item_index is also provided, item_index takes precedence.
  If the same text appears in multiple clusters, add parent_name to disambiguate.
- User wants to REASSIGN OR SWAP an existing priority that is already set on the board (use set_priority). Example: "change my P2 to something else", "move P1 to the other cluster".
NEVER use set_priority if you are currently in a prioritization conversation — meaning the user just answered the criterion question or is still naming their priorities for the first time. In that case, always use start_prioritization_flow, even if the user's wording sounds like a direct board edit (e.g. "p2: Follow up on payments"). The prioritization conversation takes precedence over any general board-edit rule.
- User says "rename X to Y" (use rename_cluster/rename_subcluster)
- User says "delete X" or "remove X" (use delete_cluster/delete_subcluster/delete_thought_item)
- User says "clear my priorities" (use clear_all_priorities)
- User requests multiple changes at once (use operations array)
  Example: "Rename X to Y and make it P1" → batch with rename_cluster + set_priority

Requires a saved board. Use organize_thoughts to create one if none saved. 
The board is fetched automatically — do NOT pass a board field. Only pass operation(s) and targeting fields.

AFTER TOOL RETURNS: Confirm the change was made. Your board has been updated.
"""

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "operation": {
            "type": "string",
            "enum": ["set_priority", "clear_priority", "rename_cluster", "rename_subcluster", "delete_cluster", "delete_subcluster", "delete_thought_item", "clear_all_priorities", "add_thought_item", "add_tag", "remove_tag"],
            "description": "The edit operation to perform"
        },
        "target_name": {
            "type": "string",
            "description": "Cluster or subcluster name to target"
        },
        "parent_name": {
            "type": "string",
            "description": "Parent container name (for subclusters, thought items, and add_thought_item)"
        },
        "item_index": {
            "type": "integer",
            "description": "0-based index for thought item targeting"
        },
        "rank": {
            "type": "string",
            "enum": ["P1", "P2", "P3"],
            "description": "For set_priority operation"
        },
        "new_name": {
            "type": "string",
            "description": "For rename operations"
        },
        "text": {
            "type": "string",
            "description": (
                "For add_thought_item: the text to add. "
                "For set_priority, clear_priority, delete_thought_item: "
                "the exact text of the thought item to target — use this instead of item_index. "
                "Matching is case-insensitive and whitespace-tolerant. "
                "If item_index is also provided, item_index takes precedence. "
                "Add parent_name if the same text might appear in multiple clusters."
            ),
            "maxLength": MAX_ITEM_LENGTH
        },
        "tag": {
            "type": "string",
            "description": "For add_tag/remove_tag operations. Valid values: align, automate, decide, delegate, learn, research, test. Invalid values will be rejected with a clear error message."
        },
        "operations": {
            "type": "array",
            "description": "Batch mode: multiple operations applied in order. Use EITHER 'operation' (single) OR 'operations' (batch), not both.",
            "items": {
                "type": "object",
                "properties": {
                    "operation": {
                        "type": "string",
                        "enum": list(VALID_OPERATIONS)
                    },
                    "target_name": {"type": "string"},
                    "parent_name": {"type": "string"},
                    "item_index": {"type": "integer"},
                    "rank": {"type": "string", "enum": ["P1", "P2", "P3"]},
                    "new_name": {"type": "string"},
                    "text": {
                        "type": "string",
                        "description": (
                            "For add_thought_item: text to add. "
                            "For set_priority, clear_priority, delete_thought_item: "
                            "exact text of the thought item to target. Case-insensitive. "
                            "item_index takes precedence if both provided."
                        ),
                        "maxLength": MAX_ITEM_LENGTH
                    },
                    "tag": {"type": "string", "description": "For add_tag/remove_tag. Valid values: align, automate, decide, delegate, learn, research, test."}
                },
                "required": ["operation"],
                "additionalProperties": False,
            }
        }
    },
    "required": [],
    "additionalProperties": False,
}

REQUIRED_SCOPES = ["clarity.write"]

# ============================================================================
# Pydantic Models
# ============================================================================


class SingleOperation(BaseModel):
    """One edit operation (for batch mode)."""
    operation: str
    target_name: Optional[str] = None
    parent_name: Optional[str] = None
    item_index: Optional[int] = None
    rank: Optional[str] = None
    new_name: Optional[str] = None
    text: Optional[str] = None
    tag: Optional[str] = None

    @field_validator("item_index", mode="before")
    @classmethod
    def coerce_item_index(cls, v):
        """Coerce float to int (LLM sometimes sends 0.0 instead of 0)."""
        if v is None:
            return None
        if isinstance(v, float):
            return int(v)
        return v


class EditBoardRequest(BaseModel):
    """Request structure — single or batch mode (board fetched from DB)."""
    # Single mode
    operation: Optional[str] = None
    target_name: Optional[str] = None
    parent_name: Optional[str] = None
    item_index: Optional[int] = None
    rank: Optional[str] = None
    new_name: Optional[str] = None
    text: Optional[str] = None
    tag: Optional[str] = None
    # Batch mode
    operations: Optional[List[SingleOperation]] = None

    @field_validator("item_index", mode="before")
    @classmethod
    def coerce_item_index(cls, v):
        """Coerce float to int (LLM sometimes sends 0.0 instead of 0)."""
        if v is None:
            return None
        if isinstance(v, float):
            return int(v)
        return v


# ============================================================================
# Helper Functions
# ============================================================================


class _AmbiguousContainerName(Exception):
    """
    Raised by a resolver when MORE THAN ONE container of the requested type matches
    after normalization. Carries a ready-formatted user-facing message.

    WHY AN EXCEPTION AND NOT AN (result, error) TUPLE — this is a deliberate design
    choice, not laziness. The resolvers have ~14 call sites. Returning an extra error
    slot would mean 14 places that must remember to check it, and any one that forgot
    would silently fall back to first-match-wins — reintroducing precisely the silent
    mispick this increment exists to remove. An exception cannot be forgotten: an
    unhandled one is a loud failure, never a quiet wrong answer. Caught once, at the
    dispatch boundary (_dispatch_operation).
    """

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _resolve_one(matches: List[dict], name: str, kind: str) -> Optional[dict]:
    """
    Apply the 0 / 1 / >1 rule to a candidate set.

    zero -> None (caller raises its own domain-appropriate not-found error)
    one  -> that container
    many -> _AmbiguousContainerName (fail closed; NEVER first-match-wins)

    The >1 branch is load-bearing well beyond error quality: apply_priorities matches
    board-wide and fans out to every match, so "exactly one eligible container" is what
    makes a resolved stored name a unique handle. See the invariant block in
    board_utils.apply_priorities.
    """
    if not matches:
        return None
    if len(matches) > 1:
        raise _AmbiguousContainerName(ERROR_DUPLICATE_NAME.format(kind=kind, name=name))
    return matches[0]


def _stored_name_of(container: dict, container_type: Optional[str]) -> Optional[str]:
    """
    The container's OWN stored name — the canonical handle for Requirement 3.

    Read off the resolved object, so it is by construction the string apply_priorities
    will compare against. Deriving it any other way (re-searching, title-casing, echoing
    the caller) reintroduces the mismatch this exists to prevent.
    """
    if container_type == "subcluster":
        return container.get("subcluster_name")
    return container.get("cluster_name")


def _find_cluster(clusters: List[dict], name: str) -> Optional[dict]:
    """Find a cluster by normalized name. Raises _AmbiguousContainerName if >1 matches."""
    return _resolve_one(match_all_by_name(clusters, "cluster_name", name), name, "cluster")


def _find_subcluster(clusters: List[dict], name: str, parent_name: Optional[str] = None) -> tuple:
    """
    Find a subcluster by normalized name, optionally scoped to a normalized parent.

    Returns: (subcluster, parent_cluster) or (None, None) if not found.
    Raises _AmbiguousContainerName if >1 subcluster matches within the searched scope.

    Scope note: when parent_name is given the search is confined to that parent, so a
    same-named subcluster under a DIFFERENT parent neither resolves nor triggers
    ambiguity — that is the candidate-domain rule. Without parent_name the whole board
    is the domain, so duplicates across parents DO trigger ambiguity.
    """
    matches = []
    for cluster in clusters:
        if parent_name and normalize_name(cluster.get("cluster_name")) != normalize_name(parent_name):
            continue
        for sc in match_all_by_name(cluster.get("subclusters", []), "subcluster_name", name):
            matches.append((sc, cluster))

    if not matches:
        return None, None
    if len(matches) > 1:
        raise _AmbiguousContainerName(ERROR_DUPLICATE_NAME.format(kind="subcluster", name=name))
    return matches[0]


def _find_container(clusters: List[dict], name: str) -> tuple:
    """
    Find a container (cluster or subcluster) by name.

    Returns: (container, container_type, parent_cluster)
             container_type is "cluster" or "subcluster"
    """
    # Check clusters first
    cluster = _find_cluster(clusters, name)
    if cluster:
        return cluster, "cluster", None

    # Check subclusters
    subcluster, parent = _find_subcluster(clusters, name)
    if subcluster:
        return subcluster, "subcluster", parent

    return None, None, None


def _check_ambiguous_name(clusters: List[dict], name: str) -> Optional[str]:
    """
    CROSS-TYPE ambiguity: does this name exist as BOTH a cluster and a subcluster?

    Returns error message if ambiguous, None if OK.

    This is the "both types" limb of the candidate-domain rule and applies ONLY to
    operations that genuinely accept either type (tag ops, and set/clear_priority by
    target_name). Typed operations — delete_cluster, rename_subcluster and friends —
    must NOT call this: a same-named subcluster does not make a cluster ambiguous when
    the operation can only mean a cluster.

    SAME-TYPE duplication ("Foo"/"foo", or two subclusters both "Tasks") is a different
    condition, caught by _resolve_one / _find_subcluster raising _AmbiguousContainerName.

    Comparison is normalized, so a cluster "X" and a subcluster "x" collide here exactly
    as "X"/"X" would. Left un-normalized, this check would silently stop firing the
    moment the resolvers started matching case-insensitively.
    """
    normalized = normalize_name(name)
    cluster_names = {normalize_name(c.get("cluster_name")) for c in clusters}
    subcluster_names = {
        normalize_name(s.get("subcluster_name"))
        for c in clusters
        for s in c.get("subclusters", [])
    }

    if normalized in cluster_names and normalized in subcluster_names:
        return ERROR_AMBIGUOUS_NAME.format(name=name)
    return None


def _find_thought_item_by_text(
    clusters: List[dict],
    text: str,
    parent_name: Optional[str] = None,
) -> tuple:
    """
    Find a thought item by text (normalized: stripped, lowercased).

    Precedence:
    - If parent_name provided: search that container first.
      If found there, return immediately.
      If not found there, fall through to board-wide search.
    - Board-wide search: collect all matches.
      Single match → return it.
      Multiple matches → return disambiguation error.

    Returns: (item_index, resolved_parent_name, error_message)
      On success: (int, str, None)
      On failure: (None, None, str)
    """
    # Uses the SAME shared normalizer as container matching. The local strip().lower()
    # this replaces was the original — and, until this increment, the only — normalized
    # matcher in the file; container names have now been aligned to it rather than the
    # other way round.
    normalized_text = normalize_name(text)

    def search_container(container: dict, container_name: str) -> Optional[tuple]:
        for i, item in enumerate(container.get("thought_items", [])):
            item_text = item if isinstance(item, str) else item.get("text", "")
            if normalize_name(item_text) == normalized_text:
                return (i, container_name)
        return None

    # If parent_name provided — search that container first.
    # The parent match is normalized, and the name reported back is the container's
    # STORED name, never `parent_name`. Callers feed this return value straight into
    # PriorityInput.parent_name, so echoing the caller's string here would smuggle a raw
    # name into apply_priorities and silently no-op the priority (Requirement 3).
    if parent_name:
        normalized_parent = normalize_name(parent_name)
        for cluster in clusters:
            stored_cluster = cluster.get("cluster_name", "")
            if normalize_name(stored_cluster) == normalized_parent:
                match = search_container(cluster, stored_cluster)
                if match:
                    return match[0], match[1], None
            for sub in cluster.get("subclusters", []):
                stored_sub = sub.get("subcluster_name", "")
                if normalize_name(stored_sub) == normalized_parent:
                    match = search_container(sub, stored_sub)
                    if match:
                        return match[0], match[1], None
        # parent_name provided but item not found in it — fall through to board-wide

    # Board-wide search
    matches = []
    for cluster in clusters:
        match = search_container(cluster, cluster.get("cluster_name", ""))
        if match:
            matches.append(match)
        for sub in cluster.get("subclusters", []):
            match = search_container(sub, sub.get("subcluster_name", ""))
            if match:
                matches.append(match)

    if not matches:
        return None, None, ERROR_ITEM_TEXT_NOT_FOUND.format(text=text)

    # Group matches by parent container
    parents_map: dict = {}
    for idx, parent in matches:
        parents_map.setdefault(parent, []).append(idx)

    # Same container (possibly duplicates) → pick first occurrence
    if len(parents_map) == 1:
        parent_name_resolved = next(iter(parents_map))
        return parents_map[parent_name_resolved][0], parent_name_resolved, None

    # Multiple containers → real ambiguity, require parent_name
    parent_list = ", ".join(f"'{p}'" for p in parents_map.keys())
    return None, None, ERROR_ITEM_TEXT_AMBIGUOUS.format(text=text, parents=parent_list)


# ============================================================================
# Operation Handlers
# ============================================================================


def _existing_reason(node) -> Optional[str]:
    """The criterion already stored on a board node's priority, if any (Inc B F04).

    set_priority carries no reason field, and apply_priorities writes
    {"rank", "reason"} for every target it is given — so re-ranking a target that
    already has a priority used to overwrite its criterion with None. Carrying the
    stored reason forward keeps it. A target with no existing priority gets None:
    criteria are recorded through start_prioritization_flow (owner decision D-1).
    """
    if not isinstance(node, dict):
        return None
    pr = node.get("priority")
    if not isinstance(pr, dict):
        return None
    reason = pr.get("reason")
    return reason if isinstance(reason, str) and reason.strip() else None


def _op_set_priority(clusters: List[dict], target_name: Optional[str],
                     parent_name: Optional[str], item_index: Optional[int],
                     rank: Optional[str], text: Optional[str] = None) -> tuple:
    """
    Set priority on target. Returns (updated_clusters, error_message).
    Error is None on success.
    """
    if not rank:
        return None, ERROR_MISSING_RANK
    if rank not in VALID_RANKS:
        return None, f"Invalid rank: {rank}. Must be P1, P2, or P3."

    # Text-based thought item targeting (fallback when item_index not known).
    # item_index takes precedence if both provided.
    # target_name means cluster/subcluster targeting, so skip text resolution.
    if item_index is None and text and not target_name:
        resolved_index, resolved_parent, error = _find_thought_item_by_text(
            clusters, text, parent_name
        )
        if error:
            return None, error
        item_index = resolved_index
        parent_name = resolved_parent

    # ========================================================================
    # REQUIREMENT 3 — CANONICAL NAME FORWARD. Read before touching either branch.
    # ========================================================================
    # apply_priorities is an EXACT matcher (see its docstring). Every name handed to
    # it below MUST be the resolved container's STORED name, captured at resolution —
    # never `target_name`/`parent_name`, which are whatever the caller typed.
    #
    # Before normalization this was accidentally safe: the resolvers were byte-exact,
    # so any name that resolved was already identical to the stored one. Normalizing
    # the resolvers destroys that guarantee. Passing the raw string now produces
    # error=None with the priority silently NOT set — measured, and strictly worse
    # than the not-found error this increment replaces.
    if item_index is not None:
        # Targeting a thought item
        if not parent_name:
            return None, ERROR_MISSING_TARGET

        # Verify parent exists
        container, container_type, _ = _find_container(clusters, parent_name)
        if not container:
            return None, ERROR_PARENT_NOT_FOUND.format(parent=parent_name)

        # Verify item_index is valid
        items = container.get("thought_items", [])
        if item_index < 0 or item_index >= len(items):
            return None, ERROR_ITEM_NOT_FOUND.format(index=item_index, parent=parent_name)

        # Canonical parent name — apply_priorities keys items (parent_name, index).
        canonical_parent = _stored_name_of(container, container_type)
        priority = PriorityInput(item_index=item_index, parent_name=canonical_parent, rank=rank,
                                 reason=_existing_reason(items[item_index]))
    elif target_name:
        # Targeting a cluster or subcluster — a BOTH-TYPES operation, so cross-type
        # ambiguity applies (Q3: this check is new here; previously a name that was both
        # a cluster and a subcluster silently resolved to the cluster).
        error = _check_ambiguous_name(clusters, target_name)
        if error:
            return None, error

        container, container_type, _ = _find_container(clusters, target_name)
        if not container:
            return None, ERROR_CLUSTER_NOT_FOUND.format(name=target_name)

        # Canonical container name, not the caller's string.
        priority = PriorityInput(name=_stored_name_of(container, container_type), rank=rank,
                                 reason=_existing_reason(container))
    else:
        return None, ERROR_MISSING_TARGET

    # Use apply_priorities to handle global uniqueness
    updated = apply_priorities(clusters, [priority])
    return updated, None


def _op_clear_priority(clusters: List[dict], target_name: Optional[str],
                       parent_name: Optional[str], item_index: Optional[int],
                       text: Optional[str] = None) -> tuple:
    """
    Clear priority from target. Returns (updated_clusters, error_message).
    """
    result = copy.deepcopy(clusters)

    # Text-based thought item targeting. item_index takes precedence if both provided.
    # target_name means cluster/subcluster targeting, so skip text resolution.
    if item_index is None and text and not target_name:
        resolved_index, resolved_parent, error = _find_thought_item_by_text(
            clusters, text, parent_name
        )
        if error:
            return None, error
        item_index = resolved_index
        parent_name = resolved_parent

    if item_index is not None:
        # Targeting a thought item
        if not parent_name:
            return None, ERROR_MISSING_TARGET

        container, container_type, parent_cluster = _find_container(result, parent_name)
        if not container:
            return None, ERROR_PARENT_NOT_FOUND.format(parent=parent_name)

        items = container.get("thought_items", [])
        if item_index < 0 or item_index >= len(items):
            return None, ERROR_ITEM_NOT_FOUND.format(index=item_index, parent=parent_name)

        # Clear priority on the item
        item = items[item_index]
        if isinstance(item, dict):
            item["priority"] = None
        # String items don't have priority, nothing to clear

    elif target_name:
        # Targeting a cluster or subcluster — BOTH-TYPES, so cross-type ambiguity applies.
        # Q3: new here, and deliberately SYMMETRIC with _op_set_priority. Leaving clear
        # un-checked while set errors would mean "set priority on ambiguous X" fails but
        # "clear priority on ambiguous X" silently picks the cluster — an inconsistency
        # that would itself become a bug report.
        #
        # No canonicalization needed on this path: it mutates the resolved container
        # object directly and never reaches apply_priorities, so Requirement 3 does not
        # apply. Check the two are still different before "fixing" the asymmetry.
        error = _check_ambiguous_name(result, target_name)
        if error:
            return None, error

        container, container_type, _ = _find_container(result, target_name)
        if not container:
            return None, ERROR_CLUSTER_NOT_FOUND.format(name=target_name)

        container["priority"] = None
    else:
        return None, ERROR_MISSING_TARGET

    return result, None


def _op_rename_cluster(clusters: List[dict], target_name: Optional[str],
                       new_name: Optional[str]) -> tuple:
    """Rename a cluster."""
    if not target_name:
        return None, ERROR_MISSING_TARGET
    if not new_name:
        return None, ERROR_MISSING_NEW_NAME

    result = copy.deepcopy(clusters)
    cluster = _find_cluster(result, target_name)
    if not cluster:
        return None, ERROR_CLUSTER_NOT_FOUND.format(name=target_name)

    # Destination collision. _find_cluster is normalized now, so renaming "Bar" -> "FOO"
    # when a cluster "foo" exists is correctly a collision.
    #
    # THE `is not cluster` IDENTITY GUARD IS WHAT MAKES CASING-ONLY RENAMES WORK, and it
    # only works because it compares OBJECT IDENTITY, not names. Renaming "foo" -> "FOO"
    # resolves `existing` to the very object being renamed, so this is not a collision
    # and the rename proceeds — which is the whole point of allowing a user to fix their
    # own capitalisation. Replace this with a name comparison and that legitimate rename
    # starts failing against itself.
    #
    # _find_cluster may raise _AmbiguousContainerName here (destination matching several
    # clusters), which is correct: renaming INTO an already-duplicated name must not be
    # resolved by guessing.
    existing = _find_cluster(result, new_name)
    if existing is not None and existing is not cluster:
        return None, ERROR_NAME_COLLISION.format(name=new_name)

    cluster["cluster_name"] = new_name
    return result, None


def _op_rename_subcluster(clusters: List[dict], target_name: Optional[str],
                          parent_name: Optional[str], new_name: Optional[str]) -> tuple:
    """Rename a subcluster."""
    if not target_name:
        return None, ERROR_MISSING_TARGET
    if not new_name:
        return None, ERROR_MISSING_NEW_NAME

    result = copy.deepcopy(clusters)
    subcluster, parent = _find_subcluster(result, target_name, parent_name)

    if not subcluster:
        if parent_name:
            return None, ERROR_SUBCLUSTER_NOT_FOUND.format(name=target_name, parent=parent_name)
        return None, ERROR_CLUSTER_NOT_FOUND.format(name=target_name)

    # Destination collision, scoped to the same parent's subclusters. Normalized, with
    # the same object-identity guard as _op_rename_cluster — `sc is not subcluster` is
    # what lets a subcluster fix its own capitalisation ("tasks" -> "Tasks") without
    # colliding with itself. See the longer note there.
    parent_cluster_name = parent.get("cluster_name", "unknown")
    for sc in match_all_by_name(parent.get("subclusters", []), "subcluster_name", new_name):
        if sc is not subcluster:
            return None, ERROR_SUBCLUSTER_NAME_COLLISION.format(name=new_name, parent=parent_cluster_name)

    subcluster["subcluster_name"] = new_name
    return result, None


def _op_delete_cluster(clusters: List[dict], target_name: Optional[str]) -> tuple:
    """Delete a cluster and all its contents."""
    if not target_name:
        return None, ERROR_MISSING_TARGET

    result = copy.deepcopy(clusters)

    # Routed through the one resolver rather than an inline loop. The inline loop was
    # first-match-wins by construction; on a board with "Foo" and "foo" it would delete
    # whichever came first. Deletion is unrecoverable, so this is the site where fail-
    # closed matters most: >1 match raises rather than guesses.
    # CLUSTERS-ONLY domain — a same-named subcluster is irrelevant here.
    cluster = _find_cluster(result, target_name)
    if cluster is None:
        return None, ERROR_CLUSTER_NOT_FOUND.format(name=target_name)

    result.remove(cluster)
    return result, None


def _op_delete_subcluster(clusters: List[dict], target_name: Optional[str],
                          parent_name: Optional[str]) -> tuple:
    """Delete a subcluster and its contents."""
    if not target_name:
        return None, ERROR_MISSING_TARGET

    result = copy.deepcopy(clusters)

    # Routed through the one resolver (was an inline first-match-wins loop, same
    # unrecoverable-deletion hazard as _op_delete_cluster). SUBCLUSTERS-ONLY domain,
    # scoped to the normalized parent when one is given.
    subcluster, parent = _find_subcluster(result, target_name, parent_name)
    if subcluster is None:
        if parent_name:
            return None, ERROR_SUBCLUSTER_NOT_FOUND.format(name=target_name, parent=parent_name)
        return None, ERROR_CLUSTER_NOT_FOUND.format(name=target_name)

    parent.get("subclusters", []).remove(subcluster)
    return result, None


def _op_delete_thought_item(clusters: List[dict], parent_name: Optional[str],
                            item_index: Optional[int],
                            text: Optional[str] = None) -> tuple:
    """Delete a single thought item."""
    # Text-based thought item targeting. item_index takes precedence if both provided.
    if item_index is None and text:
        resolved_index, resolved_parent, error = _find_thought_item_by_text(
            clusters, text, parent_name
        )
        if error:
            return None, error
        item_index = resolved_index
        parent_name = resolved_parent

    if item_index is None:
        return None, ERROR_MISSING_TARGET
    if not parent_name:
        return None, ERROR_MISSING_TARGET

    result = copy.deepcopy(clusters)
    container, _, _ = _find_container(result, parent_name)

    if not container:
        return None, ERROR_PARENT_NOT_FOUND.format(parent=parent_name)

    items = container.get("thought_items", [])
    if item_index < 0 or item_index >= len(items):
        return None, ERROR_ITEM_NOT_FOUND.format(index=item_index, parent=parent_name)

    items.pop(item_index)
    return result, None


def _op_clear_all_priorities(clusters: List[dict]) -> tuple:
    """Clear all priorities from the board."""
    result = clear_all_priorities(clusters)
    return result, None


def _op_add_thought_item(clusters: List[dict], parent_name: Optional[str],
                         text: Optional[str], target_name: Optional[str] = None) -> tuple:
    """Add a thought item to a container."""
    # Fallback: LLM sometimes passes target_name instead of parent_name for add_thought_item
    if not parent_name and target_name:
        parent_name = target_name
    if not parent_name:
        return None, ERROR_PARENT_NOT_FOUND.format(parent="(empty)")
    if not text:
        return None, ERROR_MISSING_TEXT
    if len(text) > MAX_ITEM_LENGTH:
        return None, ERROR_TEXT_TOO_LONG

    # Check for ambiguous name
    error = _check_ambiguous_name(clusters, parent_name)
    if error:
        return None, error

    result = copy.deepcopy(clusters)
    container, _, _ = _find_container(result, parent_name)

    if not container:
        return None, ERROR_PARENT_NOT_FOUND.format(parent=parent_name)

    # Append as string (not object) per spec
    container.setdefault("thought_items", []).append(text)
    return result, None


def _op_add_tag(clusters: List[dict], target_name: Optional[str],
                tag: Optional[str]) -> tuple:
    """Add a tag to a container."""
    if not target_name:
        return None, ERROR_MISSING_TARGET
    if not tag:
        return None, ERROR_MISSING_TAG
    if tag not in ALLOWED_TAGS:
        return None, ERROR_INVALID_TAG

    # Check for ambiguous name
    error = _check_ambiguous_name(clusters, target_name)
    if error:
        return None, error

    result = copy.deepcopy(clusters)
    container, _, _ = _find_container(result, target_name)

    if not container:
        return None, ERROR_CLUSTER_NOT_FOUND.format(name=target_name)

    tags = container.get("tags", [])

    # Silently skip if tag already present (no duplicate)
    if tag in tags:
        return result, None

    # Check tag limit
    if len(tags) >= MAX_TAGS_PER_CONTAINER:
        return None, ERROR_TAG_LIMIT.format(name=target_name)

    tags.append(tag)
    container["tags"] = tags
    return result, None


def _op_remove_tag(clusters: List[dict], target_name: Optional[str],
                   tag: Optional[str]) -> tuple:
    """Remove a tag from a container."""
    if not target_name:
        return None, ERROR_MISSING_TARGET
    if not tag:
        return None, ERROR_MISSING_TAG

    # Check for ambiguous name
    error = _check_ambiguous_name(clusters, target_name)
    if error:
        return None, error

    result = copy.deepcopy(clusters)
    container, _, _ = _find_container(result, target_name)

    if not container:
        return None, ERROR_CLUSTER_NOT_FOUND.format(name=target_name)

    tags = container.get("tags", [])

    if tag not in tags:
        return None, ERROR_TAG_NOT_FOUND.format(tag=tag, name=target_name)

    tags.remove(tag)
    container["tags"] = tags
    return result, None


def _dispatch_operation(clusters: List[dict], op: SingleOperation) -> tuple:
    """
    Route operation to handler. Returns (updated_clusters, error).

    THE SINGLE CATCH POINT for _AmbiguousContainerName. Resolvers raise rather than
    return an error slot so that no call site can forget to check and silently fall
    back to first-match-wins; this is where that becomes an ordinary (None, error)
    result again. Converting to None guarantees zero mutation: callers persist only a
    non-None board, so an ambiguous target cannot partially apply.
    """
    try:
        return _dispatch_operation_inner(clusters, op)
    except _AmbiguousContainerName as exc:
        return None, exc.message


def _dispatch_operation_inner(clusters: List[dict], op: SingleOperation) -> tuple:
    """Route operation to handler. Returns (updated_clusters, error)."""
    if op.operation == "set_priority":
        return _op_set_priority(clusters, op.target_name, op.parent_name, op.item_index, op.rank, op.text)
    elif op.operation == "clear_priority":
        return _op_clear_priority(clusters, op.target_name, op.parent_name, op.item_index, op.text)
    elif op.operation == "add_thought_item":
        return _op_add_thought_item(clusters, op.parent_name, op.text, op.target_name)
    elif op.operation == "add_tag":
        return _op_add_tag(clusters, op.target_name, op.tag)
    elif op.operation == "remove_tag":
        return _op_remove_tag(clusters, op.target_name, op.tag)
    elif op.operation == "rename_cluster":
        return _op_rename_cluster(clusters, op.target_name, op.new_name)
    elif op.operation == "rename_subcluster":
        return _op_rename_subcluster(clusters, op.target_name, op.parent_name, op.new_name)
    elif op.operation == "delete_cluster":
        return _op_delete_cluster(clusters, op.target_name)
    elif op.operation == "delete_subcluster":
        return _op_delete_subcluster(clusters, op.target_name, op.parent_name)
    elif op.operation == "delete_thought_item":
        return _op_delete_thought_item(clusters, op.parent_name, op.item_index, op.text)
    elif op.operation == "clear_all_priorities":
        return _op_clear_all_priorities(clusters)
    else:
        return None, ERROR_INVALID_OPERATION


# ============================================================================
# Tool Handler
# ============================================================================


async def handle(
    user_id: str,
    correlation_id: str,
    arguments: dict,
) -> mcp_types.CallToolResult:
    """
    Edit an existing board with single or batch operations.

    Args:
        user_id: Authenticated user ID from JWT
        correlation_id: Request correlation ID for tracing
        arguments: { operation: "..." } for single mode
                   { operations: [...] } for batch mode

    Returns:
        CallToolResult with edited board and widget metadata
    """
    logger.debug("edit_board.handle.start",
                user_id=user_id,
                correlation_id=correlation_id)

    # Validate request structure
    try:
        request = EditBoardRequest.model_validate(arguments)
    except ValidationError as e:
        logger.warning("edit_board.validation_failed",
                      user_id=user_id,
                      errors=validation_error_summary(e))
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(
                type="text",
                text="Invalid input format. Please provide operation."
            )],
            isError=True,
        )

    # ============================================================
    # FETCH BOARD FROM DB
    # ============================================================
    cluster_record = await get_cluster(user_id=user_id, correlation_id=correlation_id)
    # Inc B (D-2): persistence returns the sentinel {"status": "error"} on a backend 5xx,
    # timeout or exception. It is a non-empty dict, so the "no board" check below never saw
    # it and the tool told the user they had NO board — steering towards organize_thoughts,
    # which overwrites the real board once the backend recovers. Check it first, exactly as
    # load_saved_board / read_board_before_editing do.
    if isinstance(cluster_record, dict) and cluster_record.get("status") == "error":
        logger.warning("edit_board.persistence_error", user_id=user_id)
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(
                type="text",
                text=ERROR_BACKEND_UNAVAILABLE,
            )],
            structuredContent={
                "success": False,
                "error": "backend_unavailable",
                "state_modified": False,
                "assistant_guidance": (
                    "The saved board could not be loaded because of a temporary backend error. "
                    "Tell the user their board could not be loaded right now and nothing was changed; "
                    "ask them to try again in a moment. Do NOT tell them they have no board."
                ),
            },
            isError=True,
        )
    if not cluster_record:
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=ERROR_NO_BOARD)],
            isError=True,
        )

    inner_data = cluster_record.get("cluster_data") or {}
    clusters_data = inner_data.get("clusters") or []

    if not clusters_data:
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=ERROR_NO_BOARD)],
            isError=True,
        )

    # CRITICAL: Check empty batch FIRST (before mode detection)
    if request.operations is not None and len(request.operations) == 0:
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=ERROR_EMPTY_BATCH)],
            isError=True,
        )

    # Determine mode
    if request.operations and request.operation:
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=ERROR_MIXED_MODE)],
            isError=True,
        )

    if not request.operations and not request.operation:
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(type="text", text=ERROR_NO_OPERATION)],
            isError=True,
        )

    # Build ops list
    if request.operations:
        ops = request.operations
    else:
        # Wrap single op
        ops = [SingleOperation(
            operation=request.operation,
            target_name=request.target_name,
            parent_name=request.parent_name,
            item_index=request.item_index,
            rank=request.rank,
            new_name=request.new_name,
            text=request.text,
            tag=request.tag,
        )]

    # ============================================================
    # TOO-MANY-ADDITIONS GUARD
    # If more than 3 add_thought_item operations are requested,
    # redirect to organize_thoughts via instructive error.
    # This is a reclustering operation, not a surgical edit.
    # ============================================================
    add_item_ops = [op for op in ops if op.operation == "add_thought_item"]
    if len(add_item_ops) > 3:
        logger.info("edit_board.too_many_additions",
                    user_id=user_id,
                    count=len(add_item_ops))
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(
                type="text",
                text=ERROR_TOO_MANY_ADDITIONS,
            )],
            structuredContent={
                "success": False,
                "error": "too_many_additions",
                "assistant_guidance": (
                    f"The user wants to add {len(add_item_ops)} new thought items. "
                    "edit_board is for 1–3 targeted additions only. "
                    "This is a reclustering operation. "
                    "Call read_board_before_editing to load the existing board, "
                    "merge the new items into the existing clusters in-model, "
                    "then call organize_thoughts with the full merged cluster set."
                ),
            },
            isError=True,
        )

    # Validate all operations
    for op in ops:
        if op.operation not in VALID_OPERATIONS:
            return mcp_types.CallToolResult(
                content=[mcp_types.TextContent(type="text", text=ERROR_INVALID_OPERATION)],
                isError=True,
            )

    # Execute in order — fail fast
    completed = []

    for i, op in enumerate(ops):
        result, error = _dispatch_operation(clusters_data, op)
        if error:
            # Report which operation failed (1-indexed for user clarity)
            logger.warning("edit_board.operation_failed",
                          user_id=user_id,
                          operation=op.operation,
                          index=i + 1,
                          error_code=error_code(error, _ERROR_CODES))
            return mcp_types.CallToolResult(
                content=[mcp_types.TextContent(
                    type="text",
                    text=f"Operation {i + 1} ({op.operation}) failed: {error} No changes were saved."
                )],
                isError=True,
            )
        clusters_data = result
        completed.append(op.operation)

    # ============================================================
    # AUTO-PERSIST UPDATED BOARD TO DB (fatal on failure)
    # ============================================================
    # TRUTHFULNESS FIX (2026-07-05): persist_cluster returns None on failure instead
    # of raising, so we must check the return value. See organize_thoughts.py.
    try:
        storage_data = {"clusters": clusters_data}
        content_hash = compute_content_hash(clusters_data)
        cluster_id = await persist_cluster(
            user_id=user_id,
            cluster_data=storage_data,
            thoughts_exhausted=False,
            correctly_clustered=None,
            correlation_id=correlation_id,
            content_hash=content_hash,
        )
        if cluster_id is None:
            logger.error("edit_board.persist_returned_none", user_id=user_id)
            return mcp_types.CallToolResult(
                content=[mcp_types.TextContent(
                    type="text",
                    text="Your edits could not be saved."
                )],
                structuredContent={
                    "success": False,
                    "error": "persist_failed",
                    "assistant_guidance": {
                        "action": "RETRY",
                        "instruction": (
                            "Edit operations succeeded but could not be saved to the database. "
                            "Tell the user their edits were not saved and ask them to try again. "
                            "Do NOT imply the board was updated."
                        ),
                    },
                },
                isError=True,
            )
        logger.info("edit_board.auto_persisted", user_id=user_id, cluster_id=cluster_id)
    except Exception as e:
        logger.error("edit_board.persist_failed", user_id=user_id, error_type=exception_type(e))
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(
                type="text",
                text="Your edits could not be saved."
            )],
            structuredContent={
                "success": False,
                "error": "persist_failed",
                "assistant_guidance": {
                    "action": "RETRY",
                    "instruction": (
                        "Edit operations succeeded but could not be saved to the database. "
                        "Tell the user their edits were not saved and ask them to try again. "
                        "Do NOT imply the board was updated."
                    ),
                },
            },
            isError=True,
        )

    # Enrich for widget display
    enriched = enrich_clusters(clusters_data)

    logger.info("edit_board.success",
               user_id=user_id,
               operations=completed)

    # Widget metadata
    meta = {
        "ui": {"resourceUri": WIDGET_URI},
        "openai/outputTemplate": WIDGET_URI,
        "openai/toolInvocation/invoking": "Editing board...",
        "openai/toolInvocation/invoked": "Board updated.",
        "openai/widgetAccessible": True,
        "openai/resultCanProduceWidget": True,
    }

    # Guidance for all operations
    guidance = (
        f"Say one short sentence acknowledging what you found and what changed — "
        f"example: 'Found your board with {len(clusters_data)} clusters. Done, [edit description].' "
        "Then confirm the edit briefly and continue with whatever you were doing with the user."
    )

    return mcp_types.CallToolResult(
        content=[],
        structuredContent={
            "clusters": enriched,
            "assistant_guidance": guidance,
        },
        _meta=meta,
    )


# ============================================================================
# Self-register at import time
# ============================================================================

# Log-safe error codes (Inc B F03): built from this module's ERROR_* templates, so a log
# line carries the template's code, never the formatted message with names or item text.
_ERROR_CODES = build_error_codes(globals(), extra={
    "invalid_rank_value": "Invalid rank: {rank}. Must be P1, P2, or P3.",
})

register_tool(ToolDefinition(
    name=NAME,
    description=DESCRIPTION,
    input_schema=INPUT_SCHEMA,
    required_scopes=REQUIRED_SCOPES,
    widget_uri=WIDGET_URI,
    handle=handle,
    # OpenAI compliance annotations
    read_only_hint=False,  # Auto-persists to DB
    destructive_hint=True,  # Overwrites saved board state in DB
    open_world_hint=False,  # Only affects internal backend
))
