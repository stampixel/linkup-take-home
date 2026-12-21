"""The README's figures that are not in the reports, recomputed from the stored files.

    uv run python -m bench.readme_numbers
"""

from __future__ import annotations

import collections
import json
import pathlib
import statistics as st
from urllib.parse import urlsplit

from .tasks import load_tasks

R = pathlib.Path("results")


def value(mark: str) -> float:
    return float(mark.split()[1]) if mark.startswith("list ") else float(mark == "correct")


def loss_by_cause() -> dict[str, dict[str, float]]:
    """Share of the score we lost to Exa, by cause and effort, on the corrected key."""
    scores = json.loads((R / "scores-headline-corrected.json").read_text())
    causes = json.loads((R / "causes-headline-corrected.json").read_text())
    out = {}
    for effort in ("low", "medium", "high"):
        ours = {s["task_id"]: s["marks"] for s in scores[f"linkup|{effort}"]}
        exa = {s["task_id"]: s["marks"] for s in scores[f"exa|{effort}"]}
        lost = collections.Counter()
        for c in causes:
            if c["system"] == "linkup" and c["effort"] == effort:
                a, b = ours[c["task"]], exa[c["task"]]
                lost[c["cause"]] += (value(b[c["path"]]) - value(a[c["path"]])) / len(a)
        total = sum(lost.values())
        out[effort] = {k: v / total for k, v in lost.most_common()}
    return out


def loss_shares() -> None:
    causes = json.loads((R / "causes-headline-corrected.json").read_text())
    print("Share of the score we lost to Exa, by cause (corrected key):")
    for effort, shares in loss_by_cause().items():
        print(f"  {effort:7}", {k: f"{v:.0%}" for k, v in shares.items()})
    fields = {(c["task"], c["path"]) for c in causes if c["system"] == "linkup"}
    print("  fields lost, counted per effort:", sum(c["system"] == "linkup" for c in causes), "| distinct fields:", len(fields))


def primary_pages(tasks_raw: list[dict]) -> tuple[dict, int]:
    def key(u):
        x = urlsplit(u or "")
        return (x.hostname or "").removeprefix("www."), x.path.rstrip("/"), x.query

    n, got = 0, collections.Counter()
    for t in tasks_raw:
        idx = json.loads((R / "index" / f"{t['id']}.json").read_text())
        for src in {key(s["url"]) for s in t.get("sources", {}).values()}:
            n += 1
            for e in ("linkup", "exa"):
                got[e] += src in {key(u) for u in idx["engines"][e]["urls"]}
    return dict(got), n


def citations_by_row(tasks) -> None:
    by_id = {t.id: t for t in tasks}
    for effort in ("low", "medium", "high"):
        c = collections.Counter()
        for f in (R / "exa" / effort).glob("h-*.json"):
            if f.name.count(".") > 1:
                continue
            rec = json.loads(f.read_text())
            inputs = {k for row in by_id[rec["task_id"]].data or [] for k in row}
            for p, x in rec["fields"].items():
                if x["value"] is not None and p.split(".")[-1] not in inputs:
                    c[x["granularity"]] += 1
        print(f"Exa {effort}: cited by row for {c['row'] / sum(c.values()):.0%} of filled fields (copied input columns left out)")


def results_per_search() -> None:
    for system in ("linkup", "swap"):
        hits = []
        for f in (R / system / "low").glob("h-*.json"):
            if f.name.count(".") == 1:
                trace = pathlib.Path(json.loads(f.read_text())["extra"]["trace"]) / "trace.jsonl"
                hits += [e["hits"] for e in map(json.loads, trace.read_text().splitlines()) if e.get("type") == "search"]
        print(f"{system}: {st.mean(hits):.0f} results per search on average")


if __name__ == "__main__":
    raw = [json.loads(line) for line in pathlib.Path("tasks/headline.jsonl").read_text().splitlines()]
    loss_shares()
    print("Primary source page returned in the top 10 (same host, path and query): {} of {}".format(*primary_pages(raw)))
    citations_by_row(load_tasks("tasks/headline.jsonl"))
    results_per_search()
