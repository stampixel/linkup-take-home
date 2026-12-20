"""One result shape for every system, so scoring never needs to know which agent produced an answer."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class FieldOut:
    value: Any
    confidence: str | None
    citations: list[str]
    granularity: str  # field, row or none


@dataclass
class RunRecord:
    system: str  # linkup, exa or baseline
    effort: str
    task_id: str
    status: str  # completed, partial or failed
    structured: dict | None
    text: str
    fields: dict[str, FieldOut]
    cost: float
    seconds: float
    raw_path: str | None
    error: str | None
    stop_reason: str | None = None
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "RunRecord":
        d = dict(d)
        d["fields"] = {k: FieldOut(**v) for k, v in (d.get("fields") or {}).items()}
        return cls(**d)


def flatten(obj: Any, prefix: str = "") -> dict[str, Any]:
    """Leaf paths of a structured answer, in the agent's path form. Lists of plain values stay as one leaf."""
    out: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(flatten(v, f"{prefix}.{k}" if prefix else k))
    elif isinstance(obj, list) and any(isinstance(x, dict) for x in obj):
        for i, v in enumerate(obj):
            out.update(flatten(v, f"{prefix}[{i}]"))
    else:
        out[prefix] = obj
    return out


def _urls(citations: list) -> list[str]:
    return [c["url"] for c in citations or [] if isinstance(c, dict) and c.get("url")]


def from_linkup(result: dict) -> dict[str, FieldOut]:
    output = result.get("output") or {}
    grounding = {g["field"]: g for g in output.get("grounding") or [] if g.get("field")}
    fields: dict[str, FieldOut] = {}
    for path, value in flatten(output.get("structured") or {}).items():
        g = grounding.get(path, {})
        urls = _urls(g.get("citations"))
        fields[path] = FieldOut(value, g.get("confidence"), urls, "field" if urls else "none")
    return fields


def from_exa(run: dict) -> dict[str, FieldOut]:
    """Exa grounds a field or a whole row ("structured.rows[0]"). Row-level citations apply to every field in that row."""
    output = run.get("output") or {}
    by_path: dict[str, dict] = {}
    for g in output.get("grounding") or []:
        path = re.sub(r"^structured\.?", "", g.get("field") or "")
        by_path[path] = g
    fields: dict[str, FieldOut] = {}
    for path, value in flatten(output.get("structured") or {}).items():
        if path in by_path:
            g, granularity = by_path[path], "field"
        else:
            parent = next((p for p in sorted(by_path, key=len, reverse=True) if p and (path.startswith(p + ".") or path.startswith(p + "["))), None)
            g, granularity = (by_path[parent], "row") if parent else ({}, "none")
        urls = _urls(g.get("citations"))
        fields[path] = FieldOut(value, g.get("confidence"), urls, granularity if urls else "none")
    return fields
