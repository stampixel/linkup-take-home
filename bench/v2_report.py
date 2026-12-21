"""Version 2 against version 1 and Exa Agent, by the rules in PROTOCOL-V2.md.

    uv run python -m bench.v2_report        # prints the comparison and writes results/v2.json
"""

from __future__ import annotations

import collections
import json
import pathlib
import statistics as st

from .judge import Judge
from .score import paired, score_task, summarize
from .store import Store
from .tasks import apply_corrections, load_tasks

SYSTEMS = {"v1": "linkup", "v2": "linkup-v2", "exa": "exa"}


def compare(tasks, store, judge) -> dict:
    out = {}
    for effort in ("low", "medium"):
        scores, row = {}, {}
        for name, system in SYSTEMS.items():
            records = [store.load(system, effort, t.id) for t in tasks]
            marked = [score_task(t, r, judge) for t, r in zip(tasks, records)]
            s = summarize(marked, records)
            scores[name] = {m.task_id: m.score for m in marked if m.marks}
            groups = collections.defaultdict(list)
            for t, m in zip(tasks, marked):
                if m.marks:
                    groups[t.group].append(m.score)
            row[name] = {"score": s["task_score"], "correct": s["correct"], "wrong": s["wrong"], "blank": s["unanswered"], "cost": s["cost_mean"], "seconds": s["p50_seconds"],
                         "tasks": s["tasks"], "groups": {g: st.mean(v) for g, v in groups.items()}, "marks": {m.task_id: m.marks for m in marked}}
        row["v2_minus_v1"], row["v2_minus_exa"], row["v1_minus_exa"] = (paired(scores[a], scores[b]) for a, b in (("v2", "v1"), ("v2", "exa"), ("v1", "exa")))
        out[effort] = row
    return out


def collect() -> dict:
    store, judge = Store("results"), Judge("results/judge_cache.jsonl")
    old = load_tasks("tasks/headline.jsonl")
    return {"same_48_original_key": compare(old, store, judge),
            "same_48_corrected_key": compare(apply_corrections(old, "tasks/headline-corrections.jsonl"), store, judge),
            "new_12": compare(load_tasks("tasks/fresh.jsonl"), store, judge)}


def main() -> None:
    data = collect()
    pathlib.Path("results/v2.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    for test, efforts in data.items():
        print(f"\n== {test}")
        for effort, row in efforts.items():
            for name in SYSTEMS:
                r = row[name]
                print(f"  {effort:6} {name:4} score {r['score']:.3f}  correct {r['correct']:.0%}  wrong {r['wrong']:.0%}  blank {r['blank']:.0%}  ${r['cost']:.3f}  {r['seconds']:.0f} s  "
                      + " ".join(f"{g} {v:.2f}" for g, v in r["groups"].items()))
            for k in ("v2_minus_v1", "v2_minus_exa", "v1_minus_exa"):
                m, lo, hi = row[k]
                print(f"         {k:13} {m:+.3f} ({lo:+.3f} to {hi:+.3f})")


if __name__ == "__main__":
    main()
