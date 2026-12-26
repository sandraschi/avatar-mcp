# Installation

## Windows app (recommended)

1. Download `avatar-mcp-0.5.0-setup.exe` from
   [Releases](https://github.com/sandraschi/avatar-mcp/releases/latest).
2. Run it. The installer is unsigned, so Windows SmartScreen may say "Windows protected your PC": choose
   **More info**, then **Run anyway**. It installs for your user only and needs no administrator rights.
3. Start **Avatar MCP** from the Start menu. The first start takes some seconds; the badge at the top right
   changes from "Connecting..." to "Backend online".

Nothing else is needed: Python is included. The app uses port 11330 on this PC only (127.0.0.1).

**Your avatars**: put `.vrm` files in `%USERPROFILE%\.avatarmcp\models`, or drop one onto the Avatar page. Without
any, the page loads a sample avatar from the internet.

**Chat** needs a model running on your PC in [Ollama](https://ollama.com) or [LM Studio](https://lmstudio.ai).

## Claude Desktop extension

1. Install [uv](https://docs.astral.sh/uv/) (`winget install astral-sh.uv`).
2. Download `avatar-mcp-0.5.0.mcpb` from the same page and open it with Claude Desktop
   (Settings > Extensions).
3. The first start downloads the Python packages, so give it a minute.

## From source

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

> **Why not `pip install`?** MCP servers bundle webapps, configs, project scaffolding, and tooling that a flat Python package can't deliver. PyPI offers no safety advantage: it doesn't audit packages either. avatar-mcp is not published there.

---

## Troubleshooting

| Issue | Fix |
|---|---|
| Badge shows "Backend offline" | Click **Restart backend** next to it. If that does not help, see the logs below |
| The window stays white or does not open | Install the [WebView2 runtime](https://developer.microsoft.com/microsoft-edge/webview2/) (part of Windows 11) |
| Where are the logs? | `%LOCALAPPDATA%\com.sandraschi.avatar-mcp\logs` (app) and `%LOCALAPPDATA%\avatar-mcp\logs` (server) |
| `just` not found (source install) | `winget install Casey.Just`, `scoop install just`, or `brew install just` |
| Port conflict (source install) | Run `just kill-all` to clear fleet ports (10700-11000) |
| Dependencies out of sync (source install) | `uv sync --all-extras` |
| Something else | [Open a GitHub issue](https://github.com/sandraschi/avatar-mcp/issues) |

---

*See the main [README](README.md) for feature overview and documentation.*
