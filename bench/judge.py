"""Model judge for text answers the rules cannot settle. It sees the question, the known answer and the value,
never which system wrote it. Verdicts are cached so reruns cost nothing and stay stable."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import pathlib

from linkup_agent.config import SONNET, load_env
from linkup_agent.llm import AnthropicModel

SYSTEM = """You check whether one field of a research answer matches the known correct value for that field.
You judge one field only: the question is context, and the value does not need to answer the whole question.
Say "same" when they refer to the same thing, even if worded differently (for example "CRO" and "Chief Revenue Officer",
or "ESO" and "ESO Solutions, Inc."). Say not the same when they name different people, organisations, places, numbers
or dates, or when the answer is vaguer than the known answer in a way that matters."""
SCHEMA = {"type": "object", "properties": {"same": {"type": "boolean"}, "why": {"type": "string"}}, "required": ["same", "why"], "additionalProperties": False}


class Judge:
    def __init__(self, cache: str | pathlib.Path = "results/judge_cache.jsonl", model=None, model_name: str = SONNET) -> None:
        self.cache_path = pathlib.Path(cache)
        self.cache: dict[str, dict] = {}
        if self.cache_path.is_file():
            for line in self.cache_path.read_text().splitlines():
                if line.strip():
                    row = json.loads(line)
                    self.cache[row["key"]] = row
        self.model = model
        self.model_name = model_name
        self.cost = 0.0

    @staticmethod
    def key(question, gold, value) -> str:
        return hashlib.sha256(json.dumps([question, gold, value], sort_keys=True, default=str).encode()).hexdigest()[:24]

    def same(self, question, gold, value) -> bool:
        k = self.key(question, gold, value)
        if k in self.cache:
            return self.cache[k]["same"]
        if self.model is None:
            load_env()
            self.model = AnthropicModel(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        user = f"Question: {question}\nKnown correct answer: {json.dumps(gold, default=str)}\nAnswer to check: {json.dumps(value, default=str)}"
        reply = asyncio.run(self.model.ask(step="judge", model=self.model_name, system=SYSTEM, user=user, schema=SCHEMA, max_tokens=1000, effort="low"))
        self.cost += reply.cost
        row = {"key": k, "question": question, "gold": gold, "value": value, "same": bool(reply.data.get("same")), "why": reply.data.get("why", "")}
        self.cache[k] = row
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with self.cache_path.open("a") as f:
            f.write(json.dumps(row, default=str, ensure_ascii=False) + "\n")
        return row["same"]
