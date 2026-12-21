"""In-memory ring-buffer activity log behind the webapp's Logging page (``/api/logs``).

``ActivityLogHandler`` mirrors Python ``logging`` records into the buffer, so the page
shows the backend's real log output, not just entries added by hand.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import threading
import time
from collections import deque
from typing import Any
from uuid import uuid4

_LEVEL_ORDER = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "ERROR": 3, "CRITICAL": 4}


def _id_time(entry_id: str) -> float:
    """Entry ids look like '<unix seconds>.<micros>.<rand>'; return the full timestamp."""
    sec, _, rest = entry_id.partition(".")
    micros = rest.partition(".")[0]
    return float(f"{sec}.{micros or 0}")


class ActivityLog:
    """Thread-safe ring buffer of structured log entries."""

    def __init__(self, max_entries: int = 2000):
        self.max_entries = max_entries
        self._entries: deque[dict[str, Any]] = deque(maxlen=max_entries)
        self._lock = threading.Lock()
        self._last_micros = 0

    def add(self, level: str, kind: str, detail: str, meta: dict | None = None) -> str:
        with self._lock:
            # time.time() can tick as coarsely as ~15 ms on Windows, so several entries
            # may share a reading; bump by 1 us so ids stay strictly increasing and
            # after_id tailing never drops entries.
            micros = max(int(time.time() * 1e6), self._last_micros + 1)
            self._last_micros = micros
            sec, frac = divmod(micros, 1_000_000)
            entry_id = f"{sec}.{frac:06d}.{uuid4().hex[:6]}"
            entry = {
                "id": entry_id,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(sec)) + f".{frac:06d}Z",
                "level": level.upper(),
                "kind": kind,
                "detail": detail,
                "meta": meta or {},
            }
            self._entries.append(entry)
        return entry_id

    def info(self, kind: str, detail: str, **meta: Any) -> str:
        return self.add("INFO", kind, detail, meta)

    def warn(self, kind: str, detail: str, **meta: Any) -> str:
        return self.add("WARNING", kind, detail, meta)

    def error(self, kind: str, detail: str, **meta: Any) -> str:
        return self.add("ERROR", kind, detail, meta)

    def _filtered(
        self, level: str | None, kind: str | None, search: str | None, after_id: str | None
    ) -> list[dict[str, Any]]:
        with self._lock:
            entries = list(self._entries)
        if after_id:
            try:
                after = _id_time(after_id)
                entries = [e for e in entries if _id_time(e["id"]) > after]
            except ValueError:
                pass
        if level:
            min_lvl = _LEVEL_ORDER.get(level.upper(), 1)
            entries = [e for e in entries if _LEVEL_ORDER.get(e["level"], 1) >= min_lvl]
        if kind:
            entries = [e for e in entries if e["kind"] == kind]
        if search:
            q = search.lower()
            entries = [e for e in entries if q in e["detail"].lower() or q in json.dumps(e["meta"]).lower()]
        return entries

    def query(
        self,
        limit: int = 50,
        offset: int = 0,
        level: str | None = None,
        kind: str | None = None,
        search: str | None = None,
        sort: str = "desc",
        after_id: str | None = None,
    ) -> dict[str, Any]:
        entries = self._filtered(level, kind, search, after_id)
        entries.sort(key=lambda e: _id_time(e["id"]), reverse=(sort == "desc"))
        return {
            "entries": entries[offset : offset + limit],
            "total": len(entries),
            "limit": limit,
            "offset": offset,
            "max_entries": self.max_entries,
            "sort": sort,
        }

    def stats(self) -> dict[str, Any]:
        levels: dict[str, int] = {}
        kinds: dict[str, int] = {}
        with self._lock:
            entries = list(self._entries)
        for e in entries:
            levels[e["level"]] = levels.get(e["level"], 0) + 1
            kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
        return {"total": len(entries), "max_entries": self.max_entries, "levels": levels, "kinds": kinds}

    def export(self, format: str = "json", **filters: Any) -> str:
        entries = self.query(limit=self.max_entries, sort="asc", **filters)["entries"]
        if format == "csv":
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(["id", "timestamp", "level", "kind", "detail", "meta"])
            for e in entries:
                w.writerow([e["id"], e["timestamp"], e["level"], e["kind"], e["detail"], json.dumps(e["meta"])])
            return buf.getvalue()
        return json.dumps(entries, indent=2)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


class ActivityLogHandler(logging.Handler):
    """Copies logging records into an ActivityLog; ``kind`` is the logger's last name segment."""

    def __init__(self, log: ActivityLog, level: int = logging.INFO):
        super().__init__(level)
        self.log = log

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = "WARNING" if record.levelname == "WARN" else record.levelname
            if level == "CRITICAL":
                level = "ERROR"
            kind = record.name.rsplit(".", 1)[-1] or "root"
            meta: dict[str, Any] = {"logger": record.name}
            if record.exc_info:
                meta["exception"] = logging.Formatter().formatException(record.exc_info)
            self.log.add(level, kind, record.getMessage(), meta)
        except Exception:  # never let logging break the app
            self.handleError(record)


activity_log = ActivityLog()
