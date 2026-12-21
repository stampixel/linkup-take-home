"""bench run | index | score | report. Results live in results/; scoring and reports need no keys except the judge for new text."""

from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import re
import sys

from linkup_agent.config import Features

from .citations import Fetcher, check_citations
from .judge import Judge
from .report import report
from .run_baseline import run_baseline
from .run_exa import run_exa
from .run_linkup import run_linkup
from .run_swap import run_swap
from .score import score_task
from .spend import AGENT_PRICE, SEARCH_PRICE, ExaSpend, SpendError
from .store import Store
from .tasks import apply_corrections, load_tasks


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bench")
    sub = p.add_subparsers(dest="command", required=True)
    g = sub.add_parser("gold", help="re-open every answer's source and check the stored quote states it")
    g.add_argument("--tasks", required=True)
    g.add_argument("--only", help="comma-separated task ids")
    g.add_argument("--fresh", action="store_true", help="ignore cached pages (use on run day)")
    s = sub.add_parser("subsets", help="draw the high, feature-off and repeat subsets (seed 7)")
    s.add_argument("--tasks", required=True)
    s.add_argument("--out", default="tasks/subsets.json")
    for name in ("run", "index", "score", "report"):
        c = sub.add_parser(name)
        c.add_argument("--tasks", default="tasks/dev.jsonl")
        c.add_argument("--results", default="results")
        c.add_argument("--limit", type=int)
        c.add_argument("--only", help="comma-separated task ids")
        if name == "run":
            c.add_argument("--system", required=True, help="linkup, exa, baseline, swap, linkup-no-checks|official|packing, linkup-rN, exa-rN")
            c.add_argument("--subset", choices=["high", "feature_off", "repeats"], help="only the tasks in tasks/subsets.json under this name")
            c.add_argument("--effort", default="low", help="comma-separated: low,medium")
            c.add_argument("--concurrency", type=int, default=3)
        if name in ("run", "index"):
            c.add_argument("--force", action="store_true")
            c.add_argument("--dry-run", action="store_true")
        if name in ("score", "report"):
            c.add_argument("--no-citations", action="store_true")
            c.add_argument("--corrected", action="store_true", help="also apply <tasks>-corrections.jsonl; writes separate *-corrected outputs")
    return p


FEATURE_SYSTEMS = {"linkup-no-checks": Features(checks=False), "linkup-no-official": Features(official=False),
                   "linkup-no-packing": Features(packing=False)}


def system_plan(name: str):
    """(base runner, storage label, feature switches) for a --system name."""
    if name in FEATURE_SYSTEMS:
        return "linkup", name, FEATURE_SYSTEMS[name]
    if re.fullmatch(r"(linkup|exa)-r\d+", name):
        return name.split("-r")[0], name, None
    if name == "linkup-v2":  # the current agent, after the first benchmark (PROTOCOL-V2.md)
        return "linkup", name, None
    if name in ("linkup", "exa", "baseline", "swap"):
        return name, name, None
    raise SystemExit(f"unknown system {name!r}")


def expected_ids(system: str, effort: str, tasks, subsets: dict | None) -> set[str]:
    """Which tasks a (system, effort) is meant to cover, so deliberate subsets are not counted as missing runs."""
    ids = {t.id for t in tasks}
    if not subsets:
        return ids
    if system in FEATURE_SYSTEMS:
        return ids & set(subsets["feature_off"])
    if re.fullmatch(r"(linkup|exa)-r\d+", system):
        return ids & set(subsets["repeats"])
    if effort == "high":
        return ids & set(subsets["high"])
    return ids


def _subsets_for(tasks_path: str) -> dict | None:
    f = pathlib.Path(tasks_path).with_name("subsets.json")
    return json.loads(f.read_text()) if f.is_file() and pathlib.Path(tasks_path).name == "headline.jsonl" else None


def _tasks(args):
    tasks = load_tasks(args.tasks)
    if getattr(args, "subset", None):
        wanted = set(json.loads(pathlib.Path(args.tasks).with_name("subsets.json").read_text())[args.subset])
        tasks = [t for t in tasks if t.id in wanted]
    if args.only:
        wanted = set(args.only.split(","))
        tasks = [t for t in tasks if t.id in wanted]
    return tasks[: args.limit] if args.limit else tasks


def _gold(args) -> int:
    from .gold import GoldFetcher, check_task
    raw = [json.loads(line) for line in pathlib.Path(args.tasks).read_text().splitlines() if line.strip()]
    if args.only:
        raw = [t for t in raw if t["id"] in set(args.only.split(","))]
    load_tasks(args.tasks)  # the file must also be a valid task file

    async def go():
        fetch = GoldFetcher(fresh=args.fresh)
        out = []
        for t in raw:
            out += await check_task(t, fetch)
        await fetch.http.aclose()
        return out

    results = asyncio.run(go())
    bad = [r for r in results if not r["status"].startswith("ok")]
    other = [r for r in results if r["status"] == "ok (verified another way)"]
    for r in bad:
        print(f"{r['task']:18} {r['path']:34} {r['status']:28} {r['url'] or ''}")
    extra = f" ({len(other)} of them by a recorded second check, their page being closed to plain HTTP)" if other else ""
    print(f"{len(results) - len(bad)} of {len(results)} answers confirmed by their source{extra}; {len(bad)} to fix")
    return 1 if bad else 0


def _subsets(args) -> int:
    from .gold import draw_subsets
    raw = [json.loads(line) for line in pathlib.Path(args.tasks).read_text().splitlines() if line.strip()]
    subsets = draw_subsets(raw)
    pathlib.Path(args.out).write_text(json.dumps(subsets, indent=1) + "\n")
    print({k: len(v) for k, v in subsets.items()}, "->", args.out)
    return 0


def _lost(mark: str, other: str) -> bool:
    """This side did worse on the field than the other side."""
    if mark.startswith("list ") and other.startswith("list "):
        return float(mark.split()[1]) < float(other.split()[1])
    return mark != "correct"


async def _causes(store, by_task, records, scores, index) -> list[dict]:
    """One cause for each side that lost a field on which the two agents' marks differ."""
    from .causes import disagreements, exa_cause, linkup_cause
    from .index_test import _found_path
    rec = {(r.system, r.effort, r.task_id): r for r in records}
    idx = {i["task_id"]: i for i in index}
    fetcher = Fetcher(store.root / "pages")
    out = []
    for d in disagreements(scores):
        task = by_task[d["task"]]
        gold = task.gold[d["path"]]
        for system, other in (("linkup", "exa"), ("exa", "linkup")):
            if not _lost(d[system], d[other]):
                continue
            record = rec[(system, d["effort"], d["task"])]
            if system == "linkup":
                c = linkup_cause(task, d["path"], record, record.extra.get("trace"))
            else:
                in_index = bool(((idx.get(task.id) or {}).get("engines", {}).get("exa", {}).get("found") or {}).get(d["path"], False))
                urls = [u for p, f in record.fields.items() if p == d["path"] or p.startswith(d["path"] + "[") for u in f.citations[:3]]
                pages = [await fetcher.get(u) for u in dict.fromkeys(urls)][:6] if gold is not None else []
                c = exa_cause(task, d["path"], record, index_found=in_index, cited_page_has=any(p and _found_path(gold, p) for p in pages))
            out.append({"effort": d["effort"], "task": d["task"], "group": task.group, "path": d["path"], "system": system, "mark": d[system], **c})
    return out


async def _gather(jobs, concurrency: int):
    sem = asyncio.Semaphore(concurrency)

    async def one(job):
        async with sem:
            return await job()

    return await asyncio.gather(*(one(j) for j in jobs), return_exceptions=True)  # one failure must not cancel runs in flight


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "gold":
        return _gold(args)
    if args.command == "subsets":
        return _subsets(args)
    store = Store(args.results)
    tasks = _tasks(args)
    if args.command == "run":
        base, label, features = system_plan(args.system)
        efforts = list(dict.fromkeys(args.effort.split(","))) if base != "baseline" else ["none"]
        todo = [(t, e) for e in efforts for t in tasks if args.force or not store.has(label, e, t.id)]
        if args.dry_run:
            price = sum(AGENT_PRICE[e] for _, e in todo) if base == "exa" else len(todo) * 10 * SEARCH_PRICE["lite"] if base == "swap" else 0.0
            try:
                spent = f"${ExaSpend().total():.3f}"
            except SpendError as exc:
                spent = f"unknown ({exc})"
            print(f"would run {len(todo)} {args.system} tasks ({', '.join(efforts)}); Exa spend ${price:.3f}; already spent {spent}")
            return 0
        runner = {"linkup": lambda t, e: run_linkup(t, e, store, force=args.force, system=label, features=features),
                  "exa": lambda t, e: run_exa(t, e, store, force=args.force, system=label),
                  "swap": lambda t, e: run_swap(t, e, store, force=args.force),
                  "baseline": lambda t, e: run_baseline(t, store, force=args.force)}[base]
        records = asyncio.run(_gather([(lambda t=t, e=e: runner(t, e)) for t, e in todo], args.concurrency))
        failed = 0
        for (t, e), r in zip(todo, records):
            if isinstance(r, BaseException):
                failed += 1
                print(f"{args.system:8} {e:7} {t.id:20} NOT RUN   {type(r).__name__}: {r}")
            else:
                print(f"{r.system:8} {r.effort:7} {r.task_id:20} {r.status:9} ${r.cost:.4f} {r.seconds:6.1f}s {r.error or ''}")
        return 1 if failed else 0
    if args.command == "index":
        from .index_test import index_task
        if args.dry_run:
            from .index_test import queries_for
            n = sum(len(queries_for(t)) for t in tasks if args.force or not (store.root / "index" / f"{t.id}.json").is_file())
            print(f"would run {n} index queries; Exa spend ${n * SEARCH_PRICE['lite']:.3f}")
            return 0
        for t in tasks:
            out = asyncio.run(index_task(t, store, force=args.force))
            print(t.id, {k: f"{sum(v['found'].values())}/{len(v['found'])} {v['seconds']}s" for k, v in out["engines"].items()})
        return 0
    if args.corrected:
        tasks = apply_corrections(tasks, pathlib.Path(args.tasks).with_name(pathlib.Path(args.tasks).stem + "-corrections.jsonl"))
    judge = Judge(store.root / "judge_cache.jsonl")
    from .records import RunRecord
    by_task = {t.id: t for t in tasks}
    records = [r for r in store.load_all() if r.task_id in by_task]
    subsets = _subsets_for(args.tasks)
    for system, effort in sorted({(r.system, r.effort) for r in records}):
        have = {r.task_id for r in records if (r.system, r.effort) == (system, effort)}
        wanted = expected_ids(system, effort, tasks, subsets)
        for t in tasks:
            if t.id in wanted and t.id not in have:  # a missing run scores zero instead of silently shrinking the average
                records.append(RunRecord(system, effort, t.id, "failed", None, "", {}, 0.0, 0.0, None, "missing", None, {"missing": True}))
    scores: dict = {}
    for r in records:
        scores.setdefault((r.system, r.effort), []).append(score_task(by_task[r.task_id], r, judge))
    stem = pathlib.Path(args.tasks).stem + ("-corrected" if args.corrected else "")  # one set of outputs per task file: report-headline.md, report-samples.md, ...
    (store.root / f"scores-{stem}.json").write_text(json.dumps({f"{k[0]}|{k[1]}": [s.__dict__ for s in v] for k, v in scores.items()}, indent=1))
    citations = {}
    if not args.no_citations:
        cache = store.root / "citations.json"
        citations = json.loads(cache.read_text()) if cache.exists() else {}
        from .citations import citation_key
        wanted = {citation_key(r, p): r for r in records for p in by_task[r.task_id].paths()
                  if r.fields.get(p) and r.fields[p].value is not None and r.fields[p].citations}
        todo = list({id(r): r for k, r in wanted.items() if k not in citations}.values())
        if todo:
            citations.update(asyncio.run(check_citations(tasks, todo, Fetcher(store.root / "pages"))))
            cache.write_text(json.dumps(citations, indent=1))
        citations = {k: v for k, v in citations.items() if k in wanted}  # only verdicts for the answers being reported
    index = [json.loads(p.read_text()) for p in sorted((store.root / "index").glob("*.json")) if p.stem in by_task]
    causes = asyncio.run(_causes(store, by_task, records, scores, index))
    (store.root / f"causes-{stem}.json").write_text(json.dumps(causes, indent=1, ensure_ascii=False))
    text = report(tasks, records, scores, index, citations, causes=causes, subsets=subsets)
    (store.root / f"report-{stem}.md").write_text(text)
    print(text)
    print(f"judge cost this run ${judge.cost:.4f}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
