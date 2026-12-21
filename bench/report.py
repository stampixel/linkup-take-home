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


PREDICTED = {"people": "Linkup", "registry": "Linkup", "filings": "Exa", "lists": "Exa", "enrich": "Even", "traps": "Even"}
MAIN = ("baseline", "exa", "linkup")


def _mean(scores, key, ids=None) -> float | None:
    vals = [s.score for s in scores.get(key, []) if s.marks and (ids is None or s.task_id in ids)]
    return st.mean(vals) if vals else None


def _f(x) -> str:
    return "–" if x is None else f"{x:.2f}"


def extra_sections(tasks, records, scores, causes, subsets) -> list[str]:
    lines: list[str] = []
    by_key = defaultdict(list)
    for r in records:
        by_key[(r.system, r.effort)].append(r)
    # Accepted measures
    lines += ["", "**Accepted measures** (definitions and sources in `research/benchmarks.md`):", "",
              "| System | Effort | Correct when it answered | F-score | Net score | Wrong when it did not know | Cost per score point |", "| - | - | - | - | - | - | - |"]
    for system in ("exa", "linkup"):
        for effort in ("low", "medium", "high"):
            if (system, effort) in scores:
                s = summarize(scores[(system, effort)], by_key[(system, effort)])
                cpp = "–" if s["cost_per_point"] is None else f"${s['cost_per_point']:.3f}"
                lines.append(f"| {system} | {effort} | {_pct(s['attempted_accuracy'])} | {s['f_score']:.2f} | {s['net_score']:+.0f} | {_pct(s['hallucination_rate'])} | {cpp} |")
    # By group
    groups = [g for g in PREDICTED if any(t.group == g for t in tasks)] + sorted({t.group for t in tasks} - set(PREDICTED))
    if len(groups) > 1:
        lines += ["", "**By group** (mean task score; the prediction was written before any run):", "",
                  "| Group | Predicted edge | Linkup low | Exa low | Linkup medium | Exa medium | Ahead at low | Ahead at medium |", "| - | - | - | - | - | - | - | - |"]
        for g in groups:
            ids = {t.id for t in tasks if t.group == g}
            v = {(s, e): _mean(scores, (s, e), ids) for s in ("linkup", "exa") for e in ("low", "medium")}

            def ahead(e):
                a, b = v[("linkup", e)], v[("exa", e)]
                if a is None or b is None:
                    return "–"
                return "Linkup" if a - b > 0.02 else "Exa" if b - a > 0.02 else "Even"
            lines.append(f"| {g} | {PREDICTED.get(g, '–')} | {_f(v[('linkup', 'low')])} | {_f(v[('exa', 'low')])} | {_f(v[('linkup', 'medium')])} | "
                         f"{_f(v[('exa', 'medium')])} | {ahead('low')} | {ahead('medium')} |")
    # Repeats
    reps = sorted({k[0] for k in scores if "-r" in k[0]})
    if reps:
        lines += ["", "**Repeat runs** (the same task run three times at low; how far the task score moved):", ""]
        for base in ("linkup", "exa"):
            runs = [(base, "low")] + [(r, "low") for r in reps if r.startswith(base + "-r")]
            if len(runs) < 2:
                continue
            ids = set.intersection(*[{s.task_id for s in scores.get(k, [])} for k in runs[1:]])
            spreads = []
            for i in sorted(ids):
                vals = [s.score for k in runs for s in scores.get(k, []) if s.task_id == i]
                spreads.append(max(vals) - min(vals))
            changed = sum(x > 1e-9 for x in spreads)
            lines.append(f"- {base}: {changed} of {len(spreads)} tasks changed score between runs; mean spread {st.mean(spreads) if spreads else 0:.2f}, largest {max(spreads) if spreads else 0:.2f}")
    # Swap
    if ("swap", "low") in scores:
        a = {s.task_id: s.score for s in scores[("swap", "low")] if s.marks}
        b = {s.task_id: s.score for s in scores.get(("linkup", "low"), []) if s.marks}
        e = {s.task_id: s.score for s in scores.get(("exa", "low"), []) if s.marks}
        shared = set(a) & set(b)
        mean, lo, hi = paired(a, b) if shared else (0.0, 0.0, 0.0)
        lines += ["", "**Search swap** (our agent with Exa's search in place of Linkup's, low effort; a system check, not an index comparison):", "",
                  f"- our agent on Linkup search {_f(st.mean(b[i] for i in shared) if shared else None)}, the same agent on Exa search {_f(st.mean(a[i] for i in shared) if shared else None)}, "
                  f"Exa Agent {_f(st.mean(e[i] for i in shared if i in e) if any(i in e for i in shared) else None)}",
                  f"- swap minus ours: {mean:+.2f} [{lo:+.2f}, {hi:+.2f}] over {len(shared)} tasks"]
    # Feature-off
    offs = sorted(k[0] for k in scores if k[0].startswith("linkup-no-") and k[1] == "medium")
    if offs:
        full = {s.task_id: s.score for s in scores.get(("linkup", "medium"), []) if s.marks}
        lines += ["", "**One feature off** (medium effort, same tasks; a negative difference means the feature helps):", "",
                  "| Version | Tasks | Score | Full agent on the same tasks | Difference (95% interval) | Cost / task |", "| - | - | - | - | - | - |"]
        for name in offs:
            a = {s.task_id: s.score for s in scores[(name, "medium")] if s.marks}
            shared = set(a) & set(full)
            mean, lo, hi = paired(a, full) if shared else (0.0, 0.0, 0.0)
            cost = st.mean(r.cost for r in by_key[(name, "medium")]) if by_key[(name, "medium")] else 0.0
            lines.append(f"| {name} | {len(shared)} | {_f(st.mean(a[i] for i in shared) if shared else None)} | {_f(st.mean(full[i] for i in shared) if shared else None)} | "
                         f"{mean:+.2f} [{lo:+.2f}, {hi:+.2f}] | ${cost:.3f} |")
    # Causes
    if causes:
        lines += ["", "**Why fields were lost** (fields where the two agents' marks differ; ours observed from the trace, Exa's inferred):", "",
                  "| System | Retrieval | Reading | Reasoning | Harness |", "| - | - | - | - | - |"]
        for system in ("exa", "linkup"):
            mine = [c for c in causes if c["system"] == system]
            lines.append(f"| {system} | " + " | ".join(str(sum(c["cause"] == k for c in mine)) for k in ("retrieval", "reading", "reasoning", "harness")) + " |")
    return lines


def report(tasks: list[Task], records: list[RunRecord], scores: dict[tuple[str, str], list[TaskScore]], index: list[dict],
           citations: dict[str, str], causes: list[dict] | None = None, subsets: dict | None = None) -> str:
    lines = [f"# Results ({len(tasks)} tasks: " + ", ".join(f"{k} {v}" for k, v in sorted(_count(t.set for t in tasks).items())) + ")", ""]
    lines += ["| System | Effort | Tasks | Task score | Correct | Wrong | Unanswered | Marked high | High but wrong | Answer found on cited page | Cost / task | p50 s | p95 s | Failed | Missing |",
              "| - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |"]
    groups: dict[tuple[str, str], list[RunRecord]] = defaultdict(list)
    for r in records:
        groups[(r.system, r.effort)].append(r)
    keys = sorted(groups, key=lambda k: (k[0] not in MAIN, EFFORT_ORDER.index(k[1]) if k[1] in EFFORT_ORDER else 9, k[0]))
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
        a = {s.task_id: s.score for s in scores.get(("linkup", effort), []) if s.marks}
        b = {s.task_id: s.score for s in scores.get(("exa", effort), []) if s.marks}
        if a and b:
            mean, low, high = paired(a, b)
            lines.append(f"- {effort}: {mean:+.2f} [{low:+.2f}, {high:+.2f}] over {len(set(a) & set(b))} shared tasks")
    if index:
        lines += ["", "**Same-query index test** (known answer anywhere in the top 10 results):", "",
                  "| Engine | Answers found | Median seconds | Median characters | Cost / query |", "| - | - | - | - | - |"]
        for engine in ("linkup", "exa"):
            rows = [i["engines"][engine] for i in index if engine in i["engines"]]
            hits = [v for r in rows for v in r["found"].values()]
            queries = sum(len(i["queries"]) for i in index if engine in i["engines"])
            lines.append(f"| {engine} | {sum(hits)}/{len(hits)} | {st.median(r['seconds'] for r in rows):.2f} | {st.median(r['chars'] for r in rows):.0f} | "
                         f"${sum(r['cost'] for r in rows) / queries:.4f} |")
    lines += extra_sections(tasks, records, scores, causes, subsets)
    lines += ["", "**Per task** (c correct, w wrong, u unanswered, l list score):", "", "| Task | " + " | ".join(f"{s} {e}" for s, e in keys) + " |",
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
