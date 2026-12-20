"""bench run | index | score | report. Results live in results/; scoring and reports need no keys except the judge for new text."""

from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sys

from .citations import Fetcher, check_citations
from .judge import Judge
from .report import report
from .run_baseline import run_baseline
from .run_exa import run_exa
from .run_linkup import run_linkup
from .score import score_task
from .spend import AGENT_PRICE, SEARCH_PRICE, ExaSpend, SpendError
from .store import Store
from .tasks import load_tasks


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bench")
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("run", "index", "score", "report"):
        c = sub.add_parser(name)
        c.add_argument("--tasks", default="tasks/dev.jsonl")
        c.add_argument("--results", default="results")
        c.add_argument("--limit", type=int)
        c.add_argument("--only", help="comma-separated task ids")
        if name == "run":
            c.add_argument("--system", required=True, choices=["linkup", "exa", "baseline"])
            c.add_argument("--effort", default="low", help="comma-separated: low,medium")
            c.add_argument("--concurrency", type=int, default=3)
        if name in ("run", "index"):
            c.add_argument("--force", action="store_true")
            c.add_argument("--dry-run", action="store_true")
        if name in ("score", "report"):
            c.add_argument("--no-citations", action="store_true")
    return p


def _tasks(args):
    tasks = load_tasks(args.tasks)
    if args.only:
        wanted = set(args.only.split(","))
        tasks = [t for t in tasks if t.id in wanted]
    return tasks[: args.limit] if args.limit else tasks


async def _gather(jobs, concurrency: int):
    sem = asyncio.Semaphore(concurrency)

    async def one(job):
        async with sem:
            return await job()

    return await asyncio.gather(*(one(j) for j in jobs), return_exceptions=True)  # one failure must not cancel runs in flight


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    store = Store(args.results)
    tasks = _tasks(args)
    if args.command == "run":
        efforts = list(dict.fromkeys(args.effort.split(","))) if args.system != "baseline" else ["none"]
        todo = [(t, e) for e in efforts for t in tasks if args.force or not store.has(args.system, e, t.id)]
        if args.dry_run:
            price = sum(AGENT_PRICE[e] for _, e in todo) if args.system == "exa" else 0.0
            try:
                spent = f"${ExaSpend().total():.3f}"
            except SpendError as exc:
                spent = f"unknown ({exc})"
            print(f"would run {len(todo)} {args.system} tasks ({', '.join(efforts)}); Exa spend ${price:.3f}; already spent {spent}")
            return 0
        runner = {"linkup": lambda t, e: run_linkup(t, e, store, force=args.force),
                  "exa": lambda t, e: run_exa(t, e, store, force=args.force),
                  "baseline": lambda t, e: run_baseline(t, store, force=args.force)}[args.system]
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
            print(f"would run {len(tasks)} index queries; Exa spend ${len(tasks) * SEARCH_PRICE['lite']:.3f}")
            return 0
        for t in tasks:
            out = asyncio.run(index_task(t, store, force=args.force))
            print(t.id, {k: f"{sum(v['found'].values())}/{len(v['found'])} {v['seconds']}s" for k, v in out["engines"].items()})
        return 0
    judge = Judge(store.root / "judge_cache.jsonl")
    from .records import RunRecord
    by_task = {t.id: t for t in tasks}
    records = [r for r in store.load_all() if r.task_id in by_task]
    for system, effort in sorted({(r.system, r.effort) for r in records}):
        have = {r.task_id for r in records if (r.system, r.effort) == (system, effort)}
        for t in tasks:
            if t.id not in have:  # a missing run scores zero instead of silently shrinking the average
                records.append(RunRecord(system, effort, t.id, "failed", None, "", {}, 0.0, 0.0, None, "missing", None, {"missing": True}))
    scores: dict = {}
    for r in records:
        scores.setdefault((r.system, r.effort), []).append(score_task(by_task[r.task_id], r, judge))
    (store.root / "scores.json").write_text(json.dumps({f"{k[0]}|{k[1]}": [s.__dict__ for s in v] for k, v in scores.items()}, indent=1))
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
    text = report(tasks, records, scores, index, citations)
    (store.root / "report.md").write_text(text)
    print(text)
    print(f"judge cost this run ${judge.cost:.4f}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
