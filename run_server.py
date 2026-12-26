"""PyInstaller entry point for avatar-mcp-backend.exe.

Serves the web API over HTTP (what the installed app starts). With MCP_TRANSPORT=stdio
it is an MCP stdio server instead. The HTTP port comes from PORT or MCP_PORT.
"""

# Imported early: PyInstaller misses these lazily loaded stdlib modules.
import _datetime  # noqa: F401
import _strptime  # noqa: F401
import os
import sys

# A windowed exe started without stdio handles has no stdout/stderr, and uvicorn then
# exits before it listens (BUG-108).
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

os.environ.setdefault("MCP_TRANSPORT", "http")

from avatarmcp.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
