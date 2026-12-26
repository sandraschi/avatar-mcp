"""Check a frozen backend exe: real answers over HTTP, then an MCP handshake over stdio.

usage: python scripts/smoke_frozen_backend.py <exe> <expected version>
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

MIN_TOOLS = 10


def stop(proc: subprocess.Popen) -> None:
    """End the whole tree: a onefile exe is a loader plus the real server."""
    subprocess.run(["taskkill.exe", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
    proc.wait(timeout=15)


def check_http(exe: str, version: str, work: Path) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, MCP_TRANSPORT="http", MCP_HOST="127.0.0.1", MCP_PORT=str(port), METRICS_PORT="0")
    base = f"http://127.0.0.1:{port}"

    def get(path: str):
        with urllib.request.urlopen(base + path, timeout=10) as res:
            return json.load(res)

    log = work / "stderr.log"
    with log.open("wb") as err:
        proc = subprocess.Popen(
            [exe], env=env, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err
        )
    try:
        deadline = time.monotonic() + 90
        while True:
            if proc.poll() is not None:
                raise SystemExit(f"backend exited with {proc.returncode}:\n{log.read_text(errors='replace')[-3000:]}")
            try:
                health = get("/api/v1/health")
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise SystemExit(f"no answer in 90 s:\n{log.read_text(errors='replace')[-3000:]}") from None
                time.sleep(0.5)
        assert health["version"] == version, f"version {health['version']}, expected {version}"
        tools = get("/api/v1/diagnostics")["tools"]
        assert len(tools) >= MIN_TOOLS, f"only {len(tools)} tools"
        assert "files" in get("/api/v1/avatars/files")
        body = json.dumps(
            {"tool_name": "system_monitor", "arguments": {"params": {"operation": "initialize"}}}
        ).encode()
        req = urllib.request.Request(
            base + "/api/v1/tools/execute", data=body, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=30) as res:
            assert json.load(res)["status"] == "success"
        print(f"HTTP OK: version={version} tools={len(tools)}, a tool call succeeded")
    finally:
        stop(proc)


def check_stdio(exe: str, work: Path) -> None:
    env = dict(os.environ, MCP_TRANSPORT="stdio", METRICS_PORT="0")
    proc = subprocess.Popen(
        [exe],
        env=env,
        cwd=work,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
    )
    timer = threading.Timer(90, stop, [proc])
    timer.start()

    def send(msg: dict) -> None:
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}) + "\n")
        proc.stdin.flush()

    def reply(want_id: int) -> dict:
        for line in proc.stdout:
            msg = json.loads(line)  # anything but JSON on stdout breaks MCP clients, so let it raise
            if msg.get("id") == want_id:
                return msg["result"]
        raise SystemExit("server closed stdout during the handshake")

    try:
        client = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "0"}}
        send({"id": 1, "method": "initialize", "params": client})
        reply(1)
        send({"method": "notifications/initialized"})
        send({"id": 2, "method": "tools/list"})
        tools = reply(2)["tools"]
        assert len(tools) >= MIN_TOOLS, f"only {len(tools)} tools over stdio"
        print(f"STDIO OK: tools={len(tools)}, stdout carried JSON only")
    finally:
        timer.cancel()
        stop(proc)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        check_http(sys.argv[1], sys.argv[2], Path(tmp))
        check_stdio(sys.argv[1], Path(tmp))
