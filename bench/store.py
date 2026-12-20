"""Results on disk: results/<system>/<effort>/<task_id>.json plus the raw output beside it. Never overwritten silently."""

from __future__ import annotations

import json
import pathlib

from .records import RunRecord


class Store:
    def __init__(self, root: str | pathlib.Path = "results") -> None:
        self.root = pathlib.Path(root)

    def path(self, system: str, effort: str, task_id: str) -> pathlib.Path:
        return self.root / system / effort / f"{task_id}.json"

    def has(self, system: str, effort: str, task_id: str) -> bool:
        return self.path(system, effort, task_id).is_file()

    def save(self, record: RunRecord, raw) -> RunRecord:
        target = self.path(record.system, record.effort, record.task_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        raw_path = target.with_suffix(".raw.json")
        raw_path.write_text(json.dumps(raw, indent=1, ensure_ascii=False, default=str))
        record.raw_path = str(raw_path)
        target.write_text(json.dumps(record.to_dict(), indent=1, ensure_ascii=False, default=str))
        return record

    def load(self, system: str, effort: str, task_id: str) -> RunRecord:
        return RunRecord.from_dict(json.loads(self.path(system, effort, task_id).read_text()))

    def load_all(self, system: str | None = None) -> list[RunRecord]:
        pattern = f"{system or '*'}/*/*.json"
        files = [p for p in sorted(self.root.glob(pattern)) if not p.name.endswith(".raw.json") and not p.name.endswith(".events.json")]
        return [RunRecord.from_dict(json.loads(p.read_text())) for p in files]
