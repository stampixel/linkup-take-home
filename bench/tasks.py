"""Benchmark tasks: one JSON object per line.

Fields: id, set (dev, sample or main), group, query, output_schema, optional data (input rows), gold (path -> value,
null, or {"any": [values]}), optional ungraded (paths), optional index_query (plain query for the index test), notes.
Paths use the agent's form, such as rows[0].current_holder.
"""

from __future__ import annotations

import copy
import json
import pathlib
import re
from dataclasses import dataclass, field
from typing import Any


class TaskError(ValueError):
    pass


@dataclass
class Task:
    id: str
    set: str
    group: str
    query: str
    output_schema: dict | None
    gold: dict[str, Any]
    data: list[dict] | None = None
    ungraded: list[str] = field(default_factory=list)
    index_query: str | None = None
    notes: str = ""
    index_template: str | None = None  # row tasks: a one-row search question with {field} placeholders

    def paths(self) -> list[str]:
        """Graded paths: every gold path that is not ungraded and not copied from input rows."""
        input_paths = set()
        for i, row in enumerate(self.data or []):
            for key in row:
                input_paths.update(p for p in self.gold if re.fullmatch(rf"[^.\[]+\[{i}\]\.{re.escape(key)}", p))
        return [p for p in self.gold if p not in self.ungraded and p not in input_paths]


_PART = re.compile(r"([^.\[\]]+)(?:\[(\d+)\])?")


def schema_has(schema: dict | None, path: str, rows: int) -> bool:
    node = schema or {}
    for m in _PART.finditer(path):
        node = (node.get("properties") or {}).get(m[1])
        if node is None:
            return False
        if m[2] is not None:
            if int(m[2]) >= max(rows, 1) and rows:
                return False
            node = node.get("items") or {}
    return True


def leaf_schema(schema: dict, path: str) -> dict:
    node = schema or {}
    for m in _PART.finditer(path):
        node = (node.get("properties") or {}).get(m[1]) or {}
        if m[2] is not None:
            node = node.get("items") or {}
    return node


def load_tasks(path: str | pathlib.Path) -> list[Task]:
    tasks: list[Task] = []
    seen: set[str] = set()
    for n, line in enumerate(pathlib.Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise TaskError(f"line {n}: invalid JSON ({exc})") from exc
        for key in ("id", "set", "group", "query", "gold"):
            if key not in raw:
                raise TaskError(f"line {n}: missing {key}")
        if raw["id"] in seen:
            raise TaskError(f"duplicate id {raw['id']}")
        seen.add(raw["id"])
        task = Task(
            id=raw["id"], set=raw["set"], group=raw["group"], query=raw["query"], output_schema=raw.get("output_schema"),
            gold=raw["gold"], data=raw.get("data"), ungraded=raw.get("ungraded", []), index_query=raw.get("index_query"), notes=raw.get("notes", ""),
            index_template=raw.get("index_template"),
        )
        rows = len(task.data or [])
        for p in list(task.gold) + task.ungraded:
            if task.output_schema is not None and not schema_has(task.output_schema, p, rows):
                raise TaskError(f"{task.id}: gold path {p!r} is not in the schema")
        for p, v in task.gold.items():
            if isinstance(v, dict) and (set(v) != {"any"} or not isinstance(v["any"], list) or not v["any"]):
                raise TaskError(f"{task.id}: gold for {p!r} must be a value, null or {{\"any\": [non-empty list]}}")
            leaf = leaf_schema(task.output_schema, p) if task.output_schema else {}
            types = leaf.get("type", [])
            types = set(types) if isinstance(types, list) else {types}
            if v is None and types and "null" not in types:
                raise TaskError(f"{task.id}: gold for {p!r} cannot be null: the schema does not allow null there, so Exa cannot return it")
            if types & {"number", "integer"} and not (types & {"string"}) and v is not None and not isinstance(v, (int, float, dict)):
                raise TaskError(f"{task.id}: gold for {p!r} must be a number")
        tasks.append(task)
    return tasks


def apply_corrections(tasks: list[Task], path: str | pathlib.Path) -> list[Task]:
    """Tasks with the logged answer-key corrections applied, as copies. Each line of the file gives the task, the path,
    the frozen value it replaces ("old"), and either a "new" value or "drop": true, always with a "reason"."""
    by_id = {t.id: copy.deepcopy(t) for t in tasks}
    for n, line in enumerate(pathlib.Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        c = json.loads(line)
        task = by_id.get(c.get("task"))
        if task is None:
            if c.get("task"):
                raise TaskError(f"correction {n}: unknown task {c['task']!r}")
            continue
        if not c.get("reason"):
            raise TaskError(f"correction {n}: no reason given")
        if c.get("path") not in task.gold or task.gold[c["path"]] != c.get("old"):
            raise TaskError(f"correction {n}: {c.get('path')!r} does not hold the frozen value {c.get('old')!r}")
        if c.get("drop"):
            del task.gold[c["path"]]
            task.ungraded = [*task.ungraded, c["path"]]
        else:
            task.gold[c["path"]] = c["new"]
    return [by_id[t.id] for t in tasks]
