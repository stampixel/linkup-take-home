"""No-search baseline: the model answers from memory with the same output schema. It shows how much a task is recall."""

from __future__ import annotations

import copy
import datetime as dt
import json
import os
import time

from linkup_agent.config import HAIKU, load_env
from linkup_agent.llm import AnthropicModel, ModelError

from .records import FieldOut, RunRecord, flatten
from .store import Store
from .tasks import Task

SYSTEM = """Answer the research task from your own knowledge. You have no tools and no web access. Today is {today}.
Fill every field you can. Use null where you do not know, or where the answer may have changed after your knowledge ends."""


def strict_schema(schema: dict) -> dict:
    """Make a schema acceptable to structured outputs: every object closed, every property required (nulls allowed)."""
    s = copy.deepcopy(schema)

    def walk(node: dict) -> None:
        if not isinstance(node, dict):
            return
        for keyword in ("format", "maxItems", "minItems"):
            node.pop(keyword, None)
        if node.get("type") == "object" or "properties" in node:
            props = node.get("properties", {})
            node["additionalProperties"] = False
            node["required"] = list(props)
            for child in props.values():
                walk(child)
        if "items" in node:
            walk(node["items"])

    walk(s)
    return s


async def run_baseline(task: Task, store: Store, *, model=None, force: bool = False, today: dt.date | None = None) -> RunRecord:
    if store.has("baseline", "none", task.id) and not force:
        return store.load("baseline", "none", task.id)
    if model is None:
        load_env()
        model = AnthropicModel(api_key=os.environ.get("ANTHROPIC_API_KEY"))
    user = f"Task: {task.query}"
    if task.data:
        user += "\n\nRows:\n" + "\n".join(json.dumps(r, ensure_ascii=False) for r in task.data)
    schema = strict_schema(task.output_schema or {"type": "object", "properties": {"answer": {"type": ["string", "null"]}}})
    start = time.monotonic()
    try:
        reply = await model.ask(step="baseline", model=HAIKU, system=SYSTEM.format(today=(today or dt.date.today()).isoformat()), user=user,
                                schema=schema, max_tokens=3000, effort="low")
        data, cost, error, status = reply.data, reply.cost, None, "completed"
    except ModelError as exc:
        data, cost, error, status = None, exc.cost, str(exc), "failed"
    fields = {p: FieldOut(v, None, [], "none") for p, v in flatten(data or {}).items()}
    record = RunRecord("baseline", "none", task.id, status, data, "", fields, cost, time.monotonic() - start, None, error)
    return store.save(record, {"data": data})
