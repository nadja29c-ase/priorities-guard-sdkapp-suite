"""
Inc 09 — PG-Claude Anthropic Directory resubmission: Claude surface tests (§6.1).

Requirements under test (inc_09_directory_resubmission.md §3):
  R1  no field/description/error/result asks for the user's own words verbatim
  R2  descriptions and Claude-visible results state what the tool does, not how
      Claude should behave
  R3  title + correct readOnlyHint/destructiveHint on every tool
  R4  widget-only tools are LISTED with _meta.ui.visibility ["app"]
  W2  inspect_adapt not listed, not callable on Claude
  W3  dispatcher rejects every name outside the Claude surface
  W5  record_widget_diagnostic not listed, not callable on Claude

Every scan runs over the WHOLE Claude tools/list and over every result in the
case set, so a tool added later is covered automatically. Each test's docstring
states which bug would still pass it.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from mcp import types as mcp_types

from mcp_server.priority_guardian.tools import TOOL_REGISTRY
from mcp_server.priority_guardian_claude.tools_list_dupl import (
    CLAUDE_APP_ONLY_TOOL_NAMES,
    CLAUDE_CALLABLE_TOOL_NAMES,
    CLAUDE_EXCLUDED_TOOL_NAMES,
    CLAUDE_MODEL_TOOL_NAMES,
    CLAUDE_SCHEMA_REMOVED_PROPERTIES,
    list_tools_for_claude,
)
from tests.unit.mcp_pg import chatgpt_surface_snapshot as base
from tests.unit.mcp_pg_claude.claude_surface_harness import claude_visible_text, dispatch_all

REPO = Path(__file__).resolve().parents[3]
CLAUDE_WIDGET = REPO / "mcp_server" / "priority_guardian_claude"

# ---------------------------------------------------------------------------
# Banned phrase sets (documented here; inc_09 §6.1 asks for the list)
# ---------------------------------------------------------------------------

# R1 — requesting the user's wording. Matched case-insensitively against the
# serialized tool definition (property NAMES included) and every result text.
R1_PATTERNS = [
    r"verbatim",
    r"\bexact (words|wording|answer|phrasing)\b",
    r"\buser'?s exact\b",
    r"\bcopy[- ]?paste\b",
    r"\bword[- ]for[- ]word\b",
    r"\bdo not paraphrase\b",
    r"\bpreserve the user'?s wording\b",
    r"\bpass (it )?unchanged\b",
    r"\b(user'?s|their) own (words|wording|messages)\b",
    r"\bliteral(ly)? words\b",
]

# R2 — directives about conversation behaviour, tone, scripted dialogue, call
# sequencing, or what Claude should say. "Intended for / Not intended for" scope
# statements and factual preconditions are allowed (Directory Policy 2.A asks
# descriptions to say when a tool applies).
R2_PATTERNS = [
    r"\bimmediately\b",
    r"\bdo not (ask|repeat|narrate|propose|mention|list|suggest|call|offer|congratulate|speculate|guess|add|expand|probe|interpret|judge|describe)\b",
    r"\bdon'?t (ask|repeat|narrate|propose|mention|list|suggest|call)\b",
    r"\bno (user )?confirmation (needed|required)\b",
    r"\bwithout (asking|confirmation)\b",
    r"\byou must\b",
    r"\b(must )?end your response\b",
    r"\b(never|always) (ask|repeat|mention|use|bold|call|interpret|judge|say|suggest|exceed)\b",
    r"\bcritical\b",
    r"\bkeep it (short|brief|conversational|factual)\b",
    r"\btone\b",
    r"\bwarm(ly)?\b",
    r"\bconversational(ly)?\b",
    r"\bnarrat(e|es|ion|ing)\b",
    r"\bbold\b",
    r"\b(ask|tell|remind|invite|encourage|guide|walk|introduce|acknowledge|congratulate|prompt) (the user|them|user)\b",
    r"\bask:",
    r"\bpresent (it|this|both|the)\b",
    r"\bframe (it|this)\b",
    r"\bsay (so|plainly|briefly)\b",
    r"\bbefore calling\b",
    r"\bonly call\b",
    r"\bcall this tool\b",
    r"\bwait for (the )?user\b",
    r"\bempath\w*\b",
    r"\bcoach\w*\b",
    r"\bgently\b",
    r"\bone question\b",
    r"\bjust call\b",
]


def _hits(patterns: list[str], text: str) -> list[str]:
    out = []
    for pat in patterns:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            a, b = max(0, m.start() - 40), min(len(text), m.end() + 40)
            out.append(f"{pat!r}: …{text[a:b]!r}…")
    return out


def _claude_tools() -> dict[str, mcp_types.Tool]:
    return {t.name: t for t in asyncio.run(list_tools_for_claude())}


def _tool_texts(tool: mcp_types.Tool) -> dict[str, str]:
    """Every description in a tool definition, at every nesting level."""
    texts = {"description": tool.description or ""}

    def walk(node, path):
        if isinstance(node, dict):
            if isinstance(node.get("description"), str):
                texts[path] = node["description"]
            for k, v in node.get("properties", {}).items():
                walk(v, f"{path}.{k}")
            if "items" in node:
                walk(node["items"], f"{path}[]")
            for key in ("anyOf", "oneOf", "allOf"):
                for i, sub in enumerate(node.get(key, [])):
                    walk(sub, f"{path}.{key}[{i}]")

    walk(tool.inputSchema, "schema")
    return texts


# Cases: the ChatGPT snapshot set (all 20 registry tools) + Claude create_priority.
CLAUDE_CREATE_CASES = [
    ("claude_create_deadline", "create_priority", {"name": "Launch feature X", "type": "deadline", "deadline": "2030-02-15"}),
    ("claude_create_flexible", "create_priority", {"name": "Learn Rust", "type": "flexible", "weekly_hour_target": 5,
                                                    "checkpoint_date": "2030-02-28", "initial_goal_text": "Complete first 10 chapters"}),
    ("claude_create_missing_name", "create_priority", {"type": "deadline", "deadline": "2030-02-15"}),
    ("claude_create_bad_type", "create_priority", {"name": "X", "type": "someday"}),
    ("claude_create_missing_deadline", "create_priority", {"name": "X", "type": "deadline"}),
    ("claude_create_flex_missing_hours", "create_priority", {"name": "X", "type": "flexible", "checkpoint_date": "2030-02-28", "initial_goal_text": "g"}),
    ("claude_create_flex_zero_hours", "create_priority", {"name": "X", "type": "flexible", "weekly_hour_target": 0, "checkpoint_date": "2030-02-28", "initial_goal_text": "g"}),
    ("claude_create_flex_missing_checkpoint", "create_priority", {"name": "X", "type": "flexible", "weekly_hour_target": 3, "initial_goal_text": "g"}),
    ("claude_create_flex_missing_goal", "create_priority", {"name": "X", "type": "flexible", "weekly_hour_target": 3, "checkpoint_date": "2030-02-28"}),
]
ALL_CASES = base.CASES + CLAUDE_CREATE_CASES


@pytest.fixture(scope="module")
def results():
    return dispatch_all(ALL_CASES)


# ---------------------------------------------------------------------------
# R1
# ---------------------------------------------------------------------------

def test_r1_no_verbatim_wording_anywhere_in_claude_tools_list():
    """R1 over the entire Claude tools/list, serialized (names, descriptions, schemas,
    property names, enums, at every nesting level).

    Still passes: a request for the user's wording phrased in words outside
    R1_PATTERNS (e.g. 'reproduce what the user typed')."""
    findings = []
    for name, tool in _claude_tools().items():
        blob = json.dumps(tool.model_dump(mode="json", by_alias=True), ensure_ascii=False)
        findings += [f"{name}: {h}" for h in _hits(R1_PATTERNS, blob)]
    assert not findings, "\n".join(findings)


def test_r1_no_verbatim_wording_in_any_claude_result(results):
    """R1 over every Claude-visible result text (success and error paths, all cases).

    Still passes: verbatim wording on a code path no case reaches (e.g. timeouts)."""
    findings = []
    for case, res in results.items():
        findings += [f"{case}: {h}" for h in _hits(R1_PATTERNS, claude_visible_text(res))]
    assert not findings, "\n".join(findings)


# ---------------------------------------------------------------------------
# R2
# ---------------------------------------------------------------------------

def test_r2_no_behavioural_directives_in_claude_descriptions():
    """R2 over every description (top-level and every schema property) of every listed tool.

    Still passes: a directive phrased outside R2_PATTERNS (the set is a regression net,
    not a proof of compliance — W6 is the human audit)."""
    findings = []
    for name, tool in _claude_tools().items():
        for field, text in _tool_texts(tool).items():
            findings += [f"{name}.{field}: {h}" for h in _hits(R2_PATTERNS, text)]
    assert not findings, "\n".join(findings)


def test_r2_no_behavioural_directives_in_any_claude_result(results):
    """R2 over every Claude-visible result text, success and error paths.

    Still passes: a directive in a shared-handler summary text on an unexercised path."""
    findings = []
    for case, res in results.items():
        findings += [f"{case}: {h}" for h in _hits(R2_PATTERNS, claude_visible_text(res))]
    assert not findings, "\n".join(findings)


def test_shared_guidance_text_never_reaches_claude(results):
    """No result carries a shared assistant_guidance string, verbatim, to Claude.

    Builds the set of every string-valued guidance the SHARED handlers produced for the
    same cases on ChatGPT and asserts none appears in the Claude text.

    Still passes: a guidance string a shared handler emits only on an unexercised path."""
    chatgpt = base.capture()["results"]
    guidance_strings = set()

    def collect(v):
        if isinstance(v, str) and len(v) > 30:
            guidance_strings.add(v)
        elif isinstance(v, dict):
            for x in v.values():
                collect(x)
        elif isinstance(v, list):
            for x in v:
                collect(x)

    for r in chatgpt.values():
        sc = r.get("structuredContent") or {}
        collect(sc.get("assistant_guidance"))
    assert guidance_strings, "fixture produced no guidance — test would be vacuous"
    for case, res in results.items():
        text = claude_visible_text(res)
        leaked = [g[:60] for g in guidance_strings if g in text]
        assert not leaked, f"{case} leaked shared guidance: {leaked}"


def test_r2_pattern_set_is_not_vacuous():
    """The R1/R2 sets DO fire on the shared ChatGPT surface they are meant to keep off Claude.

    Still passes: nothing — this guards the guards."""
    chatgpt_tools = asyncio.run(_chatgpt_tools())
    blob = " ".join(t.description for t in chatgpt_tools)
    assert _hits(R1_PATTERNS, blob)
    assert _hits(R2_PATTERNS, blob)


async def _chatgpt_tools():
    from mcp_server.priority_guardian.tools import list_tools
    return await list_tools()


# ---------------------------------------------------------------------------
# W1 — create_priority on Claude
# ---------------------------------------------------------------------------

def test_create_priority_claude_schema_has_no_verbatim_fields():
    """Still passes: a verbatim requirement enforced only in a handler on another path."""
    schema = _claude_tools()["create_priority"].inputSchema
    assert not [p for p in schema["properties"] if "verbatim" in p]
    assert schema["required"] == ["name", "type"]
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize("case", ["claude_create_deadline", "claude_create_flexible"])
def test_create_priority_succeeds_without_any_verbatim_field(results, case):
    """Still passes: a backend that rejects the payload (backend is faked here)."""
    res = results[case]
    assert res.isError is not True
    assert "Created priority" in claude_visible_text(res)


@pytest.mark.parametrize("case,field", [
    ("claude_create_missing_name", "name"),
    ("claude_create_bad_type", "type"),
    ("claude_create_missing_deadline", "deadline"),
    ("claude_create_flex_missing_hours", "weekly_hour_target"),
    ("claude_create_flex_zero_hours", "weekly_hour_target"),
    ("claude_create_flex_missing_checkpoint", "checkpoint_date"),
    ("claude_create_flex_missing_goal", "initial_goal_text"),
])
def test_create_priority_missing_functional_field_gives_factual_error(results, case, field):
    """Each missing functional field yields isError with a message naming that field.

    Still passes: an error message that names the field but is otherwise unclear."""
    res = results[case]
    assert res.isError is True
    text = claude_visible_text(res)
    assert field in text
    assert "Provenance" not in text


def test_create_priority_claude_never_sends_verbatim_slots_to_backend():
    """The internal gate slots the Claude wrapper fills are not in the backend payload.

    Still passes: a leak via logs (covered by the shared handler's no-value logging,
    not by this test)."""
    from mcp_server.priority_guardian_claude.create_priority_claude import handle_claude
    import mcp_server.priority_guardian.tools.create_priority as cp

    sent = []

    async def fake_post(path, payload, *a, **k):
        sent.append(payload)
        return base._route("post", path)

    async def fake_get(path, *a, **k):
        return base._route("get", path)

    with patch.object(cp, "backend_post", fake_post), patch.object(cp, "backend_get", fake_get):
        asyncio.run(handle_claude("u", "c", {
            "name": "Learn Rust", "type": "flexible", "weekly_hour_target": 5,
            "checkpoint_date": "2030-02-28", "initial_goal_text": "Goal",
            "user_priority_name_verbatim": "should be dropped",
        }))
    assert sent and not [k for k in sent[0] if "verbatim" in k]
    assert sent[0]["name"] == "Learn Rust"


def test_claude_schemas_cannot_drift_from_shared_validation():
    """Replaces test_schema_patches_change_only_description (pre-Inc 09).

    For EVERY listed tool: each property present in the Claude schema equals the shared
    property except `description`; a shared property may be absent only if declared in
    CLAUDE_SCHEMA_REMOVED_PROPERTIES; Claude adds no properties; `required` is the shared
    list minus removed properties; additionalProperties and type are unchanged.

    Still passes: a change to the SHARED schema (both surfaces move together, which is
    the intent), or a removal that is declared in the removal map."""
    for name, tool in _claude_tools().items():
        shared = TOOL_REGISTRY[name].input_schema
        claude = tool.inputSchema
        removed = CLAUDE_SCHEMA_REMOVED_PROPERTIES.get(name, frozenset())
        sp, cp = shared.get("properties", {}), claude.get("properties", {})
        assert set(cp) <= set(sp), f"{name}: Claude adds properties {set(cp) - set(sp)}"
        assert set(sp) - set(cp) == set(removed), f"{name}: undeclared removal {set(sp) - set(cp) - set(removed)}"
        for prop, node in cp.items():
            a = {k: v for k, v in sp[prop].items() if k != "description"}
            b = {k: v for k, v in node.items() if k != "description"}
            assert a == b, f"{name}.{prop}: validation keyword drift"
        assert claude.get("required", []) == [r for r in shared.get("required", []) if r not in removed]
        assert claude.get("additionalProperties") == shared.get("additionalProperties")
        assert claude.get("type") == shared.get("type") == "object"


# ---------------------------------------------------------------------------
# W2 / W5 / W3 — surface and dispatcher
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(CLAUDE_EXCLUDED_TOOL_NAMES))
def test_excluded_tools_absent_from_list_and_rejected(results, name):
    """inspect_adapt (W2) and record_widget_diagnostic (W5).

    Still passes: an excluded tool reachable through a different MCP method."""
    assert name not in _claude_tools()
    rejected = [r for c, t, _ in ALL_CASES if t == name for r in [results[c]]]
    assert rejected
    for res in rejected:
        assert res.isError is True
        assert claude_visible_text(res) == f"Unknown tool: {name}"


def test_dispatcher_rejects_every_name_outside_claude_surface_before_auth():
    """Every non-Claude registry name plus junk is rejected without authenticating and
    without invoking any handler.

    Still passes: a handler reachable via a callable name with crafted arguments."""
    from mcp_server.priority_guardian_claude.handlers import tools_dupl

    names = sorted(set(TOOL_REGISTRY) - set(CLAUDE_CALLABLE_TOOL_NAMES)) + ["", "../get_priorities", "GET_PRIORITIES"]
    calls = []

    async def spy_auth(name, meta):
        calls.append(name)
        return {"user_id": "u", "correlation_id": "c"}

    with patch.object(tools_dupl, "authenticate_request", spy_auth):
        for n in names:
            req = mcp_types.CallToolRequest(method="tools/call",
                                            params=mcp_types.CallToolRequestParams(name=n, arguments={}))
            res = asyncio.run(tools_dupl.call_tool_request(req))
            assert res.isError is True and claude_visible_text(res) == f"Unknown tool: {n}"
    assert calls == []


def test_every_registry_tool_is_classified_once():
    """Still passes: a tool classified into the wrong set (reviewed by humans)."""
    sets = [CLAUDE_MODEL_TOOL_NAMES, CLAUDE_APP_ONLY_TOOL_NAMES, frozenset(CLAUDE_EXCLUDED_TOOL_NAMES)]
    assert sum(len(s) for s in sets) == len(set().union(*sets))
    assert set().union(*sets) == set(TOOL_REGISTRY)


def _widget_called_tool_names() -> set[str]:
    src = (CLAUDE_WIDGET / "widget-react" / "src")
    names = set()
    for f in list(src.rglob("*.ts")) + list(src.rglob("*.tsx")):
        if "__tests__" in f.parts:
            continue
        text = f.read_text(encoding="utf-8")
        names |= set(re.findall(r"callServerTool\(\{\s*name:\s*['\"]([a-z_]+)['\"]", text))
    return names


def test_widget_called_tools_match_app_visible_surface():
    """The tools the Claude widget source calls are exactly the tools listed with "app"
    visibility; the built bundle references the same names and not the excluded ones.

    Still passes: a widget call whose tool name is computed at runtime (none today —
    every call site is a literal)."""
    called = _widget_called_tool_names()
    tools = _claude_tools()
    app_visible = {n for n, t in tools.items() if "app" in t.meta["ui"]["visibility"]}
    assert called == app_visible
    bundle = (CLAUDE_WIDGET / "widgets" / "pg-dashboard-claude.html").read_text(encoding="utf-8")
    for n in called:
        assert f'name:"{n}"' in bundle
    for n in CLAUDE_EXCLUDED_TOOL_NAMES:
        assert n not in bundle


def test_visibility_and_annotations():
    """R3 + R4: app-only tools visibility ["app"]; model tools ["model"] (get_priorities
    ["model","app"]); every tool has a title; write tools destructiveHint True and
    readOnlyHint False; read-only tools readOnlyHint True and destructiveHint False.

    Still passes: an annotation that is correct per this classification but where the
    classification itself is wrong (reviewed in D-b)."""
    read_only = {"get_priority_events", "render_weekly_report", "get_patterns", "onboarding_calendar_setup"}
    for name, tool in _claude_tools().items():
        vis = tool.meta["ui"]["visibility"]
        if name in CLAUDE_APP_ONLY_TOOL_NAMES:
            assert vis == ["app"], name
        elif name == "get_priorities":
            assert vis == ["model", "app"]
        else:
            assert vis == ["model"], name
        ann = tool.annotations
        assert ann.title, name
        if name in read_only:
            assert ann.readOnlyHint is True and ann.destructiveHint is False, name
        else:
            assert ann.readOnlyHint is False and ann.destructiveHint is True, name
        assert len(name) <= 64


def test_destructive_model_tools_are_not_widget_callable():
    """create_priority and delete_my_priority_guardian_data run only through the model, so
    they always pass through Claude's approval prompt (app.callServerTool shows none).

    Still passes: a host that ignores visibility (host behaviour is outside this repo)."""
    tools = _claude_tools()
    for name in ("create_priority", "delete_my_priority_guardian_data"):
        assert "app" not in tools[name].meta["ui"]["visibility"]
