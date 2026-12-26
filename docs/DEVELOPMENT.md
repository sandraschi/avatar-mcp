# Development

Working on avatar-mcp from source. To just use it, take the installer or the `.mcpb` bundle: see [INSTALL.md](../INSTALL.md).

## Quick Start

```powershell
git clone https://github.com/sandraschi/avatar-mcp
cd avatar-mcp
just
```

This opens an interactive dashboard showing all available commands. Run `just bootstrap` to install dependencies, then `just serve` or `just dev` to start.

If you do not have `just`: `winget install Casey.Just` (Windows), `scoop install just`, `brew install just`
(macOS), `sudo apt install just` (Debian/Ubuntu) or `cargo install just`.

### Manual Setup

Prerequisites: Python 3.12+ and [uv](https://docs.astral.sh/uv/). [VRChat](https://vrchat.com/) is optional, for
the VRChat OSC integration.

```powershell
git clone https://github.com/sandraschi/avatar-mcp
cd avatar-mcp
uv sync --all-extras

# MCP over stdio (Claude Desktop, Cursor, Windsurf and other MCP clients)
uv run python -m avatarmcp --stdio

# Backend for the web dashboard
uv run python -m uvicorn avatarmcp.http_server:app --host 127.0.0.1 --port 10793
```

The package is **not on PyPI** (checked 2026-12-26), so `pip install avatarmcp` and `uvx avatarmcp` do not work.

### MCP clients, running from source

Add to `claude_desktop_config.json`, or the same block to another client's MCP settings:

```json
"mcpServers": {
  "avatarmcp": {
    "command": "uv",
    "args": ["--directory", "D:/Dev/repos/avatar-mcp", "run", "python", "-m", "avatarmcp", "--stdio"]
  }
}
```

### Web dashboard (web_sota)

React dashboard (Vite, port 10792) with API proxy to the backend (10793). `web_sota\start.ps1` starts both. By hand:

```powershell
cd web_sota
npm install
npm run dev
```

Requires `framer-motion` and a valid `APPS_CATALOG` export from `src/common/apps-catalog.ts`. See [CHANGELOG](../CHANGELOG.md) for recent web UI fixes.

## Packaging & Distribution

| Command | Result |
|---|---|
| `just mcpb-pack` | `dist\avatarmcp-v<version>.mcpb`, the Claude Desktop bundle (`@anthropic-ai/mcpb`) |
| `just build-native` | `dist\avatar-mcp-<version>-setup.exe`, the Windows app (web pages, frozen backend, Tauri, NSIS) |
| `just cua-nsis-test` | installs that setup.exe, clicks through every page on screen, uninstalls it |

The installed app uses its own backend port, 11330, so it can run next to the development stack. The version is
in `pyproject.toml`, `mcpb/pyproject.toml`, `mcpb/manifest.json`, `src/avatarmcp/__init__.py`,
`native/Cargo.toml` and `native/tauri.conf.json`. Build problems and fixes: [BUILD_LOG.md](../BUILD_LOG.md).

## Development

### Setup

```powershell
uv sync --all-extras --dev
uv run pre-commit install
```

### Testing

```bash

# Install dev dependencies
uv sync --dev

# Run all tests
uv run pytest tests/ -v

# Run specific test suites
uv run pytest tests/test_portmanteau_tools.py -v
uv run pytest tests/test_server.py -v
uv run pytest tests/test_animation.py -v
```

The test suite includes:
- **Portmanteau tool tests** (14 tests): Covers all 16 portmanteau tools - system_monitor (init/shutdown/status), avatar_manager (load/list/set_active/unload/errors), animation_manager (play/stop/no-active), chat_manager (full lifecycle), artifact_manager (scan), tool registration.
- **Server tests** (5 tests): AvatarMCPServer lifecycle, tool instantiation, OSC helper, VRMManager integration.
- **Animation tests** (6 tests): AnimationKeyframe, AnimationClip, AnimationController (play, update, blend, stop).
- **VRM loader tests** (6 tests): File I/O, metadata extraction, bone loading, error handling.
- **API tests** (2 tests): FastAPI TestClient health, model listing.
- **Integration tests** (3 tests): Server start/stop, VRM scanning, OSC communication.

**Status**: 122 tests passing (2026-12-26). Legacy tests rewritten for current architecture.

### Code Style

```bash

# Lint Python (Ruff)
uv run ruff check .

# Lint frontend (Biome)
uv run --directory web_sota npx @biomejs/biome check .

# Fix both
uv run ruff check . --fix && uv run ruff format .
uv run --directory web_sota npx @biomejs/biome check --apply .
```

### Code Style

```bash

# Format code


black .

# Sort imports
isort .






# Check code style
flake8





```

##  Webapp Dashboard

This MCP server includes a free, premium web interface for monitoring and control.
By default, the web dashboard runs on port **10792**.
*(Assigned ports: **10792** (Web dashboard frontend), **10793** (Web dashboard backend (API)))*

To start the webapp:
1. Navigate to the `webapp` (or `web`, `frontend`) directory.
2. Run `start.bat` (Windows) or `./start.ps1` (PowerShell).
3. Open `http://localhost:10792` in your browser.
