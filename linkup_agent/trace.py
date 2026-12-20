"""One JSON Lines file per run, plus raw responses. Request headers are never recorded, so keys never reach disk."""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import time


def _default(value):
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return f"<{type(value).__name__}>"  # never serialise arbitrary objects: they may hold keys


class Trace:
    def __init__(self, run_dir: pathlib.Path, secrets: list[str] | None = None) -> None:
        self.secrets = [s for s in (secrets or []) if s and len(s) >= 8]
        self.dir = run_dir
        (self.dir / "raw").mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "trace.jsonl"
        self.start = time.monotonic()
        self.count = 0

    def event(self, type: str, **fields) -> None:
        record = {"t": round(time.monotonic() - self.start, 3), "type": type, **fields}
        with self.path.open("a") as f:
            f.write(self._redact(json.dumps(record, default=_default, ensure_ascii=False)) + "\n")

    def _redact(self, text: str) -> str:
        for secret in self.secrets:
            text = text.replace(secret, "[redacted]")
        return text

    def raw(self, name: str, data) -> str:
        """Save a raw response and return its path relative to the run folder."""
        self.count += 1
        rel = f"raw/{self.count:03d}-{name}.json"
        (self.dir / rel).write_text(self._redact(json.dumps(data, default=_default, ensure_ascii=False, indent=1)))
        return rel
