from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from json import JSONDecodeError
from pathlib import Path
from typing import Any


@dataclass
class RunRecord:
    run_id: str
    name: str
    mode: str
    model: str
    max_steps: int
    task_source: str
    task_text: str
    created_at: str
    updated_at: str
    status: str
    events: list[dict[str, Any]] = field(default_factory=list)
    result: str | None = None
    error: str | None = None
    trajectory_file: str | None = None
    system_info: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RunStorage:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.runs_dir = base_dir / "data" / "runs"
        self.trajectories_dir = base_dir / "data" / "trajectories"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.trajectories_dir.mkdir(parents=True, exist_ok=True)

    def save_run(self, record: RunRecord) -> None:
        path = self.runs_dir / f"{record.run_id}.json"
        tmp_path = path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(record.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_path.replace(path)

    def load_run(self, run_id: str) -> RunRecord:
        path = self.runs_dir / f"{run_id}.json"
        last_error: Exception | None = None
        for _ in range(5):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return RunRecord(**data)
            except JSONDecodeError as exc:
                last_error = exc
                time.sleep(0.05)
        raise last_error if last_error else RuntimeError(f"Could not load run file: {path}")

    def list_runs(self, *, category: str = "all", limit: int | None = None) -> list[RunRecord]:
        records = []
        for path in sorted(self.runs_dir.glob("*.json"), reverse=True):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                record = RunRecord(**data)
            except (JSONDecodeError, TypeError, KeyError):
                continue
            if not self._match_category(record.name, category):
                continue
            records.append(record)
            if limit is not None and len(records) >= limit:
                break
        return records

    def list_trajectories(self, *, category: str = "all", limit: int | None = None) -> list[dict[str, Any]]:
        items = []
        for path in sorted(self.trajectories_dir.glob("*.json"), reverse=True):
            if path.name.startswith("."):
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            task_name = data["task_name"]
            if not self._match_category(task_name, category):
                continue
            items.append(
                {
                    "run_id": data["run_id"],
                    "task_name": task_name,
                    "mode": data["mode"],
                    "trace_id": data["trace_id"],
                    "started_at": data["started_at"],
                    "completed_at": data.get("completed_at"),
                    "result": data.get("result"),
                    "span_count": len(data.get("spans", [])),
                    "status": "failed" if not data.get("result") else "completed",
                    "path": str(path),
                }
            )
            if limit is not None and len(items) >= limit:
                break
        return items

    def list_trajectory_files(self) -> list[Path]:
        return [path for path in sorted(self.trajectories_dir.glob("*.json")) if not path.name.startswith(".")]

    def read_trajectory(self, run_id: str) -> dict[str, Any]:
        path = self.trajectories_dir / f"{run_id}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _match_category(name: str, category: str) -> bool:
        is_dataset = name.startswith("dataset-")
        if category == "dataset":
            return is_dataset
        if category == "manual":
            return not is_dataset
        return True
