"""
Log-safe summaries for MindSort tool logging (Inc B, audit F03 — owner decision 2026-12-22).

RULE: board content never reaches a log line. Thought-item text, cluster/subcluster names,
priority reasons, target/parent names, new names and raw arguments are user content
(Anthropic Software Directory Policy §1.E: "must not collect extraneous conversation data,
even for logging purposes"). Log counts, lengths, field locations, error codes and
exception TYPES only.

Why helpers and not just "be careful": the leaks this replaces were all indirect —
`str(e.errors())` (pydantic puts the failing `input` value and messages such as
"Cluster '<name>' has only 1 item" into the error list), `error=<formatted user-facing
message>` (the message embeds names and item text) and `str(e)` / `response.text`
(exception messages and backend error bodies can echo input). Each helper below returns
only structural information, so a call site cannot accidentally pass content through.
"""

from __future__ import annotations

import re
import string
from typing import Any, Iterable, Mapping

_MAX_ERRORS = 10


def _safe_loc_part(part: Any) -> Any:
    """A loc element is a field name or an index. Field names the model invented
    (e.g. unknown keys) are kept only when they look like identifiers."""
    if isinstance(part, int):
        return part
    if isinstance(part, str) and part.isidentifier() and len(part) <= 64:
        return part
    return "<key>"


def validation_error_summary(exc: Exception) -> list[dict]:
    """Pydantic ValidationError → [{"type": ..., "loc": [...]}] without input values or messages."""
    errors = getattr(exc, "errors", None)
    if not callable(errors):
        return [{"type": type(exc).__name__, "loc": []}]
    try:
        items = errors()
    except Exception:  # pragma: no cover - defensive
        return [{"type": type(exc).__name__, "loc": []}]
    out = []
    for err in items[:_MAX_ERRORS]:
        out.append({
            "type": str(err.get("type", "unknown")),
            "loc": [_safe_loc_part(p) for p in err.get("loc", ())],
        })
    return out


def exception_type(exc: BaseException) -> str:
    """Exception class name only — exception messages can echo user input."""
    return type(exc).__name__


def _template_regex(template: str) -> re.Pattern:
    parts = []
    for literal, field, _spec, _conv in string.Formatter().parse(template):
        parts.append(re.escape(literal))
        if field is not None:
            parts.append(r".*?")
    return re.compile("".join(parts) + r"\Z", re.DOTALL)


def build_error_codes(namespace: Mapping[str, Any],
                      extra: Mapping[str, str] | None = None) -> list[tuple[str, re.Pattern]]:
    """Collect a module's ERROR_* string constants (plus `extra` inline messages) as
    (code, regex) pairs. Built from the module, so a new template is covered automatically."""
    templates = {k.lower(): v for k, v in namespace.items()
                 if k.startswith("ERROR_") and isinstance(v, str)}
    templates.update(extra or {})
    # Longest literal first, so a generic template never shadows a specific one.
    ordered = sorted(templates.items(), key=lambda kv: -len(re.sub(r"\{[^}]*\}", "", kv[1])))
    return [(code, _template_regex(tpl)) for code, tpl in ordered]


def error_code(message: Any, codes: Iterable[tuple[str, re.Pattern]]) -> str:
    """Map a user-facing error message to the code of the template that produced it.
    Never returns the message itself; unknown messages become "unclassified"."""
    if not isinstance(message, str):
        return "unclassified"
    for code, rx in codes:
        if rx.match(message):
            return code
    return "unclassified"
