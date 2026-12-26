"""Requests this backend actually received (GET /api/v1/request-log).

The installer smoke test (scripts/cua-smoke.py) reads ``count`` before and after it clicks
through the installed app, to prove that the pages' own requests arrive here. The top bar's
health poll is left out: it runs on every page and would hide a page whose data never loads.
"""

import time
from collections import deque
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOG_PATH = "/api/v1/request-log"
NOT_LOGGED = {LOG_PATH, "/api/v1/health"}


class RequestLog:
    """Running total and the most recent 200 requests."""

    def __init__(self) -> None:
        self.count = 0
        self.entries: deque[dict[str, Any]] = deque(maxlen=200)

    def add(self, entry: dict[str, Any]) -> None:
        self.count += 1
        self.entries.append(entry)

    def snapshot(self) -> dict[str, Any]:
        return {"count": self.count, "requests": list(self.entries)}


class RequestLogMiddleware:
    """Plain ASGI, so streaming responses pass through untouched."""

    def __init__(self, app: ASGIApp, log: RequestLog) -> None:
        self.app = app
        self.log = log

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in NOT_LOGGED:
            await self.app(scope, receive, send)
            return
        entry: dict[str, Any] = {
            "ts": time.time(),
            "method": scope["method"],
            "path": scope["path"],
            "origin": dict(scope.get("headers", [])).get(b"origin", b"").decode("latin-1"),
            "status": -1,
        }

        async def _send(message: Message) -> None:
            if message["type"] == "http.response.start":
                entry["status"] = message["status"]
            await send(message)

        self.log.add(entry)
        await self.app(scope, receive, _send)
