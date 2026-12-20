"""Markdown report: one row per system and effort, paired differences with intervals, index test and per-task marks."""

from __future__ import annotations

import statistics as st
from collections import defaultdict

from .records import RunRecord
from .score import TaskScore, paired, summarize
from .tasks import Task

EFFORT_ORDER = ["none", "minimal", "low", "medium", "high"]


def _pct(x) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def report(tasks: list[Task], records: list[RunRecord], scores: dict[tuple[str, str], list[TaskScore]], index: list[dict],
           citations: dict[str, str]) -> str:
    lines = [f"# Results ({len(tasks)} tasks: " + ", ".join(f"{k} {v}" for k, v in sorted(_count(t.set for t in tasks).items())) + ")", ""]
    lines += ["| System | Effort | Tasks | Task score | Correct | Wrong | Unanswered | Marked high | High but wrong | Citations supported | Cost / task | p50 s | p95 s | Failed | Missing |",
              "| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |"]
    groups: dict[tuple[str, str], list[RunRecord]] = defaultdict(list)
    for r in records:
        groups[(r.system, r.effort)].append(r)
    keys = sorted(groups, key=lambda k: (EFFORT_ORDER.index(k[1]) if k[1] in EFFORT_ORDER else 9, k[0]))
    for system, effort in keys:
        s = summarize(scores.get((system, effort), []), groups[(system, effort)])
        cites = [v for k, v in citations.items() if k.startswith(f"{system}|{effort}|")]
        checked = [v for v in cites if v != "unreachable"]
        support = sum(v == "supported" for v in checked) / len(checked) if checked else None
        lines.append(f"| {system} | {effort} | {s['tasks']} | {s['task_score']:.2f} | {_pct(s['correct'])} | {_pct(s['wrong'])} | {_pct(s['unanswered'])} | "
                     f"{_pct(s['high_share'])} | {_pct(s['high_wrong_rate'])} | {_pct(support)} | ${s['cost_mean']:.3f} | "
                     f"{s['p50_seconds'] or 0:.1f} | {s['p95_seconds'] or 0:.1f} | {s['failed'] - s['missing']} | {s['missing']} |")
    lines += ["", "**Paired differences, Linkup minus Exa (task score, 95% bootstrap interval):**", ""]
    for effort in EFFORT_ORDER:
        a = {s.task_id: s.score for s in scores.get(("linkup", effort), [])}
        b = {s.task_id: s.score for s in scores.get(("exa", effort), [])}
        if a and b:
            mean, low, high = paired(a, b)
            lines.append(f"- {effort}: {mean:+.2f} [{low:+.2f}, {high:+.2f}] over {len(set(a) & set(b))} shared tasks")
    if index:
        lines += ["", "**Same-query index test** (known answer anywhere in the top 10 results):", "",
                  "| Engine | Answers found | Median seconds | Median characters | Cost / query |", "| - | - | - | - | - |"]
        for engine in ("linkup", "exa"):
            rows = [i["engines"][engine] for i in index if engine in i["engines"]]
            hits = [v for r in rows for v in r["found"].values()]
            lines.append(f"| {engine} | {sum(hits)}/{len(hits)} | {st.median(r['seconds'] for r in rows):.2f} | {st.median(r['chars'] for r in rows):.0f} | "
                         f"${st.mean(r['cost'] for r in rows):.4f} |")
    lines += ["", "**Per task** (c correct, w wrong, u unanswered):", "", "| Task | " + " | ".join(f"{s} {e}" for s, e in keys) + " |",
              "| - |" + " - |" * len(keys)]
    for t in tasks:
        cells = []
        for key in keys:
            sc = next((s for s in scores.get(key, []) if s.task_id == t.id), None)
            cells.append("".join(m[0] for m in sc.marks.values()) if sc else "")
        lines.append(f"| {t.id} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def _count(items) -> dict:
    out: dict = defaultdict(int)
    for i in items:
        out[i] += 1
    return out
