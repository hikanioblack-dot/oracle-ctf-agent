from __future__ import annotations

import json
import secrets
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class SpanRecord:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    start_time: str
    end_time: str | None
    status: str
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class TrajectoryRecord:
    run_id: str
    task_name: str
    mode: str
    trace_id: str
    started_at: str
    completed_at: str | None = None
    result: str | None = None
    spans: list[SpanRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["spans"] = [asdict(span) for span in self.spans]
        return data


class TrajectoryRecorder:
    def __init__(self, run_id: str, task_name: str, mode: str) -> None:
        self.record = TrajectoryRecord(
            run_id=run_id,
            task_name=task_name,
            mode=mode,
            trace_id=secrets.token_hex(16),
            started_at=utc_now_iso(),
        )
        self._open_spans: dict[str, SpanRecord] = {}

    def start_span(
        self,
        name: str,
        span_kind: str,
        parent_span_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> str:
        span_id = secrets.token_hex(8)
        span = SpanRecord(
            trace_id=self.record.trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            name=name,
            start_time=utc_now_iso(),
            end_time=None,
            status="UNSET",
            attributes={
                "openinference.span.kind": span_kind,
                **(attributes or {}),
            },
        )
        self.record.spans.append(span)
        self._open_spans[span_id] = span
        return span_id

    def add_event(self, span_id: str, name: str, attributes: dict[str, Any] | None = None) -> None:
        span = self._open_spans.get(span_id) or self._find_span(span_id)
        if span is None:
            return
        span.events.append(
            {
                "name": name,
                "timestamp": utc_now_iso(),
                "attributes": attributes or {},
            }
        )

    def end_span(
        self,
        span_id: str,
        status: str = "OK",
        attributes: dict[str, Any] | None = None,
    ) -> None:
        span = self._open_spans.pop(span_id, None) or self._find_span(span_id)
        if span is None:
            return
        span.end_time = utc_now_iso()
        span.status = status
        if attributes:
            span.attributes.update(attributes)

    def finish(self, result: str | None) -> None:
        self.record.completed_at = utc_now_iso()
        self.record.result = result

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.record.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _find_span(self, span_id: str) -> SpanRecord | None:
        for span in self.record.spans:
            if span.span_id == span_id:
                return span
        return None
