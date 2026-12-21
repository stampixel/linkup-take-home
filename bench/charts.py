"""One local page of charts comparing Linkup Agent with Exa Agent, built from the stored results.

    uv run python -m bench.charts        # writes results/charts/index.html and the README's images

No network and no libraries: the page holds its own data. Scores come from the same scorer as the reports.
"""

from __future__ import annotations

import collections
import json
import pathlib
import statistics as st

from .citations import citation_key
from .judge import Judge
from .readme_charts import write
from .readme_numbers import loss_by_cause, primary_pages
from .score import paired, score_task, summarize
from .store import Store
from .tasks import apply_corrections, load_tasks

R = pathlib.Path("results")
EFFORTS = ("low", "medium", "high")
GROUPS = {"people": "Job changes", "registry": "French and German registers", "filings": "Company filings", "lists": "Lists",
          "enrich": "Filling in rows", "traps": "Trap questions"}


def _keyed(tasks, records, judge, verdicts) -> dict:
    by_id = {t.id: t for t in tasks}
    scored, runs = collections.defaultdict(list), collections.defaultdict(list)
    cites = collections.defaultdict(list)
    for r in records:
        t, k = by_id[r.task_id], (r.system, r.effort)
        scored[k].append(score_task(t, r, judge))
        runs[k].append(r)
        # Lists get one mark each, so they are left out, as are pages that would not open.
        cites[k] += [v["status"] for p in t.paths() if (v := verdicts.get(citation_key(r, p))) and v["status"] in ("backed", "not backed", "not on page")]
    task_scores = {k: {s.task_id: s.score for s in v if s.marks} for k, v in scored.items()}
    out: dict = {}
    for system in ("linkup", "exa"):
        rows = [summarize(scored[(system, e)], runs[(system, e)]) for e in EFFORTS]
        out[system] = {
            "score": [x["task_score"] for x in rows], "wrong": [x["wrong"] for x in rows], "blank": [x["unanswered"] for x in rows],
            "tasks": [x["tasks"] for x in rows],
            "cited": [sum(v == "backed" for v in cites[(system, e)]) / len(cites[(system, e)]) for e in EFFORTS],
            "groups": {e: [st.mean(v for i, v in task_scores[(system, e)].items() if by_id[i].group == g) for g in GROUPS] for e in ("low", "medium")},
        }
    out["difference"] = [paired(task_scores[("linkup", e)], task_scores[("exa", e)]) for e in EFFORTS]
    out["no_search"] = st.mean(task_scores[("baseline", "none")].values())
    out["swap"] = st.mean(task_scores[("swap", "low")].values())
    return out


def collect() -> dict:
    tasks = load_tasks("tasks/headline.jsonl")
    ids = {t.id for t in tasks}
    records = [r for r in Store("results").load_all() if r.task_id in ids]
    judge = Judge(R / "judge_cache.jsonl")
    verdicts = json.loads((R / "claim_support.json").read_text())["verdicts"]
    runs = {(s, e): [r for r in records if (r.system, r.effort) == (s, e)] for s in ("linkup", "exa") for e in EFFORTS}
    index = {t.id: json.loads((R / "index" / f"{t.id}.json").read_text())["engines"] for t in tasks}

    def found(engine, group=None):
        v = [x for t in tasks if group in (None, t.group) for x in index[t.id][engine]["found"].values()]
        return sum(v), len(v)

    pages, n_pages = primary_pages([json.loads(line) for line in pathlib.Path("tasks/headline.jsonl").read_text().splitlines()])
    rows = [("All answers", None), ("Job changes", "people"), ("French and German registers", "registry"), ("Complete lists", "lists")]
    replay = json.loads((R / "replay-harness-changes.json").read_text())["medium"]
    return {
        "groups": list(GROUPS.values()),
        "keys": {"frozen": _keyed(tasks, records, judge, verdicts),
                 "corrected": _keyed(apply_corrections(tasks, "tasks/headline-corrections.jsonl"), records, judge, verdicts)},
        "cost": {s: [st.mean(r.cost for r in runs[(s, e)]) for e in EFFORTS] for s in ("linkup", "exa")},
        "seconds": {s: [summarize([], runs[(s, e)])["p50_seconds"] for e in EFFORTS] for s in ("linkup", "exa")},
        "index": {"rows": [name for name, _ in rows] + ["The primary source page itself"],
                  **{e: [found(e, g) for _, g in rows] + [(pages[e], n_pages)] for e in ("linkup", "exa")},
                  "seconds": {e: st.median(i[e]["seconds"] for i in index.values()) for e in ("linkup", "exa")}},
        "loss": loss_by_cause(),
        "v2": json.loads((R / "v2.json").read_text()),
        "replay": {"as_run": replay["as run"]["score"], "both": replay["both"]["score"]},
    }


def build(data: dict) -> str:
    template = pathlib.Path(__file__).with_name("charts_template.html").read_text()
    return template.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))


def main() -> None:
    out = R / "charts" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    data = collect()
    out.write_text(build(data))
    print("wrote", out, "and", len(write(data, out.parent)), "README images")


if __name__ == "__main__":
    main()
