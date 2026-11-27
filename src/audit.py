"""Audit trail for Gap Scout.

Every tool call and lifecycle event is appended as one JSON line to
traces/audit-<timestamp>.jsonl, written as the run happens so a human can
follow a live run with `tail -f`. Secrets are never logged: callers pass
already-redacted argument summaries (URLs and counts, not keys).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AuditLogger:
    def __init__(self, traces_dir: Path):
        traces_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.path = traces_dir / f"audit-{stamp}.jsonl"
        self._fh = self.path.open("a", encoding="utf-8")

    def log(self, event: str, tool: str = "", args: dict | None = None,
            status: str = "", detail: str = "") -> None:
        record = {
            "ts": _utc_now(),
            "event": event,
            "tool": tool,
            "args": args or {},
            "status": status,
            "detail": detail,
        }
        self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._fh.flush()

    def tool_call(self, tool: str, args: dict) -> None:
        self.log("tool_call", tool=tool, args=args)

    def tool_result(self, tool: str, status: str, detail: str = "") -> None:
        self.log("tool_result", tool=tool, status=status, detail=detail)

    def close(self) -> None:
        self._fh.close()
