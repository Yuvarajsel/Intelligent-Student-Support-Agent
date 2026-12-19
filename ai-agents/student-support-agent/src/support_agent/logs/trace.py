"""JSON execution traces: one file per agent turn, written to logs/.

A trace records what the agent saw and did, so a turn can be debugged (and,
in the next module, evaluated) without re-running it.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

TRACE_SCHEMA_VERSION = "1.1"


class TurnTrace:
    def __init__(self, tracer: Tracer, data: dict[str, Any]) -> None:
        self._tracer = tracer
        self.data = data

    @property
    def run_id(self) -> str:
        return str(self.data["run_id"])

    def event(self, kind: str, **fields: Any) -> None:
        self.data["events"].append({"type": kind, "at": _now(), **fields})

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def finish(self, reply: str, status: str) -> dict[str, Any]:
        self.data["final_reply"] = reply
        self.data["status"] = status
        self.data["finished_at"] = _now()
        self._tracer.write(self.data)
        return self.data


class Tracer:
    def __init__(self, log_dir: Path | None = None) -> None:
        self.log_dir = log_dir
        self.records: list[dict[str, Any]] = []

    def start(
        self,
        *,
        student_id: str,
        session_id: str,
        user_input: str,
        prompt_version: str,
        llm: dict[str, Any] | None = None,
    ) -> TurnTrace:
        data: dict[str, Any] = {
            "schema_version": TRACE_SCHEMA_VERSION,
            "run_id": uuid.uuid4().hex,
            "session_id": session_id,
            "student_id": student_id,
            "started_at": _now(),
            "prompt_version": prompt_version,
            "llm": llm or {},
            "user_input": user_input,
            "route": None,
            "events": [],
        }
        return TurnTrace(self, data)

    def write(self, data: dict[str, Any]) -> None:
        self.records.append(data)
        if self.log_dir is None:
            return
        self.log_dir.mkdir(parents=True, exist_ok=True)
        stamp = data["started_at"][:19].replace(":", "")
        path = self.log_dir / f"{stamp}_{data['run_id'][:8]}.json"
        text = json.dumps(data, indent=2, ensure_ascii=False, default=str)
        path.write_text(text, encoding="utf-8")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")
