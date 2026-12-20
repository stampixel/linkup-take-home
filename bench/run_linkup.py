"""Linkup Agent as a benchmark system. Traces go under results/linkup/<effort>/traces/ so they ship with the results."""

from __future__ import annotations

import datetime as dt
import time

from linkup_agent import run

from .records import RunRecord, from_linkup
from .store import Store
from .tasks import Task


async def run_linkup(task: Task, effort: str, store: Store, *, linkup=None, model=None, force: bool = False, today: dt.date | None = None,
                     system: str = "linkup", features=None, after=None) -> RunRecord:
    """`system` is the label the run is stored under (linkup, linkup-no-packing, linkup-r2, swap)."""
    if store.has(system, effort, task.id) and not force:
        return store.load(system, effort, task.id)
    trace_dir = store.root / system / effort / "traces"
    start = time.monotonic()
    try:
        result = await run(task.query, effort=effort, output_schema=task.output_schema, input={"data": task.data} if task.data else None,
                           linkup=linkup, model=model, trace_dir=trace_dir, today=today, features=features)
    except Exception:
        # A harness crash (missing key, a bug) is not the agent failing: store nothing, so it is fixed and run again.
        # The agent's own failures come back as status "failed" and are stored and scored.
        raise
    d = result.to_dict()
    status = "failed" if d["status"] == "failed" else "completed"
    record = RunRecord(system, effort, task.id, status, d["output"]["structured"], d["output"]["text"], from_linkup(d), d["costDollars"]["total"],
                       d["seconds"], None, d.get("error"), d["stopReason"],
                       {"trace": d["trace"], "schema_valid": d["schemaValid"], "usage": d["usage"], "cost_split": d["costDollars"], "agent_status": d["status"]})
    if after is not None:
        record.extra.update(after())
    return store.save(record, d)
