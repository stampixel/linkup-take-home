"""Exa spend guard.

One ledger at a fixed place (the project root, or EXA_SPEND_FILE), never inside a results folder. A missing ledger is
an error, not zero, until it is initialised with the opening balance. Every paid call first reserves its list price
under a lock, so parallel runs cannot pass the cap, and is then settled to the actual cost.
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import time
import uuid

AGENT_PRICE = {"minimal": 0.012, "low": 0.025, "medium": 0.10, "high": 0.50, "xhigh": 1.00}
SEARCH_PRICE = {"lite": 0.004, "auto": 0.007}
DEFAULT_CAP = 19.0
DEFAULT_PATH = pathlib.Path(__file__).resolve().parents[1] / "exa_spend.jsonl"
_LOCK = asyncio.Lock() if hasattr(asyncio, "Lock") else None


class SpendError(RuntimeError):
    pass


class ExaSpend:
    def __init__(self, path: str | pathlib.Path | None = None, cap: float | None = None) -> None:
        self.path = pathlib.Path(path or os.environ.get("EXA_SPEND_FILE") or DEFAULT_PATH)
        self.cap = cap if cap is not None else float(os.environ.get("EXA_SPEND_CAP", DEFAULT_CAP))
        self._lock: asyncio.Lock | None = None

    def initialise(self, opening: float, note: str = "opening balance") -> None:
        if self.path.exists():
            raise SpendError(f"{self.path} already exists")
        self._write({"kind": "opening", "cost": opening, "note": note})

    def _write(self, row: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}) + "\n")

    def total(self) -> float:
        if not self.path.exists():
            raise SpendError(f"no spend ledger at {self.path}; start one with what this account has already spent: "
                             "uv run python -c \"from bench.spend import ExaSpend; ExaSpend().initialise(0)\"")
        reserved: dict[str, float] = {}
        settled: dict[str, float] = {}
        other = 0.0
        for n, line in enumerate(self.path.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                cost = float(row["cost"])
            except (ValueError, KeyError, TypeError) as exc:
                raise SpendError(f"cannot read {self.path} line {n}; refusing to spend") from exc
            if row.get("kind") == "reserve":
                reserved[row["id"]] = cost
            elif row.get("kind") == "settle":
                settled[row["id"]] = cost
            else:
                other += cost
        return round(other + sum(settled.get(k, v) for k, v in reserved.items()), 6)

    def allow(self, price: float) -> bool:
        return self.total() + price <= self.cap + 1e-9

    async def reserve(self, price: float, task_id: str, kind: str = "agent") -> str:
        """Hold the list price before a paid call. Raises SpendError if the cap would be passed."""
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            if not self.allow(price):
                raise SpendError(f"Exa spend cap ${self.cap:.2f} would be passed: spent ${self.total():.3f}, next call ${price:.3f}")
            rid = uuid.uuid4().hex[:12]
            self._write({"kind": "reserve", "id": rid, "task": task_id, "what": kind, "cost": price})
            return rid

    def settle(self, rid: str, run_id: str | None, cost: float) -> None:
        self._write({"kind": "settle", "id": rid, "run_id": run_id, "cost": cost})

    # Kept for the index test, which records after its single call.
    def require(self, price: float) -> None:
        if not self.allow(price):
            raise SpendError(f"Exa spend cap ${self.cap:.2f} would be passed: spent ${self.total():.3f}, next call ${price:.3f}")

    def record(self, run_id: str | None, task_id: str, kind: str, cost: float) -> None:
        self._write({"kind": "charge", "run_id": run_id, "task": task_id, "what": kind, "cost": cost})
