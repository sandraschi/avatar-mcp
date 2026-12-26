# Build log

Problems met while building the installer and the `.mcpb`, and their fixes. Newest first.
Pitfall numbers refer to `mcp-central-docs/standards/TAURI_PRODUCTION_PITFALLS.md`.

## 0.5.0 - 2026-12-26

Commands: `native\build.ps1` and `scripts\mcpb-pack.ps1`.

Found by the audit before the build, and fixed:

| Problem | Fix |
|---|---|
| Installed app used the dev backend port 10793 and killed whatever owned it | Own port 11330; only `avatar-mcp-backend.exe` is ended, by name |
| A leftover flat backend exe was preferred over the bundled one (#19) | `resources/` is tried first |
| The spec dropped files by substring: `scipy` also removed numpy's `libscipy_openblas` DLL, `PIL` removed Pillow (#16) | Compare the top-level folder with a set; Pillow stays |
| Backend output went into pipes, start errors only to stderr | Log files under `%LOCALAPPDATA%\com.sandraschi.avatar-mcp\logs` |
| Only the parent of the onefile process pair was ended on exit | `taskkill /T` on the process tree |
| `run_server.py` ignored the port setting and had no guard for missing stdio (BUG-108) | Uses `MCP_PORT`; opens the null device |
| Pages called `/api/...` on their own origin, which has no backend in the installed app | `VITE_API_BASE` is set at build time and checked in the output |
| No check of the frozen backend | `scripts/smoke_frozen_backend.py`: HTTP, a tool call and an MCP stdio handshake |

Met during the build:

| Problem | Fix |
|---|---|
| `tsc`: `Property 'env' does not exist on type 'ImportMeta'` | Added `src/vite-env.d.ts` |
| `.mcpb` pack: pollution check failed on two backup files in `mcpb/` | Moved the tracked one to `docs/legacy/` |
| Package import wrote log lines to stdout, which breaks MCP over stdio | Log to stderr; covered by a test |
| First installer test failed (12 of 13): the log showed `Tool avatar_pipeline failed` | `/api/v1/tools/execute` passes the arguments as `params`; covered by a test |
| The test's backend check passed on the word "CONNECTED" of a false Unity label, while the badge said "Connecting..." | OSC sender really started, status made honest; the test accepts only the badge text and reads the screenshot at double size |
| The test found only 15 or 16 of 21 pages, on a busy PC | The page body scrolled instead of the sidebar (fixed); the test waits 1 s per scroll step and requires the lower pages |

Warnings that can be ignored: `Hidden import "tzdata" not found`, `authlib.jose module is deprecated`.
