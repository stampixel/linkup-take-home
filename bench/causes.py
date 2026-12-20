"""Why a field was lost: one cause per field where the two agents' marks differ.

| Cause | Meaning |
| - | - |
| retrieval | The answer was never in anything the agent retrieved |
| reading | A retrieved page had it, but it did not reach the evidence table (not extracted, or rejected by a check) |
| reasoning | It was in the evidence table but another value, or no value, was output; or a value was given where none exists |
| harness | The run failed, or stopped for budget or time before finding it |
| task | Our question or answer was ambiguous (assigned by hand, never by this code) |

For our agent the cause is **observed** from its trace. Exa's API shows which pages it listed but not what it read,
so its causes are **inferred**: from whether the answer was in Exa's own top 10 for the plain query (the index test)
and whether a page it cited states the answer.
"""

from __future__ import annotations

import json
import pathlib
import re

from .index_test import found
from .match import fold
from .records import RunRecord
from .score import TaskScore
from .tasks import Task

HARNESS_STOPS = {"budget", "time", "error"}


def _strings(node) -> list[str]:
    """Every result as one text: search hits (name + content) and fetched pages (markdown), whatever the raw shape."""
    out = []
    if isinstance(node, dict):
        if isinstance(node.get("markdown"), str):
            out.append(node["markdown"])
        if any(isinstance(node.get(k), str) for k in ("content", "name", "title")) or isinstance(node.get("highlights"), list):
            out.append(" ".join([str(node.get("name") or node.get("title") or ""), str(node.get("content") or "")] + [str(h) for h in node.get("highlights") or []]))
        for v in node.values():
            if isinstance(v, (dict, list)):
                out += _strings(v)
    elif isinstance(node, list):
        for v in node:
            out += _strings(v)
    return out


def retrieved_texts(trace_dir: str | pathlib.Path) -> list[str]:
    texts = []
    for f in sorted(pathlib.Path(trace_dir).glob("raw/*.json")):
        try:
            texts += _strings(json.loads(f.read_text()))
        except (ValueError, OSError):
            continue
    return texts


def _row_keys(task: Task, path: str) -> list[str]:
    m = re.match(r"rows\[(\d+)\]\.", path)
    if not (m and task.data and int(m[1]) < len(task.data)):
        return []
    return [str(v) for v in task.data[int(m[1])].values()][:1]  # the row's first input field names the row


def _states(gold, text: str, keys: list[str]) -> bool:
    """The text states the answer and, for a row task, is about that row."""
    if isinstance(gold, list) and gold and isinstance(gold[0], dict):
        return all(found(next(iter(row.values())), text) for row in gold)
    if not found(gold, text):
        return False
    return all(set(re.findall(r"[a-z0-9]+", fold(k))) <= set(re.findall(r"[a-z0-9]+", fold(text))) for k in keys)


def _events(trace_dir) -> list[dict]:
    f = pathlib.Path(trace_dir) / "trace.jsonl"
    return [json.loads(line) for line in f.read_text().splitlines() if line.strip()] if f.is_file() else []


def linkup_cause(task: Task, path: str, record: RunRecord, trace_dir) -> dict:
    """Observed cause for a field our agent lost, read from its trace."""
    if record.status == "failed" or trace_dir is None:
        return {"cause": "harness", "basis": "observed", "note": f"run failed: {record.error or 'no run'}"}
    gold = task.gold[path]
    options = gold["any"] if isinstance(gold, dict) and "any" in gold else [gold]
    out = record.fields.get(path)
    value = out.value if out else None
    if all(o is None for o in options):
        return {"cause": "reasoning", "basis": "observed", "note": f"gave {value!r} where there is no answer"}
    events = _events(trace_dir)
    stop = next((e.get("stop") for e in reversed(events) if e.get("type") == "finish"), None)
    keys = _row_keys(task, path)
    is_list = isinstance(gold, list) and bool(gold) and isinstance(gold[0], dict)
    slot_prefix = path + "[" if is_list else None
    added, dropped = [], []
    for e in events:
        if e.get("type") != "evidence":
            continue
        for a in e.get("added") or []:
            if isinstance(a, dict) and (a.get("slot") == path or (slot_prefix and str(a.get("slot", "")).startswith(slot_prefix))):
                added.append(a)
        for d in e.get("dropped") or []:
            if isinstance(d, dict) and (d.get("slot_id") == path or (slot_prefix and str(d.get("slot_id", "")).startswith(slot_prefix))):
                dropped.append(d)
    if not is_list and any(a.get("value") is not None and found(gold, str(a["value"])) for a in added):
        chosen = "nothing" if value is None else repr(value)
        return {"cause": "reasoning", "basis": "observed", "note": f"the answer was in the evidence table but {chosen} was output"}
    texts = retrieved_texts(trace_dir)
    if any(_states(gold, t, keys) for t in texts):
        why = next((d.get("why") for d in dropped if d.get("value") is not None and not is_list and found(gold, str(d["value"]))), None)
        if is_list and added:
            return {"cause": "reasoning", "basis": "observed", "note": "every item was on a retrieved page; rows or cells were dropped or filled wrongly"}
        note = f"extracted but rejected: {why}" if why else "on a retrieved page but not extracted"
        return {"cause": "reading", "basis": "observed", "note": note}
    if stop in HARNESS_STOPS:
        return {"cause": "harness", "basis": "observed", "note": f"stopped for {stop} before the answer was retrieved"}
    return {"cause": "retrieval", "basis": "observed", "note": "the answer was in nothing the agent retrieved"}


def exa_cause(task: Task, path: str, record: RunRecord, index_found: bool, cited_page_has: bool) -> dict:
    """Inferred cause for a field Exa Agent lost."""
    if record.status == "failed":
        return {"cause": "harness", "basis": "observed", "note": f"run failed: {record.error or 'no run'}"}
    gold = task.gold[path]
    options = gold["any"] if isinstance(gold, dict) and "any" in gold else [gold]
    out = record.fields.get(path)
    value = out.value if out else None
    if all(o is None for o in options):
        return {"cause": "reasoning", "basis": "inferred", "note": f"gave {value!r} where there is no answer"}
    if not index_found and not cited_page_has:
        return {"cause": "retrieval", "basis": "inferred", "note": "not in Exa's top 10 for the plain query, nor on a page it cited"}
    where = "on a page it cited" if cited_page_has else "in Exa's top 10 for the plain query"
    if value in (None, "", []):
        return {"cause": "reading", "basis": "inferred", "note": f"the answer was {where}, but the field was left blank"}
    return {"cause": "reasoning", "basis": "inferred", "note": f"the answer was {where}, but {value!r} was output"}


def disagreements(scores: dict[tuple[str, str], list[TaskScore]], a: str = "linkup", b: str = "exa") -> list[dict]:
    """Fields where the two agents' marks differ at the same effort level."""
    out = []
    for effort in ("low", "medium", "high"):
        left = {s.task_id: s for s in scores.get((a, effort), [])}
        right = {s.task_id: s for s in scores.get((b, effort), [])}
        for task_id in sorted(set(left) & set(right)):
            for path, mark in left[task_id].marks.items():
                other = right[task_id].marks.get(path)
                if other is not None and other != mark:
                    out.append({"effort": effort, "task": task_id, "path": path, a: mark, b: other})
    return out
