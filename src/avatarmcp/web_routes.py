"""HTTP endpoints the web UI pages call, mounted by ``http_server``.

- ``POST /api/v1/call``: run an MCP tool for a page, after updating the shared web state
- Emotion, Animation, Audio: state the pages poll and change
- ``GET /api/v1/avatar/live``: everything the browser Avatar page renders
- Visualizer: live bones/blend shapes as reported by the Avatar page
- ``/api/logs``: the Logging page (fed by the backend's Python logging)
- ``/api/llm/providers`` and ``/api/ai/chat``: Settings model picker and AI Command chat
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query
from fastapi.responses import JSONResponse, Response

from .activity_log import activity_log
from .web_state import CLIPS, web_state

logger = logging.getLogger(__name__)
router = APIRouter()

# Set by http_server: returns the running AvatarMCPServer (or None) and the shared LLM settings.
get_server: Callable[[], Any] = lambda: None  # noqa: E731
llm_settings: dict[str, Any] = {}

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
LMSTUDIO_BASE_URL = os.environ.get("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234").rstrip("/")


# --- MCP tool calls ---------------------------------------------------------------------------


async def _run_tool(name: str, params: dict[str, Any]) -> dict[str, Any]:
    """Call an MCP portmanteau tool (they all take one ``params`` dict) and return its dict result."""
    srv = get_server()
    if srv is None:
        return {"status": "error", "message": "MCP server not initialized"}
    tool = await srv.mcp.get_tool(name)
    if tool is None:
        return {"status": "error", "message": f"Unknown tool '{name}'"}
    props = (getattr(tool, "parameters", None) or {}).get("properties", {})
    arguments = {"params": params} if "params" in props and "operation" not in props else params
    result = await srv.mcp.call_tool(name, arguments)
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        # FastMCP wraps non-object return values as {"result": ...}.
        return structured.get("result", structured) if set(structured) == {"result"} else structured
    content = getattr(result, "content", None) or []
    text = " ".join(getattr(c, "text", "") for c in content)
    return {"status": "success", "message": text}


@router.post("/api/v1/call")
async def call_tool(body: dict[str, Any] = Body(...)):
    """Run a tool for a web page.

    Accepts ``{"name": tool, "arguments": {...}}`` or ``{"tool": tool, "method": op, "params": {...}}``.
    The call first updates the shared web state (so the browser Avatar page shows it), then is
    forwarded to the MCP tool, which drives VRChat/Unity over OSC.
    """
    tool = body.get("name") or body.get("tool")
    if not tool:
        raise HTTPException(status_code=400, detail="'name' (or 'tool') is required")
    args = dict(body.get("arguments") or body.get("params") or {})
    if body.get("method") and "operation" not in args:
        args["operation"] = body["method"]

    forward, web_result, applied = web_state.apply_tool_call(tool, args)
    if web_result is not None:
        result = web_result
    else:
        try:
            result = await _run_tool(tool, forward)
        except Exception as exc:
            logger.exception("Tool %s failed", tool)
            result = {"status": "error", "message": str(exc)}

    tool_ok = result.get("status") == "success" or result.get("success") is True
    ok = tool_ok or applied
    if tool_ok:
        message = result.get("message", "ok")
    elif applied:
        message = f"Shown on the web avatar; forwarding to {tool} failed: {result.get('message', 'error')}"
    else:
        message = result.get("message", "Tool call failed")
    level = logging.INFO if ok else logging.WARNING
    logger.log(level, "%s.%s -> %s", tool, args.get("operation", "?"), message)
    payload = {
        "success": ok,
        "status": "success" if ok else "error",
        "message": message,
        "applied_to_web_avatar": applied,
        "result": result,
    }
    return payload if ok else JSONResponse(payload, status_code=422)


# --- Emotion / animation / audio state ---------------------------------------------------------


@router.get("/api/v1/emotion/state")
async def emotion_state():
    return web_state.emotion_snapshot()


@router.post("/api/v1/emotion/reset")
async def emotion_reset():
    web_state.reset_emotion()
    return {"success": True, "message": "Expressions reset", **web_state.emotion_snapshot()}


@router.get("/api/v1/animation/clips")
async def animation_clips():
    return {
        "clips": [
            {
                "name": c.name,
                "duration_sec": c.duration_sec,
                "loop": c.loop,
                "category": c.category,
                "tags": list(c.tags),
            }
            for c in CLIPS
        ]
    }


@router.get("/api/v1/animation/playback")
async def animation_playback():
    return web_state.playback_snapshot()


@router.get("/api/v1/audio/state")
async def audio_state():
    return web_state.audio_snapshot()


@router.patch("/api/v1/audio/config")
@router.post("/api/v1/audio/config")
async def audio_config(updates: dict[str, Any] = Body(...)):
    return web_state.patch_audio(updates)


@router.get("/api/v1/avatar/live")
async def avatar_live():
    """Everything the browser Avatar page renders: expressions, current clip, bone overrides, speech."""
    return web_state.live_snapshot()


# --- Visualizer --------------------------------------------------------------------------------


@router.post("/api/v1/visualizer/report")
async def visualizer_report(report: dict[str, Any] = Body(...)):
    """The Avatar page posts its live model state here about once a second."""
    web_state.report_viewer(report)
    return {"success": True, "message": "ok"}


@router.get("/api/v1/visualizer")
async def visualizer():
    srv = get_server()
    osc = getattr(srv, "osc_manager", None) if srv else None
    osc_active = getattr(osc, "osc_client", None) is not None
    report = web_state.viewer_report or {}
    at = web_state.viewer_report_at
    fresh = at is not None and time.time() - at < 5
    return {
        "vrm": report.get("vrm"),
        "bones": report.get("bones", []) if fresh else [],
        "blend_shapes": report.get("blend_shapes", []) if fresh else [],
        "fps": report.get("fps", 0) if fresh else 0,
        "frame": report.get("frame", 0),
        "osc_active": osc_active,
        "last_update": time.strftime("%H:%M:%S", time.localtime(at)) if at else "Never",
        "source": "avatar page" if fresh else ("stale" if at else "none"),
    }


# --- Logging page ------------------------------------------------------------------------------


@router.get("/api/logs")
async def get_logs(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    level: str | None = Query(None),
    kind: str | None = Query(None),
    search: str | None = Query(None),
    sort: str = Query("desc", pattern="^(asc|desc)$"),
    after_id: str | None = Query(None),
):
    return activity_log.query(
        limit=limit, offset=offset, level=level, kind=kind, search=search, sort=sort, after_id=after_id
    )


@router.get("/api/logs/stats")
async def logs_stats():
    return activity_log.stats()


@router.get("/api/logs/export")
async def logs_export(
    format: str = Query("json", pattern="^(json|csv)$"),
    level: str | None = Query(None),
    kind: str | None = Query(None),
    search: str | None = Query(None),
):
    content = activity_log.export(format=format, level=level, kind=kind, search=search)
    media = "text/csv" if format == "csv" else "application/json"
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="logs.{format}"'})


@router.delete("/api/logs")
async def clear_logs():
    activity_log.clear()
    return {"success": True, "message": "Logs cleared."}


# --- LLM providers and chat --------------------------------------------------------------------


async def _get_json(url: str, timeout: float = 4.0) -> Any:
    import httpx

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.get(url)
            if r.status_code == 200:
                return r.json()
    except Exception as e:
        logger.debug("GET %s failed: %s", url, e)
    return None


async def _list_models() -> dict[str, list[dict[str, Any]]]:
    ollama = await _get_json(f"{OLLAMA_BASE_URL}/api/tags") or {}
    lms = await _get_json(f"{LMSTUDIO_BASE_URL}/v1/models") or {}
    names = {
        "ollama": [m.get("name") or m.get("model", "") for m in ollama.get("models") or []],
        "lm_studio": [m.get("id", "") for m in lms.get("data") or []],
    }
    # Embedding models are listed by both servers but cannot chat.
    return {p: [{"name": n} for n in ns if n and "embed" not in n.lower()] for p, ns in names.items()}


@router.get("/api/llm/providers")
async def llm_providers():
    """Models available from local Ollama and LM Studio (empty lists when they're not running)."""
    return await _list_models()


@router.post("/api/ai/chat")
async def ai_chat(body: dict[str, Any] = Body(...)):
    """Chat with a local LLM. Body: message, system_prompt, context.history, optional provider/model."""
    import httpx

    message = str(body.get("message") or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="'message' is required")

    provider = body.get("provider") or llm_settings.get("provider") or "ollama"
    model = body.get("model") or llm_settings.get("model") or ""
    if not model:
        available = await _list_models()
        if available.get(provider):
            model = available[provider][0]["name"]
        else:
            for name, models in available.items():
                if models:
                    provider, model = name, models[0]["name"]
                    break
    if not model:
        return JSONResponse(
            {
                "success": False,
                "message": f"No LLM available. Start Ollama ({OLLAMA_BASE_URL}) or LM Studio ({LMSTUDIO_BASE_URL}) "
                "and pull a model.",
            },
            status_code=503,
        )

    messages: list[dict[str, str]] = []
    if body.get("system_prompt"):
        messages.append({"role": "system", "content": str(body["system_prompt"])})
    history = (body.get("context") or {}).get("history") or []
    messages += [
        {"role": m["role"], "content": str(m["content"])}
        for m in history
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content")
    ]
    if not messages or messages[-1] != {"role": "user", "content": message}:
        messages.append({"role": "user", "content": message})

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            if provider == "lm_studio":
                r = await client.post(
                    f"{LMSTUDIO_BASE_URL}/v1/chat/completions", json={"model": model, "messages": messages}
                )
                r.raise_for_status()
                reply = r.json()["choices"][0]["message"]["content"]
            else:
                r = await client.post(
                    f"{OLLAMA_BASE_URL}/api/chat", json={"model": model, "messages": messages, "stream": False}
                )
                r.raise_for_status()
                reply = r.json()["message"]["content"]
    except Exception as exc:
        logger.warning("Chat via %s/%s failed: %s", provider, model, exc)
        return JSONResponse(
            {"success": False, "message": f"{provider} request failed: {exc}", "provider": provider, "model": model},
            status_code=502,
        )

    if body.get("speak"):
        web_state.say(reply)
    return {"success": True, "message": "ok", "reply": reply, "provider": provider, "model": model}
