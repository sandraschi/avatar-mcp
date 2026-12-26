#!/usr/bin/env python3
"""
Modernized SOTA HTTP server for avatar-mcp webapp.
Integrates directly with AvatarMCPServer for live state and control.
"""

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

# Internal imports
from avatarmcp import __version__, web_routes
from avatarmcp.activity_log import ActivityLogHandler, activity_log
from avatarmcp.request_log import LOG_PATH, RequestLog, RequestLogMiddleware
from avatarmcp.server import AvatarMCPServer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Mirror backend logs (INFO and up) into the buffer the webapp's Logging page reads.
if not any(isinstance(h, ActivityLogHandler) for h in logging.getLogger().handlers):
    logging.getLogger().addHandler(ActivityLogHandler(activity_log))

# Global server state
mcp_srv: AvatarMCPServer | None = None

# In-memory LLM settings (Ollama model selection for webapp/chat)
_llm_settings: dict[str, Any] = {"provider": "ollama", "model": ""}
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for the FastAPI application."""
    global mcp_srv
    logger.info("Initializing AvatarMCPServer bridge...")

    # Initialize the main server logic
    # We enable OSC by default as this is the primary interactive hub
    mcp_srv = AvatarMCPServer(enable_osc=True)

    # We don't call mcp_srv.mcp.run() because that's for stdio/sse blocking.
    # Instead we call the internal start() which sets up managers.
    await mcp_srv.start()

    if hasattr(mcp_srv, "_register_tools"):
        mcp_srv._register_tools()

    logger.info("AvatarMCPServer bridge ACTIVE")
    yield

    # Shutdown
    if mcp_srv:
        logger.info("Shutting down AvatarMCPServer bridge...")
        await mcp_srv.stop()


app = FastAPI(
    title="AvatarMCP SOTA API",
    description="State-of-the-Art HTTP Orchestration for VRM Avatars",
    version=__version__,
    lifespan=lifespan,
)

# Endpoints for the web pages (tool calls, emotion/animation/audio state, visualizer, logs, chat).
web_routes.get_server = lambda: mcp_srv
web_routes.llm_settings = _llm_settings
app.include_router(web_routes.router)

request_log = RequestLog()
app.add_middleware(RequestLogMiddleware, log=request_log)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:10792",
        "http://127.0.0.1:10792",
        "http://localhost:10793",
        "http://127.0.0.1:10793",
        "http://tauri.localhost",
        "https://tauri.localhost",
        "tauri://localhost",
    ],
    allow_origin_regex=r"https?://(?:[a-zA-Z0-9-]+\.ts\.net|.*?\.tail-[a-f0-9]+\.ts\.net|tauri\.localhost|localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|100\.\d{1,3}\.\d{1,3}\.\d{1,3})(?::\d+)?$|^tauri://localhost$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class ToolExecutionRequest(BaseModel):
    tool_name: str
    arguments: dict[str, Any]


class ThumbnailRequest(BaseModel):
    icon_path: str


class LaunchRequest(BaseModel):
    repo_path: str
    port: int
    app_id: str


class LLMSettingsUpdate(BaseModel):
    model: str = ""


# ---------------------------------------------------------------------------
# Ollama / LLM discovery (for Settings page model selector)
# ---------------------------------------------------------------------------


async def _ollama_get(path: str) -> dict[str, Any] | None:
    """GET from Ollama API; returns None on failure."""
    try:
        import httpx

        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{OLLAMA_BASE_URL.rstrip('/')}{path}")
            if r.status_code == 200:
                return r.json()
    except Exception as e:
        logger.debug("Ollama request failed: %s", e)
    return None


@app.get("/api/v1/settings/ollama/status")
async def ollama_status():
    """Check if Ollama is reachable (for Settings page)."""
    data = await _ollama_get("/api/version")
    return {
        "connected": data is not None,
        "base_url": OLLAMA_BASE_URL,
    }


@app.get("/api/v1/settings/ollama/models")
async def ollama_models():
    """List models discovered from Ollama (for Settings page dropdown)."""
    data = await _ollama_get("/api/tags")
    if data is None:
        return {"models": [], "error": "Ollama unreachable"}
    raw = data.get("models") or []
    models = [
        {"name": m.get("name") or m.get("model", ""), "size": m.get("size"), "modified_at": m.get("modified_at")}
        for m in raw
    ]
    return {"models": models}


@app.get("/api/v1/settings/llm")
async def get_llm_settings():
    """Current LLM provider and selected model (for chat/settings)."""
    return {"provider": _llm_settings.get("provider", "ollama"), "model": _llm_settings.get("model", "")}


@app.put("/api/v1/settings/llm")
async def update_llm_settings(body: LLMSettingsUpdate):
    """Set selected Ollama model (persists in process memory)."""
    _llm_settings["model"] = body.model or ""
    return {"provider": "ollama", "model": _llm_settings["model"]}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/metrics")
async def metrics():
    """Prometheus text exposition (fleet unified monitoring contract).

    Same default registry as the :10790 metrics listener, so both endpoints
    serve identical series. Non-fatal: returns 503 only if exposition fails.
    """
    try:
        from avatarmcp.fleet_tool_metrics import prometheus_metrics_body_and_type

        body, content_type = prometheus_metrics_body_and_type()
        return Response(content=body, media_type=content_type)
    except Exception as exc:
        logger.exception("metrics exposition failed")
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/api/v1/health")
async def health():
    """Server health check with system telemetry."""
    return {
        "status": "ok",
        "server": "avatarmcp-http-sota",
        "version": __version__,
        "uptime": time.time() - (mcp_srv.start_time if mcp_srv else time.time()),
        "bridge_active": mcp_srv is not None,
    }


@app.get(LOG_PATH, include_in_schema=False)
async def get_request_log():
    """Requests that reached this backend (proof for the installer smoke test)."""
    return request_log.snapshot()


@app.get("/api/v1/diagnostics")
async def diagnostics():
    """Tool list and host load, measured now (the installer smoke test reads this)."""
    import psutil

    return {
        "success": mcp_srv is not None,
        "server": "avatarmcp",
        "version": __version__,
        "tools": [t["name"] for t in await list_tools()],
        "system": {
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "memory_percent": psutil.virtual_memory().percent,
        },
    }


def _system_load_pct() -> float | None:
    """Return CPU load 0-100 if psutil available, else None."""
    try:
        import psutil

        return round(psutil.cpu_percent(interval=0.1) or 0, 1)
    except ImportError:
        return None


@app.get("/api/v1/status")
async def get_status():
    """Live status summary from the AvatarMCPServer."""
    if not mcp_srv:
        return {"error": "Server not initialized"}

    active_count = len(mcp_srv.loaded_models)
    payload = {
        "active_avatars": active_count,
        "unity_engine": "connected" if mcp_srv.osc_manager.enabled else "not_connected",
        "vrchat_bridge": "active" if mcp_srv.osc_manager.initialized else "idle",
        "osc_pipeline": "streaming" if mcp_srv.osc_manager.enabled else "idle",
        "active_model_id": mcp_srv.active_model_id,
        "models": [
            {"id": mid, "name": getattr(model, "metadata", {}).get("name") or getattr(model, "model_id", mid)}
            for mid, model in mcp_srv.loaded_models.items()
        ],
    }
    load = _system_load_pct()
    if load is not None:
        payload["system_load_pct"] = load
    return payload


@app.get("/api/v1/tools")
async def list_tools():
    """Introspect and return all available MCP tools (FastMCP 3.x list_tools API)."""
    if not mcp_srv:
        return []

    try:
        raw = mcp_srv.mcp.list_tools()
        tools_list = await raw if asyncio.iscoroutine(raw) else raw
        return [
            {
                "name": getattr(t, "name", ""),
                "description": getattr(t, "description", ""),
                "parameters": getattr(t, "parameters", {}),
            }
            for t in (tools_list or [])
        ]
    except (AttributeError, TypeError):
        tools = []
        tm = getattr(mcp_srv.mcp, "_tool_manager", None)
        if tm and hasattr(tm, "_tools"):
            for name, tool in tm._tools.items():
                tools.append(
                    {
                        "name": name,
                        "description": getattr(tool, "description", ""),
                        "parameters": getattr(tool, "parameters", {}),
                    }
                )
        return tools


@app.post("/api/v1/tools/execute")
async def execute_tool(req: ToolExecutionRequest):
    """Direct execution of MCP tools via HTTP."""
    if not mcp_srv:
        raise HTTPException(status_code=503, detail="Server not initialized")

    try:
        mcp = mcp_srv.mcp
        raw = mcp.call_tool(req.tool_name, req.arguments)
        result = await raw if asyncio.iscoroutine(raw) else raw
        # Normalize for JSON: extract content from result object or use as-is
        if hasattr(result, "content"):
            out = result.content
        elif hasattr(result, "data"):
            out = result.data
        else:
            out = result
        if isinstance(out, list) and out and hasattr(out[0], "text"):
            out = [getattr(c, "text", str(c)) for c in out]
        elif isinstance(out, list) and len(out) == 1:
            out = out[0].text if hasattr(out[0], "text") else out[0]
        return {"status": "success", "result": out}
    except Exception as e:
        logger.exception("Tool %s failed", req.tool_name)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/fleet/launch")
async def launch_fleet_app(request: LaunchRequest):
    """
    Standardized endpoint to launch other apps in the fleet.
    Used for seamless navigation between MCP applications.
    """
    import os
    import subprocess

    repo_path = request.repo_path
    if not os.path.exists(repo_path):
        return {"error": f"Path not found: {repo_path}"}

    # Security check: only allow paths in D:/Dev/repos
    if not repo_path.replace("\\", "/").startswith("D:/Dev/repos"):
        return {"error": "Unauthorized path"}

    try:
        # Launch using the localized start.ps1 if it exists
        start_script = os.path.join(repo_path, "start.ps1")
        if not os.path.exists(start_script):
            # Try web_sota/start.ps1
            start_script = os.path.join(repo_path, "web_sota", "start.ps1")

        if os.path.exists(start_script):
            subprocess.Popen(["powershell", "-File", start_script], cwd=repo_path)
            return {"status": "launching", "app": request.app_id}
        else:
            return {"error": f"No start.ps1 found in {repo_path}"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/v1/intelligence/loops")
async def get_agent_loops():
    """Loop designs for the webapp Loops page.

    These are tool chains written down as plans. Nothing runs them yet, so every
    entry is ``planned`` and ``runnable`` is false.
    """
    return {
        "runnable": False,
        "loops": [
            {
                "id": "perception_loop",
                "name": "Perception-Action Loop",
                "description": "Analyze situational context and adapt behavior.",
                "tools": ["behavior_manager.analyze", "behavior_manager.adapt"],
                "status": "planned",
            },
            {
                "id": "emotion_sync",
                "name": "Emotional Resonance",
                "description": "Sync avatar emotions with user sentiment.",
                "tools": ["emotion_manager.state_machine", "audio_manager.singing_synthesize"],
                "status": "planned",
            },
            {
                "id": "robotics_bridge",
                "name": "OpenFang Telemetry",
                "description": "Bridge robotics sensor data to avatar bones.",
                "tools": ["unity_integration.control_animation", "performance_manager.monitor"],
                "status": "planned",
            },
        ],
    }


@app.get("/api/v1/intelligence/trifecta")
async def get_intelligence_trifecta():
    """Status of OpenFang, AvatarMCP and BlackFang.

    Only AvatarMCP is measured (its registered tool count). This server has no
    link to OpenFang or BlackFang, so both report ``not_connected``.
    """
    if not mcp_srv:
        return {"error": "Server not initialized"}
    tools = await list_tools()
    return {
        "openfang": {"status": "not_connected", "telemetry": None, "latency_ms": None},
        "avatarmcp_connectors": {
            "status": "online",
            "active_portmanteaus": len(tools),
            "api_proxy": "active",
        },
        "blackfang_agents": {"status": "not_connected", "connected_agents": 0, "current_loop": None},
    }


class ToolCallBody(BaseModel):
    tool: str
    arguments: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Creative pipeline (VRoid / Blender / VTube orchestration)
# ---------------------------------------------------------------------------


@app.get("/api/v1/pipeline/status")
async def pipeline_status():
    """Pipeline staging dirs and fleet integration status."""
    if not mcp_srv or not hasattr(mcp_srv, "avatar_pipeline_tool"):
        return {"success": False, "error": "Pipeline not initialized"}
    return await mcp_srv.avatar_pipeline_tool.service.run("status")


@app.get("/api/v1/pipeline/hub/callback")
async def pipeline_hub_oauth_callback(code: str = "", state: str = ""):
    """OAuth redirect target for VRoid Hub (register this URI in Hub app settings)."""
    if not mcp_srv or not hasattr(mcp_srv, "avatar_pipeline_tool"):
        raise HTTPException(status_code=503, detail="Pipeline not initialized")
    if not code:
        raise HTTPException(status_code=400, detail="Missing OAuth code")
    result = await mcp_srv.avatar_pipeline_tool.service.run(
        "hub_auth",
        auth_step="complete",
        auth_code=code,
        oauth_state=state,
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "OAuth failed"))
    return {
        "success": True,
        "message": "VRoid Hub connected. You can close this tab and return to the pipeline UI.",
        "result": result,
    }


@app.post("/api/v1/control/tool")
async def control_tool(body: ToolCallBody):
    """Fleet-compatible tool bridge (matches freecad-mcp / vroidstudio-mcp)."""
    if not mcp_srv:
        raise HTTPException(status_code=503, detail="Server not initialized")
    if body.tool == "avatar_pipeline":
        args = body.arguments or {}
        return await mcp_srv.avatar_pipeline_tool.service.run(
            args.get("operation", "status"),
            vrm_filename=args.get("vrm_filename", "anime_gal.vrm"),
            source_path=args.get("source_path", ""),
            output_name=args.get("output_name", ""),
            pick_sample=bool(args.get("pick_sample", True)),
            skip_vroid=bool(args.get("skip_vroid", False)),
            label=args.get("label", "pipeline_avatar"),
            load_into_registry=bool(args.get("load_into_registry", True)),
            mcp_server=mcp_srv,
            character_model_id=args.get("character_model_id", ""),
            auth_step=args.get("auth_step", "status"),
            auth_code=args.get("auth_code", ""),
            oauth_state=args.get("oauth_state", ""),
            access_token=args.get("access_token", ""),
            model_type_override=args.get("model_type_override", ""),
        )
    raise HTTPException(status_code=400, detail=f"Unknown tool: {body.tool}")


@app.get("/api/v1/avatars")
async def list_avatars():
    """Get list of all discovered and loaded avatars."""
    if not mcp_srv:
        return []
    return [
        {
            "id": mid,
            "name": getattr(model, "metadata", {}).get("name") or getattr(model, "model_id", mid),
            "path": getattr(model, "file_path", ""),
            "is_active": mid == mcp_srv.active_model_id,
        }
        for mid, model in mcp_srv.loaded_models.items()
    ]


_REPO_ROOT = Path(__file__).resolve().parents[2]


def _vrm_search_dirs() -> list[Path]:
    """Directories scanned for .vrm files, most specific first."""
    dirs: list[Path] = []
    manager = getattr(mcp_srv, "vrm_manager", None) if mcp_srv else None
    if manager is not None and getattr(manager, "models_dir", None):
        dirs.append(Path(manager.models_dir))
    if os.environ.get("MODELS_DIR"):
        dirs.append(Path(os.environ["MODELS_DIR"]))
    dirs.append(Path.home() / ".avatarmcp" / "models")
    dirs.extend(_REPO_ROOT / sub for sub in ("models", "examples", "test_assets"))
    seen: set[Path] = set()
    unique = []
    for d in dirs:
        r = d.expanduser().resolve()
        if r not in seen:
            seen.add(r)
            unique.append(r)
    return unique


def _is_glb(path: Path) -> bool:
    """True for binary glTF (what .vrm files are); filters out placeholders and test stubs."""
    try:
        with path.open("rb") as fh:
            return fh.read(4) == b"glTF"
    except OSError:
        return False


def _discover_vrm_files() -> dict[str, Path]:
    """Map a URL-safe id to each .vrm file on disk (first occurrence of a name wins)."""
    found: dict[str, Path] = {}

    def add(path: Path) -> None:
        if path.is_file() and path.suffix.lower() == ".vrm" and _is_glb(path):
            found.setdefault(path.stem, path.resolve())

    for d in _vrm_search_dirs():
        if d.is_dir():
            # Walk manually: rglob("*.vrm") is case-sensitive on Linux and would miss "Model.VRM".
            for root, _, names in sorted(os.walk(d)):
                for name in sorted(names):
                    if name.lower().endswith(".vrm"):
                        add(Path(root) / name)
    if mcp_srv:
        for model in getattr(mcp_srv, "loaded_models", {}).values():
            fp = getattr(model, "file_path", None)
            if fp:
                add(Path(fp))
    return found


@app.get("/api/v1/avatars/files")
async def list_avatar_files():
    """List .vrm files the web viewer can load, plus the directories that were searched."""
    files = _discover_vrm_files()
    return {
        "files": [
            {"id": vid, "name": path.stem, "size": path.stat().st_size, "url": f"/api/v1/avatars/files/{quote(vid)}"}
            for vid, path in sorted(files.items(), key=lambda kv: kv[0].lower())
        ],
        "searched": [str(d) for d in _vrm_search_dirs()],
    }


@app.get("/api/v1/avatars/files/{file_id}")
async def get_avatar_file(file_id: str):
    """Serve a discovered .vrm file. Only ids returned by the listing are served (no arbitrary paths)."""
    path = _discover_vrm_files().get(file_id)
    if path is None:
        raise HTTPException(status_code=404, detail=f"VRM '{file_id}' not found")
    return FileResponse(path, media_type="model/gltf-binary", filename=path.name)


@app.post("/api/v1/avatars/{avatar_id}/thumbnail")
async def set_avatar_thumbnail(avatar_id: str, req: ThumbnailRequest):
    """Set avatar model thumbnail from a PNG path on disk."""
    if not mcp_srv:
        raise HTTPException(status_code=503, detail="Server not initialized")
    try:
        result = await mcp_srv.vrm_manager.set_model_thumbnail(avatar_id, req.icon_path)
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Thumbnail import failed"))
        return {"status": "success", **result}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("set_avatar_thumbnail failed avatar_id=%s", avatar_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
