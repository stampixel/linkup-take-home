"""What one rule change is worth, measured on stored evidence, with no new searches or model calls.

    uv run python -m bench.replay --effort medium

Rebuilds each run's evidence table from its trace and judges it twice: with the rule as it ran, which must reproduce the
stored output (the check that the replay is faithful), and with the change. This is an after-the-fact estimate on the
same tasks that revealed the problem. It is never the headline score.

The change: "not started yet" is read only from wording about taking the job ("will become", "will succeed", "takes
office on") or a stated future date, not from any "will" in the sentence ("CEO X will present the results").
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re

from linkup_agent.ledger import Evidence, Ledger, Slot
from linkup_agent.text import normalize

from .judge import Judge
from .records import RunRecord
from .score import score_task
from .store import Store
from .tasks import load_tasks

STARTS_LATER = re.compile(
    r"\b(?:(?:will|would|shall|is set to|set to|is due to|is scheduled to|is expected to|to) (?:\w+ )?(?:become|succeed|replace|take (?:over|office|up|on|the)|assume|join|"
    r"start|begin|step (?:into|up)|be (?:appointed|named|promoted)|serve as|lead)|takes? office (?:on|in)|incoming|designate|successor|"
    r"next (?:president|chair|chief|ceo|cfo|cto|cro|head|director|governor))\b")


def _date(x):
    return dt.date.fromisoformat(x) if x else None


def rebuild(trace_dir: str) -> tuple[Ledger, dt.date]:
    events = [json.loads(line) for line in (pathlib.Path(trace_dir) / "trace.jsonl").read_text().splitlines() if line.strip()]
    today = dt.date.fromisoformat(next(e["today"] for e in events if e["type"] == "start"))
    slots = [Slot(id=s["id"], question=s["question"], kind=s["kind"], subject=s.get("subject") or "", row=s.get("row"),
                  official_domains=s.get("official_domains") or []) for e in events if e["type"] == "plan" for s in e["slots"]]
    ledger = Ledger(slots)
    ids = {s.id for s in slots}
    for e in events:
        for a in (e.get("added") or []) if e["type"] == "evidence" else []:
            if a["slot"] in ids:
                ledger.add(Evidence(a["slot"], a["value"], a["stance"], a["quote"], a["url"], "", published=_date(a.get("published")),
                                    effective=_date(a.get("effective")), official=bool(a.get("official"))))
    return ledger, today


def relax(ledger: Ledger, today: dt.date) -> int:
    """Remove the 'tomorrow' marker from evidence whose wording is not about taking the job. Returns how many changed."""
    n, tomorrow = 0, today + dt.timedelta(days=1)
    for items in ledger.evidence.values():
        for e in items:
            if e.stance == "supports" and e.effective == tomorrow and not STARTS_LATER.search(normalize(e.quote)):
                e.effective, n = None, n + 1
    return n


def _set(structured: dict, task, path: str, value) -> None:
    m = re.fullmatch(r"([^.\[\]]+)\[(\d+)\]\.(.+)", path)
    if not m:
        structured[path] = value
        return
    rows = structured.get(m[1]) or []
    if int(m[2]) < len(rows):
        rows[int(m[2])][m[3]] = value


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="bench.replay")
    p.add_argument("--tasks", default="tasks/headline.jsonl")
    p.add_argument("--effort", default="low,medium")
    args = p.parse_args(argv)
    store, tasks = Store("results"), load_tasks(args.tasks)
    judge = Judge(store.root / "judge_cache.jsonl")
    summary = {}
    for effort in args.effort.split(","):
        before = after = same = total = changed = 0.0
        recovered, n = [], 0
        for task in tasks:
            if not store.has("linkup", effort, task.id) or not task.paths():
                continue
            rec = store.load("linkup", effort, task.id)
            ledger, today = rebuild(rec.extra["trace"])
            roles = [s for s in ledger.slots if s.kind == "role" and s.id in rec.fields]
            asran = {s.id: ledger.judge(s, today).value for s in roles}
            same += sum(asran[s.id] == rec.fields[s.id].value for s in roles)
            total += len(roles)
            changed += relax(ledger, today)
            new = json.loads(json.dumps(rec.structured))
            for s in roles:
                v = ledger.judge(s, today).value
                if v != asran[s.id]:
                    _set(new, task, s.id, v)
                    recovered.append((task.id, s.id, asran[s.id], v))
            old_score = score_task(task, rec, judge)
            new_score = score_task(task, RunRecord(**{**rec.__dict__, "structured": new}), judge)
            before, after, n = before + old_score.score, after + new_score.score, n + 1
        summary[effort] = {"tasks": n, "score_as_run": round(before / n, 3), "score_with_change": round(after / n, 3), "role_fields": int(total),
                           "replay_matches_stored_output": int(same), "evidence_items_changed": int(changed), "fields_changed": recovered}
        print(f"{effort}: {before / n:.3f} as run -> {after / n:.3f} with the change | replay reproduces {int(same)} of {int(total)} stored role answers | "
              f"{len(recovered)} fields change")
        for r in recovered:
            print("   ", *r, sep=" | ")
    (store.root / "replay-not-started-rule.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
