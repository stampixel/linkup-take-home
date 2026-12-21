"""Marking answers against known answers, task scores, summaries and paired differences.

Rules decide only clear cases: one number within 1%, a parseable date, an identical identifier, or the same name
(same words, initials allowed). Everything else, including word subsets such as "Fractional Chief Revenue Officer",
goes to the blind judge. Matching rules come from bench/match.py, never from the agent under test.
"""

from __future__ import annotations

import random
import re
import statistics as st
from dataclasses import dataclass
from typing import Any, Protocol

from .match import NUMBER, as_date, close, compact, names_equal, numbers
from .records import RunRecord
from .tasks import Task

NUMBER_TOLERANCE = 0.01
BOOTSTRAP_SAMPLES = 2000
SEED = 7
_ABSENT = object()


class JudgeLike(Protocol):
    def same(self, question: str, gold: Any, value: Any) -> bool: ...


def _numeric_gold(gold) -> float | None:
    if isinstance(gold, bool):
        return None
    if isinstance(gold, (int, float)):
        return float(gold)
    if isinstance(gold, str) and re.fullmatch(r"\s*-?\d[\d,]*(?:\.\d+)?\s*", gold):
        return float(gold.replace(",", ""))
    return None


_UNDECIDED = None


def _identifier(gold, value):
    """Identifiers (SIREN, version numbers): identical is correct; the identifier standing alone inside longer text
    ("Python 3.15.0", "SIREN 952 418 325") goes to the judge; anything else is wrong."""
    g, v = str(gold).strip(), str(value)
    if compact(g) == compact(v):
        return True
    if "." in g:
        return None if re.search(rf"(?<![\d.]){re.escape(g)}(?![\d.]*\d)", v) else False
    digits = re.sub(r"[\s\-/]", "", v)
    return None if re.search(rf"(?<!\d){re.escape(compact(g))}(?!\d)", digits) else False


def _rule(gold: Any, value: Any):
    """True or False when a rule can decide, None when only the judge can."""
    if isinstance(gold, list):
        if isinstance(value, list):
            if len(value) != len(gold):
                return False
            results = [[_rule(g, v) for v in value] for g in gold]
            if all(any(r is True for r in row) for row in results):
                return True
            return None if any(r is None for row in results for r in row) else False
        return None
    if isinstance(gold, str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", gold.strip()) and (
            (re.fullmatch(r"\s*\d[\d\s\-/]*\d\s*", gold) and len(compact(gold)) >= 5) or re.fullmatch(r"\d+(\.\d+){2,}", gold.strip())):
        return _identifier(gold, value)
    g_num = _numeric_gold(gold)
    if g_num is not None:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return close(g_num, float(value), NUMBER_TOLERANCE)
        found = numbers(str(value))
        if len(NUMBER.findall(str(value))) == 1 and found:
            return close(g_num, found[0], NUMBER_TOLERANCE)  # one number in the answer: the rule decides
        return None  # none or several numbers: let the judge read it
    if isinstance(gold, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", gold.strip()):
        value_date = as_date(value) if isinstance(value, str) else None
        return (value_date == as_date(gold)) if value_date is not None else None
    if compact(gold) and compact(gold) == compact(value):
        return True
    if re.fullmatch(r"[\d\s.\-/]+", str(gold).strip()):
        return _identifier(gold, value)
    if names_equal(gold, value):
        return True
    return None


def mark(gold: Any, value: Any, question: str, judge: JudgeLike) -> str:
    """correct, wrong or unanswered. An absent or empty answer is unanswered; only an explicit null matches a null gold."""
    if value is _ABSENT or value == "" or value == []:
        return "unanswered"
    options = gold["any"] if isinstance(gold, dict) and "any" in gold else [gold]
    if value is None:
        return "correct" if any(o is None for o in options) else "unanswered"
    real = [o for o in options if o is not None]
    if not real:
        return "wrong"
    decisions = [_rule(g, value) for g in real]
    if any(d is True for d in decisions):
        return "correct"  # any rule match wins before the judge is asked
    undecided = [g for g, d in zip(real, decisions) if d is None]
    return "correct" if any(judge.same(question, g, value) for g in undecided) else "wrong"


def _walk(structured, path: str):
    """The value at a path, or _ABSENT if the path does not exist. A null parent makes its fields an explicit null."""
    node = structured
    for name, index in re.findall(r"([^.\[\]]+)(?:\[(\d+)\])?", path):
        if node is None:
            return None
        if not isinstance(node, dict) or name not in node:
            return _ABSENT
        node = node[name]
        if index:
            if node is None:
                return None
            if not isinstance(node, list) or int(index) >= len(node):
                return _ABSENT
            node = node[int(index)]
    return node


def _row_lookup(task: Task, structured, path: str):
    """For enrichment, find the answer row by the input row's own values, not by position."""
    m = re.fullmatch(r"([^.\[\]]+)\[(\d+)\]\.(.+)", path)
    if not (m and task.data and isinstance(structured, dict)):
        return _walk(structured, path)
    array, i, rest = m[1], int(m[2]), m[3]
    rows = structured.get(array)
    if not isinstance(rows, list) or i >= len(task.data):
        return _ABSENT
    keys = task.data[i]
    for row in rows:
        if isinstance(row, dict) and all(compact(row.get(k)) == compact(v) for k, v in keys.items()):
            return _walk(row, rest)
    return _ABSENT


def list_f1(gold_rows: list[dict], pred_rows: list[dict], question: str, judge: JudgeLike) -> float:
    """Cell-level F1 for a list: rows are matched by their first field (the name); every cell of a matched row is marked.
    Precision counts every predicted cell, so extra rows cost precision; recall counts every gold cell."""
    if not gold_rows:
        return 1.0 if not pred_rows else 0.0
    if not pred_rows:
        return 0.0
    key = next(iter(gold_rows[0]))
    pairs: dict[int, int] = {}
    # Rows are paired by their name: first by rule alone, then the judge looks only at what is left over.
    for by_rule in (True, False):
        for gi, g in enumerate(gold_rows):
            if gi in pairs:
                continue
            for pi, p in enumerate(pred_rows):
                if pi in pairs.values() or not isinstance(p, dict) or p.get(key) in (None, ""):
                    continue
                if by_rule:
                    hit = any(_rule(o, p[key]) is True for o in (g[key]["any"] if isinstance(g[key], dict) else [g[key]]))
                else:
                    hit = mark(g[key], p[key], f"{question}\n(Checking one cell: the {key} of one row.)", judge) == "correct"
                if hit:
                    pairs[gi] = pi
                    break
    correct = 0
    for gi, pi in pairs.items():
        g, p = gold_rows[gi], pred_rows[pi]
        name = g[key]["any"][0] if isinstance(g[key], dict) else g[key]
        correct += 1  # the name cell matched
        correct += sum(mark(gv, p.get(k, _ABSENT), f"{question}\n(Checking one cell: the {k} of the row for {name}.)", judge) == "correct"
                       for k, gv in g.items() if k != key)
    gold_cells = sum(len(g) for g in gold_rows)
    pred_cells = len(gold_rows[0]) * len(pred_rows)
    precision, recall = correct / pred_cells, correct / gold_cells
    return 0.0 if correct == 0 else 2 * precision * recall / (precision + recall)


@dataclass
class TaskScore:
    task_id: str
    marks: dict[str, str]
    score: float


def score_task(task: Task, record: RunRecord, judge: JudgeLike) -> TaskScore:
    paths = task.paths()
    marks: dict[str, str] = {}
    for p in paths:
        if record.status == "failed":
            marks[p] = "unanswered"
            continue
        gold = task.gold[p]
        if isinstance(gold, list) and gold and isinstance(gold[0], dict):
            predicted = _walk(record.structured or {}, p)
            marks[p] = f"list {list_f1(gold, predicted if isinstance(predicted, list) else [], task.query, judge):.2f}"
            continue
        marks[p] = mark(gold, _row_lookup(task, record.structured or {}, p), f"{task.query} (field: {p})", judge)
    values = [float(m.split()[1]) if m.startswith("list ") else float(m == "correct") for m in marks.values()]
    return TaskScore(task.id, marks, sum(values) / len(paths) if paths else 0.0)


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def summarize(scores: list[TaskScore], records: list[RunRecord]) -> dict:
    by_task = {r.task_id: r for r in records}
    marks = [(s.task_id, p, m) for s in scores for p, m in s.marks.items() if not m.startswith("list ")]
    answered = [(t, p, m) for t, p, m in marks if m != "unanswered"]
    high = [(t, p, m) for t, p, m in answered if t in by_task and by_task[t].fields.get(p) and by_task[t].fields[p].confidence == "high"]
    n = len(marks) or 1
    correct = sum(m == "correct" for *_, m in marks) / n
    wrong = sum(m == "wrong" for *_, m in marks) / n
    blank = sum(m == "unanswered" for *_, m in marks) / n
    attempted = correct / (correct + wrong) if correct + wrong else 0.0
    graded = [s for s in scores if s.marks]  # a task with no graded field (no reliable answer exists) is not a zero
    task_score = st.mean(s.score for s in graded) if graded else 0.0
    cost_mean = st.mean(r.cost for r in records) if records else 0.0
    return {
        # Measures other benchmarks use, defined in research/benchmarks.md section 2.
        "attempted_accuracy": attempted,  # SimpleQA "correct given attempted"
        "f_score": 2 * correct * attempted / (correct + attempted) if correct + attempted else 0.0,  # SimpleQA F-score
        "net_score": round(100 * (correct - wrong), 1),  # AA-Omniscience style: a wrong answer costs what a right one earns
        "hallucination_rate": wrong / (wrong + blank) if wrong + blank else 0.0,  # wrong when it did not know
        "cost_per_point": round(cost_mean / task_score, 4) if task_score else None,
        "tasks": len(graded),
        "ungraded_tasks": len(scores) - len(graded),
        "task_score": task_score,
        "correct": sum(m == "correct" for *_, m in marks) / n,
        "wrong": sum(m == "wrong" for *_, m in marks) / n,
        "unanswered": sum(m == "unanswered" for *_, m in marks) / n,
        "high_share": len(high) / len(answered) if answered else 0.0,
        "high_wrong_rate": sum(m == "wrong" for *_, m in high) / len(high) if high else 0.0,
        "cost_mean": st.mean(r.cost for r in records) if records else 0.0,
        "p50_seconds": st.median(r.seconds for r in records) if records else None,
        "p95_seconds": _pct([r.seconds for r in records], 0.95),
        "failed": sum(r.status == "failed" for r in records),
        "missing": sum(r.extra.get("missing", False) for r in records),
    }


def paired(a: dict[str, float], b: dict[str, float]) -> tuple[float, float, float]:
    """Mean of a minus b over shared tasks, with a 95% bootstrap interval (task-level resampling, fixed seed)."""
    tasks = sorted(set(a) & set(b))
    if not tasks:
        return (0.0, 0.0, 0.0)
    diffs = [a[t] - b[t] for t in tasks]
    rng = random.Random(SEED)
    means = sorted(st.mean(rng.choice(diffs) for _ in diffs) for _ in range(BOOTSTRAP_SAMPLES))
    return (round(st.mean(diffs), 4), round(means[int(0.025 * (BOOTSTRAP_SAMPLES - 1))], 4), round(means[int(0.975 * (BOOTSTRAP_SAMPLES - 1))], 4))
