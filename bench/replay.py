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

from linkup_agent.loop import _coerce, _leaf_schema
from linkup_agent.text import host, normalize

from .frozen.ledger_v1 import Evidence, Ledger, Slot, same_value  # the rules the saved runs were judged by, not today's
from .judge import Judge
from .records import RunRecord
from .score import score_task
from .store import Store
from .tasks import load_tasks

# The corrected rule, as it was when this estimate was made.
STARTS_LATER = re.compile(
    r"\b(?:(?:will|would|shall|is set to|set to|is expected to|is due to|due to|is scheduled to) (?:\w+ ){0,2}?(?:become|succeed|replace|take (?:over|office|up|on|the)|"
    r"assume|join|start|begin|step|serve|leave|resign|retire|depart|hand over|be (?:appointed|named|promoted|replaced|succeeded))|"
    r"to succeed|to take (?:office|over|up)|takes? office (?:on|in)|incoming|designate|"
    r"next (?:president|chair|chief|ceo|cfo|cto|cro|head|director|governor)|to step down|to join)\b"
)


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


def best_supported(ledger: Ledger, slot: Slot) -> str | None:
    """For a field that would be left blank: the value named by the most different sites, if any evidence supports one."""
    groups: list[tuple[str, set]] = []
    for e in ledger.evidence.get(slot.id, []):
        if e.stance != "supports" or not e.value:
            continue
        for value, hosts in groups:
            if same_value(value, e.value, slot.kind):
                hosts.add(host(e.url))
                break
        else:
            groups.append((e.value, {host(e.url)}))
    return max(groups, key=lambda g: len(g[1]))[0] if groups else None


def _set(structured: dict, task, path: str, value) -> None:
    m = re.fullmatch(r"([^.\[\]]+)\[(\d+)\]\.(.+)", path)
    if not m:
        structured[path] = value
        return
    rows = structured.get(m[1]) or []
    if int(m[2]) < len(rows):
        rows[int(m[2])][m[3]] = value


def replay(task, rec, judge, wording: bool, fill: bool):
    """The task's score and fields with the chosen changes applied to its stored evidence."""
    ledger, today = rebuild(rec.extra["trace"])
    slots = [s for s in ledger.slots if s.id in rec.fields]
    asran = {s.id: ledger.judge(s, today).value for s in slots}
    if wording:
        relax(ledger, today)
    new, changed = json.loads(json.dumps(rec.structured)), []
    for s in slots:
        v = ledger.judge(s, today).value
        if v is None and fill:
            v = best_supported(ledger, s)
        if v != asran[s.id]:
            value, ok = _coerce(v, _leaf_schema(task.output_schema, s.path))
            if ok:
                _set(new, task, s.id, value)
                changed.append(s.id)
    scored = score_task(task, RunRecord(**{**rec.__dict__, "structured": new}), judge)
    faithful = sum((asran[s.id] is None) == (rec.fields[s.id].value is None) for s in slots)
    return scored, changed, faithful, len(slots)


CHANGES = {"as run": (False, False), "wording rule": (True, False), "never blank when evidence backs a value": (False, True), "both": (True, True)}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="bench.replay")
    p.add_argument("--tasks", default="tasks/headline.jsonl")
    p.add_argument("--effort", default="low,medium,high")
    args = p.parse_args(argv)
    store, tasks = Store("results"), load_tasks(args.tasks)
    judge = Judge(store.root / "judge_cache.jsonl")
    summary: dict = {}
    for effort in args.effort.split(","):
        for name, (wording, fill) in CHANGES.items():
            scores, marks, fields, ok, total = [], [], [], 0, 0
            for task in tasks:
                if not store.has("linkup", effort, task.id) or not task.paths():
                    continue
                scored, changed, faithful, n = replay(task, store.load("linkup", effort, task.id), judge, wording, fill)
                scores.append(scored.score)
                marks += [m for m in scored.marks.values() if not m.startswith("list ")]
                fields += [f"{task.id} {c}: {scored.marks.get(c)}" for c in changed]
                ok, total = ok + faithful, total + n
            row = {"score": round(sum(scores) / len(scores), 3), "correct": marks.count("correct"), "wrong": marks.count("wrong"),
                   "blank": marks.count("unanswered"), "fields_changed": fields}
            summary.setdefault(effort, {"replay_check": f"{ok} of {total} fields filled or blank exactly as stored"})[name] = row
            print(f"{effort:7} {name:40} score {row['score']:.3f}  correct {row['correct']}  wrong {row['wrong']}  blank {row['blank']}")
        print(f"        check: {summary[effort]['replay_check']}")
    (store.root / "replay-harness-changes.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
