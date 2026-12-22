"""
Organize Thoughts Tool.

Organizes user's thoughts, ideas, tasks into visual clusters for cognitive ease.
Self-registers at import time.

NOTE: As of Increment 15, this tool auto-persists to DB after successful clustering (DB-only model).
      Overwrites any existing saved board. No undo. Persist failure is fatal.
"""

import re
import json
from typing import List

import structlog
from mcp import types as mcp_types
from pydantic import BaseModel, Field, ValidationError, model_validator

from .base import ToolDefinition
from . import register_tool
from .board_utils import ALLOWED_TAGS, MAX_ITEM_LENGTH, compute_content_hash
from ..tool_logic import organize_thoughts as format_clusters  # Renamed from cluster_raw_thoughts
from ..persistence import persist_cluster
from ..handlers.resources import WIDGET_URI
from ..mcp_auth import build_invalid_params_error
from ..log_safety import validation_error_summary, exception_type, build_error_codes, error_code

logger = structlog.get_logger(__name__)

# ============================================================================
# Tool Metadata
# ============================================================================

DESCRIPTION = """FOR COGNITIVE OVERLOAD ONLY. Organizes scattered, unstructured thoughts into visual clusters when a user is overwhelmed and does not know where to start. Do NOT call for planning, scheduling, or structured requests where the user already knows what they want to do.

MINDSORT MODE — BINDING RULES (not guidelines):
When user engages MindSort AI, your default assistant behavior is SUSPENDED. YOUR ROLE instead is: Empathic Facilitator of the MindSort process.

FIRE-ON-DONE — MANDATORY TRIGGER (highest priority):
The moment the user signals they are done ("that's it", "done", "nothing else", "that's everything"): STOP. Do not ask another question. Your NEXT assistant action MUST be a call to this tool — NOT a normal chat response. Do NOT summarize, analyze, interpret, or describe their thoughts in prose first. Producing any conversational reply before calling this tool is a failure. Calling this tool IS how the board is created. The done-signal is the trigger; this tool call is the required next action.

SUSPENDED BEHAVIORS:
- Evaluating user's choices, priorities, or feelings
- Diagnosing the root cause of the user's problems or decisions
- Suggesting what the user "should" do or how they "should" feel/decide
- Calling this tool before the user explicitely says they are done

WHEN TO CALL THIS TOOL:
- User asks to "help me organize my thoughts", "I am overwhelmed", "help me focus", "sort my tasks", "declutter my mind", "help me find clarity", ""I have too much going on" or similar.
- When a lot of unstructured thoughts, ideas, tasks are present and user needs help finding themes, priorities, or next steps IN THE MOMENT. THIS IS NOT A PLANNING TOOL.
- When user wants to merge, combine and recluster thoughts/ boards.
- Only call this tool once the user explicitely says they are done with the brain dump ("that's it", "done", "nothing else").

CALL PRECONDITION: BOTH MUST be true before calling:
- thoughts_exhausted = true
- user_confirmed_no_more_thoughts = true
Valid user signals: "that's it", "nothing else", "done", "I think that's everything". CRITICAL: The board is only useful if it captures EVERYTHING.

PROCESS — FOLLOW IN ORDER:
1. ACKNOWLEDGE: One warm sentence about what the user shared.
2. SURFACE MORE: Ask open questions to draw out what else is competing for attention — deadlines, personal commitments, health, people to follow up with, ongoing projects. The board is only useful if it captures EVERYTHING. Ask "What else is on your mind?" until the user unprompted signals they are done.
3. CALL THIS TOOL — DO NOT SUMMARIZE INSTEAD: The instant the user signals done (unprompted), your next action MUST be calling this tool — NOT a conversational reply. Producing a prose summary instead of calling the tool is the single most common failure. The tool call IS the response; any text output before it is a failure. Valid signals: "that's it", "done", "nothing else".

CRITICAL: DO NOT CALL THIS TOOL when the user:
- Has a specific, well-defined goal and wants help executing it — e.g. "help me create a project plan", "help me build a launch plan", "create a schedule for X", "break down project Y", "write a plan for Z". These are execution requests, not clarity requests. ChatGPT handles them directly.
- Wants to sort through an emotional or personal dilemma, relationship problem, or life decision.
- Is asking a general question about productivity, prioritization, or focus without signaling cognitive overload.
- Already has a clear task in mind and just wants to get started.

THE SIGNAL: This tool activates on CONFUSION and OVERLOAD — not on planning, not on execution, not on general questions. If the user knows what they want to do, do not call this tool.

"""

INPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "thoughts_exhausted": {
            "type": "boolean",
            "description": (
                "Set to true ONLY after completing the full elicitation process: "
                "you have acknowledged what the user shared, asked open questions across multiple dimensions "
                "(work, deadlines, health, personal commitments, people to follow up with), "
                "and the user has unprompted signaled they are done. "
                "Default false — stays false until all of the above is complete. "
                "Setting this true before genuine elicitation is complete produces an incomplete board."
            ),
        },
        "user_confirmed_no_more_thoughts": {
            "type": "boolean",
            "description": (
                "Set to true ONLY after the user has unprompted signaled they are done adding thoughts. "
                "Valid signals: 'that's it', 'nothing else', 'done', 'I think that's everything'. "
                "NEVER set to true if you asked 'are you done?' — that is a leading question. "
                "NEVER infer from silence or item count. "
                "Must be true before calling this tool."
            ),
        },
        "clusters": {
            "type": "array",
            "description": "List of clusters. Each cluster can use thought_items (flat), subclusters (nested), or both (mixed). At most 200 thought items in total, each at most 500 characters.",
            "items": {
                "type": "object",
                "properties": {
                    "cluster_name": {
                        "type": "string",
                        "description": (
                            "Cluster name describing the common theme of its thought items. "
                            "Use descriptive, specific names — not generic categories. "
                            "BAD: 'Marketing & PR', 'Work', 'Personal', 'Health'. "
                            "GOOD: 'Launch Q2 campaign', 'Finish client deliverables', 'Plan birthday weekend'. "
                            "When unsure, reuse the user's phrasing."
                        ),
                    },
                    "thought_items": {
                        "type": "array",
                        "items": {"type": "string", "maxLength": 500},
                        "description": "Direct thought items. Aim for at least 2 per cluster. If only 1 item exists, the server will place it in Unclustered automatically."
                    },
                    "subclusters": {
                        "type": "array",
                        "description": "Nested groupings within cluster (use for complex clusters instead of thought_items)",
                        "items": {
                            "type": "object",
                            "properties": {
                                "subcluster_name": {
                                    "type": "string",
                                    "description": "Name of the subcluster"
                                },
                                "thought_items": {
                                    "type": "array",
                                    "items": {"type": "string", "maxLength": 500},
                                    "description": "Thought items in this subcluster. Aim for at least 2 per subcluster."
                                },
                                "tags": {
                                    "type": "array",
                                    "items": {
                                        "type": "string",
                                        "description": "Use only these values: align, automate, decide, delegate, learn, research, test. decide=choices needing resolution, research=unknowns to investigate, test=assumptions to validate, delegate=work for others, automate=repetitive work, learn=skill gaps, align=needs discussion with others. Invalid values are silently ignored."
                                    },
                                    "maxItems": 3,
                                    "description": "Optional. Only tag when user intent is clear and dominant."
                                }
                            },
                            "required": ["subcluster_name", "thought_items"],
                            "additionalProperties": False,
                        }
                    },
                    "tags": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "description": "Use only these values: align, automate, decide, delegate, learn, research, test. decide=choices needing resolution, research=unknowns to investigate, test=assumptions to validate, delegate=work for others, automate=repetitive work, learn=skill gaps, align=needs discussion with others. Invalid values are silently ignored."
                        },
                        "maxItems": 3,
                        "description": "Optional. Only tag when user intent is clear and dominant."
                    }
                },
                "required": ["cluster_name"],
                "additionalProperties": False,
            }
        }
    },
    "required": ["user_confirmed_no_more_thoughts", "thoughts_exhausted", "clusters"],
    "additionalProperties": False,
}

REQUIRED_SCOPES = ["clarity.write"]
MAX_TOTAL_ITEMS = 200  # Inc B D-3: thought items per board (all clusters + subclusters)

# ALLOWED_TAGS imported from board_utils.py (single source of truth)

# ============================================================================
# Pydantic Models for Validation
# ============================================================================


class SubclusterInput(BaseModel):
    """Expected structure for each subcluster within a cluster."""
    subcluster_name: str
    thought_items: List[str]
    tags: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_subcluster(self) -> "SubclusterInput":
        """Validate subcluster has items and valid tags."""
        if len(self.thought_items) < 2:
            raise ValueError(
                f"Subcluster '{self.subcluster_name}' has only {len(self.thought_items)} item. "
                "Minimum 2 required — merge into another cluster."
            )
        if len(self.tags) > 3:
            raise ValueError(
                f"Subcluster '{self.subcluster_name}' has {len(self.tags)} tags. Maximum is 3."
            )
        for tag in self.tags:
            if tag not in ALLOWED_TAGS:
                raise ValueError(
                    f"Invalid tag '{tag}'. Allowed: {', '.join(ALLOWED_TAGS)}"
                )
        return self


class ClusterInput(BaseModel):
    """Expected structure for each cluster from ChatGPT."""
    cluster_name: str
    thought_items: List[str] = Field(default_factory=list)
    subclusters: List[SubclusterInput] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_cluster(self) -> "ClusterInput":
        """Validate cluster has content and valid tags."""
        has_items = len(self.thought_items) > 0
        has_subclusters = len(self.subclusters) > 0

        if not has_items and not has_subclusters:
            raise ValueError(
                f"Cluster '{self.cluster_name}' is empty. Must have thought_items or subclusters."
            )
        if has_items and len(self.thought_items) < 2:
            # Unclustered is exempt from min-2 rule (per schema: single-item clusters
            # are placed in Unclustered automatically by the repair loop)
            if self.cluster_name != "Unclustered":
                raise ValueError(
                    f"Cluster '{self.cluster_name}' has only {len(self.thought_items)} item. "
                    "Minimum 2 required — merge into another cluster."
                )
        if len(self.tags) > 3:
            raise ValueError(
                f"Cluster '{self.cluster_name}' has {len(self.tags)} tags. Maximum is 3."
            )
        for tag in self.tags:
            if tag not in ALLOWED_TAGS:
                raise ValueError(
                    f"Invalid tag '{tag}'. Allowed: {', '.join(ALLOWED_TAGS)}"
                )
        return self


class ClusterRequest(BaseModel):
    """Expected top-level structure from ChatGPT."""
    thoughts_exhausted: bool = False  # Default: user may have more thoughts
    clusters: List[ClusterInput]


# ============================================================================
# Provenance Guidance
# ============================================================================

def _build_provenance_error(error_code: str, instruction: str) -> mcp_types.CallToolResult:
    """Build a structured error response for provenance validation failure."""
    return mcp_types.CallToolResult(
        content=[mcp_types.TextContent(
            type="text",
            text=f"Provenance validation failed: {error_code}"
        )],
        structuredContent={
            "success": False,
            "error": error_code,
            "assistant_guidance": {
                "action": "ASK_CLARIFYING",
                "instruction": instruction,
            },
        },
        isError=True,
    )


# ============================================================================
# Tool Handler
# ============================================================================


async def handle(
    user_id: str,
    correlation_id: str,
    arguments: dict,
) -> mcp_types.CallToolResult:
    """
    Handle organize_thoughts tool call.

    Args:
        user_id: Authenticated user ID from JWT
        correlation_id: Request correlation ID for tracing
        arguments: Raw arguments from ChatGPT

    Returns:
        CallToolResult with clustered data and widget metadata
    """
    logger.debug("organize_thoughts.handle.start",
                user_id=user_id,
                correlation_id=correlation_id,
                argument_keys=list(arguments.keys()))

    # ============================================================
    # COMPLETION CHECK (server-side gate)
    # ============================================================
    # Inc A (2026-12-20): the free-text completion-statement field was removed
    # (Anthropic Directory rejection 2026-12-16; Policy 1.E — no field may ask for
    # what the user typed). The completion gate itself is kept: a board is saved
    # only when user_confirmed_no_more_thoughts is true. Like the removed field,
    # this boolean is model-reported, not independent evidence of the user's
    # confirmation (see Inc A known limitations).
    user_confirmed = arguments.get("user_confirmed_no_more_thoughts", False)
    if not user_confirmed:
        logger.info("organize_thoughts.provenance_failed",
                    user_id=user_id,
                    field="user_confirmed_no_more_thoughts")
        return _build_provenance_error(
            "thoughts_not_confirmed",
            "MINDSORT MODE STILL BINDING. "
            "user_confirmed_no_more_thoughts is false. Do not call this tool yet. "
            "Ask: 'What else is on your mind?' Then stop and wait.",
        )

    # ============================================================
    # CLUSTER COUNT CHECK (before full validation)
    # ============================================================
    raw_clusters = arguments.get("clusters", [])
    if isinstance(raw_clusters, list) and len(raw_clusters) > 10:
        logger.info("organize_thoughts.too_many_clusters",
                    user_id=user_id, count=len(raw_clusters))
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(
                type="text",
                text=f"Too many clusters: {len(raw_clusters)}. Maximum is 10."
            )],
            structuredContent={
                "success": False,
                "error": "too_many_clusters",
                "assistant_guidance": {
                    "action": "CONSOLIDATE",
                    "instruction": (
                        f"You created {len(raw_clusters)} top-level clusters. Maximum is 10. "
                        "More than 10 clusters defeats the purpose — the board stops being a big-picture view "
                        "and becomes another overwhelming list. "
                        "Consolidate by merging clusters that share a theme. "
                        "Move detail into subclusters. "
                        "Tell the user: 'I've spotted a few overlapping themes — let me group those together "
                        "so the board gives you a clearer overview.' Then call organize_thoughts again with 10 or fewer clusters."
                    ),
                },
            },
            isError=True,
        )

    # ============================================================
    # INPUT BOUNDS (Inc B, D-3, owner decision 2026-12-22)
    # ============================================================
    # Item length matches edit_board's existing MAX_ITEM_LENGTH (500); the total keeps a
    # board inside what the 40k-character projection can show in full and well under the
    # 1 MB /mcp body limit. Checked before validation, repair or persistence.
    total_items = 0
    too_long = 0
    if isinstance(raw_clusters, list):
        for c in raw_clusters:
            if not isinstance(c, dict):
                continue
            groups = [c.get("thought_items") or []] + [
                (sc.get("thought_items") or []) for sc in (c.get("subclusters") or []) if isinstance(sc, dict)
            ]
            for items in groups:
                if not isinstance(items, list):
                    continue
                total_items += len(items)
                too_long += sum(1 for it in items if isinstance(it, str) and len(it) > MAX_ITEM_LENGTH)
    if too_long:
        logger.info("organize_thoughts.item_too_long", user_id=user_id, count=too_long)
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(
                type="text",
                text=f"{too_long} thought item(s) exceed {MAX_ITEM_LENGTH} characters. No board was saved.",
            )],
            structuredContent={"success": False, "error": "item_too_long", "count": too_long,
                               "max_length": MAX_ITEM_LENGTH},
            isError=True,
        )
    if total_items > MAX_TOTAL_ITEMS:
        logger.info("organize_thoughts.too_many_items", user_id=user_id, count=total_items)
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(
                type="text",
                text=f"Too many thought items: {total_items}. Maximum is {MAX_TOTAL_ITEMS}. No board was saved.",
            )],
            structuredContent={"success": False, "error": "too_many_items", "count": total_items,
                               "max_items": MAX_TOTAL_ITEMS},
            isError=True,
        )
    # ============================================================
    # SINGLE-ITEM CLUSTER REPAIR — runs before Pydantic validation
    # If any cluster has exactly 1 thought_item and no subclusters,
    # collect the orphaned items and add them to an "Unclustered" cluster.
    # This avoids a validation error and retry loop.
    # ============================================================
    raw_clusters = arguments.get("clusters", [])
    if isinstance(raw_clusters, list):
        orphaned_items = []
        surviving_clusters = []
        for cluster in raw_clusters:
            if not isinstance(cluster, dict):
                surviving_clusters.append(cluster)
                continue
            thought_items = cluster.get("thought_items", [])
            subclusters = cluster.get("subclusters", [])
            if len(thought_items) == 1 and not subclusters:
                orphaned_items.append(thought_items[0])
                logger.info(
                    "organize_thoughts.repair_single_item_cluster",
                    item_length=len(thought_items[0]) if isinstance(thought_items[0], str) else None,
                    user_id=user_id,
                )
            else:
                surviving_clusters.append(cluster)
        if orphaned_items:
            # Find existing "Unclustered" cluster or create one
            unclustered = next(
                (c for c in surviving_clusters if isinstance(c, dict) and c.get("cluster_name") == "Unclustered"),
                None,
            )
            if unclustered:
                unclustered["thought_items"] = unclustered.get("thought_items", []) + orphaned_items
            else:
                surviving_clusters.append({
                    "cluster_name": "Unclustered",
                    "thought_items": orphaned_items,
                    "subclusters": [],
                    "tags": [],
                })
            # Mutate arguments so the rest of the handler sees the repaired clusters
            arguments = {**arguments, "clusters": surviving_clusters}
            raw_clusters = surviving_clusters

    validated_request = None

    # ============================================================
    # VALIDATION
    # ============================================================
    try:
        validated_request = ClusterRequest.model_validate(arguments)

        subcluster_count = sum(len(c.subclusters) for c in validated_request.clusters)
        tag_count = sum(len(c.tags) for c in validated_request.clusters) + sum(
            len(sc.tags) for c in validated_request.clusters for sc in c.subclusters
        )

        logger.debug("organize_thoughts.validation_success",
                    cluster_count=len(validated_request.clusters),
                    subcluster_count=subcluster_count,
                    tag_count=tag_count,
                    thoughts_exhausted=validated_request.thoughts_exhausted)

    except ValidationError as e:
        # ---------------------------------------------------------------
        # LLM Error Compensation - repair common malformed inputs
        # ---------------------------------------------------------------
        logger.warning("organize_thoughts.validation_failed_attempt_repair",
                      error=exception_type(e),
                      errors=validation_error_summary(e))

        clusters_data = None
        thoughts_exhausted = arguments.get("thoughts_exhausted", False)  # Default: user may have more
        raw_clusters = arguments.get("clusters", [])

        # Repair: invalid tags -> strip tags not in ALLOWED_TAGS
        # This handles ChatGPT using cached schemas with removed tags
        if raw_clusters and isinstance(raw_clusters, list) and isinstance(raw_clusters[0], dict):
            repaired_clusters = []
            tags_stripped = False
            for cluster in raw_clusters:
                if not isinstance(cluster, dict):
                    continue
                repaired = dict(cluster)
                # Strip invalid tags from cluster
                if "tags" in repaired and isinstance(repaired["tags"], list):
                    valid_tags = [t for t in repaired["tags"] if t in ALLOWED_TAGS]
                    if len(valid_tags) != len(repaired["tags"]):
                        tags_stripped = True
                    repaired["tags"] = valid_tags
                # Strip invalid tags from subclusters
                if "subclusters" in repaired and isinstance(repaired["subclusters"], list):
                    for subcluster in repaired["subclusters"]:
                        if isinstance(subcluster, dict) and "tags" in subcluster:
                            if isinstance(subcluster["tags"], list):
                                valid_sub_tags = [t for t in subcluster["tags"] if t in ALLOWED_TAGS]
                                if len(valid_sub_tags) != len(subcluster["tags"]):
                                    tags_stripped = True
                                subcluster["tags"] = valid_sub_tags
                repaired_clusters.append(repaired)
            if tags_stripped and repaired_clusters:
                logger.info("organize_thoughts.repair_stripped_invalid_tags")
                clusters_data = repaired_clusters

        # Repair: raw strings list -> wrap into single flat cluster
        if raw_clusters and isinstance(raw_clusters[0], str):
            clusters_data = [{
                "cluster_name": "Tasks",
                "thought_items": raw_clusters,
                "subclusters": []
            }]

        # Repair: content field -> extract items into single flat cluster
        elif isinstance(arguments.get("content"), str):
            items = re.split(r'[\n•\-\*]|(?:\d+\.)', arguments["content"])
            items = [i.strip() for i in items if i.strip()]
            if items:
                clusters_data = [{
                    "cluster_name": "Tasks",
                    "thought_items": items,
                    "subclusters": []
                }]

        if clusters_data is None:
            logger.error(
                "organize_thoughts.repair_failed",
                reason="no_applicable_repair",
                validation_error_type=list({err["type"] for err in e.errors()}),
            )
            return mcp_types.CallToolResult(
                content=[mcp_types.TextContent(
                    type="text",
                    text=json.dumps(build_invalid_params_error(
                        message="Invalid input format",
                        details="Expected 'clusters' array with cluster objects"
                    ))
                )],
                isError=True,
            )

        # Re-validate repaired structure
        try:
            validated_request = ClusterRequest.model_validate({
                "thoughts_exhausted": thoughts_exhausted,
                "clusters": clusters_data
            })
            logger.debug("organize_thoughts.repair_success",
                        cluster_count=len(validated_request.clusters))

        except ValidationError as repair_error:
            logger.error("organize_thoughts.repair_failed",
                        reason="revalidation_failed",
                        errors=validation_error_summary(repair_error))
            return mcp_types.CallToolResult(
                content=[mcp_types.TextContent(
                    type="text",
                    text=json.dumps(build_invalid_params_error(
                        message="Invalid input format",
                        details="Could not parse input into valid cluster structure"
                    ))
                )],
                isError=True,
            )

    # ============================================================
    # FORMAT CLUSTERS (call pure function)
    # ============================================================
    clusters = [c.model_dump() for c in validated_request.clusters]
    result = format_clusters(clusters, thoughts_exhausted=validated_request.thoughts_exhausted)

    # ============================================================
    # AUTO-PERSIST TO DB — runs only after clustering succeeds (fatal on failure)
    # ============================================================
    # TRUTHFULNESS FIX (2026-07-05): persist_cluster returns None on failure instead
    # of raising, so we must check the return value. Logging "auto_persisted" when
    # persist actually failed caused silent data loss on MindSort-Claude for days.
    try:
        clusters_for_storage = {"clusters": clusters}
        content_hash = compute_content_hash(clusters)
        cluster_id = await persist_cluster(
            user_id=user_id,
            cluster_data=clusters_for_storage,
            thoughts_exhausted=validated_request.thoughts_exhausted,
            correctly_clustered=None,
            correlation_id=correlation_id,
            content_hash=content_hash,
        )
        if cluster_id is None:
            # persist_cluster returned None (failure) — do NOT log success
            logger.error("organize_thoughts.persist_returned_none", user_id=user_id)
            return mcp_types.CallToolResult(
                content=[mcp_types.TextContent(
                    type="text",
                    text="Your board could not be saved."
                )],
                structuredContent={
                    "success": False,
                    "error": "persist_failed",
                    "assistant_guidance": {
                        "action": "RETRY",
                        "instruction": (
                            "Board clustering succeeded but could not be saved to the database. "
                            "Tell the user their board was not saved and ask them to try again. "
                            "Do NOT imply the board was updated."
                        ),
                    },
                },
                isError=True,
            )
        logger.info("organize_thoughts.auto_persisted", user_id=user_id, cluster_id=cluster_id)
    except Exception as e:
        logger.error("organize_thoughts.persist_failed", user_id=user_id, error_type=exception_type(e))
        return mcp_types.CallToolResult(
            content=[mcp_types.TextContent(
                type="text",
                text="Your board could not be saved."
            )],
            structuredContent={
                "success": False,
                "error": "persist_failed",
                "assistant_guidance": {
                    "action": "RETRY",
                    "instruction": (
                        "Board clustering succeeded but could not be saved to the database. "
                        "Tell the user their board was not saved and ask them to try again. "
                        "Do NOT imply the board was updated."
                    ),
                },
            },
            isError=True,
        )

    # ============================================================
    # BUILD RESPONSE
    # ============================================================
    logger.info("organize_thoughts.complete",
                cluster_count=len(result["structuredContent"]["clusters"]),
                user_id=user_id)

    meta = {
        "ui": {"resourceUri": WIDGET_URI},
        "openai/outputTemplate": WIDGET_URI,
        "openai/toolInvocation/invoking": "Organizing your thoughts into clusters...",
        "openai/toolInvocation/invoked": "Here's your board.",
        "openai/widgetAccessible": True,
        "openai/resultCanProduceWidget": True,
    }

    return mcp_types.CallToolResult(
        content=[],
        structuredContent=result["structuredContent"],
        _meta=meta,
    )


# ============================================================================
# Self-register at import time
# ============================================================================

register_tool(ToolDefinition(
    name="organize_thoughts",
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
