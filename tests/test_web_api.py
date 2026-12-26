"""Tests for the web UI endpoints (web_routes), shared state (web_state) and activity log."""

import socket
import subprocess
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pythonosc.osc_message import OscMessage

import avatarmcp
from avatarmcp import http_server, web_routes
from avatarmcp.activity_log import ActivityLog
from avatarmcp.web_state import WebState, resolve_clip


class FakeClock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


class FakeMCP:
    """Mimics the FastMCP bits web_routes uses: get_tool() and call_tool()."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    async def get_tool(self, name):
        if name == "missing":
            return None
        return SimpleNamespace(parameters={"properties": {"params": {"type": "object"}}})

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        if name == "artifact_manager":
            return SimpleNamespace(structured_content={"status": "success", "artifacts": [{"name": "a.vrm"}]})
        return SimpleNamespace(structured_content={"status": "error", "message": "Failed to send OSC command"})


@pytest.fixture
def state(monkeypatch):
    s = WebState(clock=FakeClock())
    monkeypatch.setattr(web_routes, "web_state", s)
    return s


@pytest.fixture
def mcp(monkeypatch):
    fake = FakeMCP()
    srv = SimpleNamespace(mcp=fake, osc_manager=SimpleNamespace(osc_client=object()))
    monkeypatch.setattr(web_routes, "get_server", lambda: srv)
    return fake


@pytest.fixture
def client():
    return TestClient(http_server.app)  # no lifespan: no real MCP server needed


# --- web_state ---------------------------------------------------------------------------------


def test_resolve_clip_accepts_names_spellings_and_aliases():
    assert resolve_clip("Wave_Friendly").name == "Wave_Friendly"
    assert resolve_clip("dance idle").name == "Dance_Sway"
    assert resolve_clip("T-Pose").name == "T_Pose"
    assert resolve_clip("Thinking").name == "Think_HeadTilt"
    assert resolve_clip("moonwalk") is None


def test_playback_progress_loops_and_one_shots_finish():
    clock = FakeClock()
    s = WebState(clock=clock)
    s.play("Dance_Sway")  # 4 s loop
    clock.t += 5
    snap = s.playback_snapshot()
    assert snap["playing"] and snap["progress"] == pytest.approx(0.25)
    s.play("Wave_Friendly")  # 2.1 s one-shot
    clock.t += 3
    snap = s.playback_snapshot()
    assert not snap["playing"] and snap["progress"] == 1.0


def test_speed_change_keeps_position():
    clock = FakeClock()
    s = WebState(clock=clock)
    s.play("Dance_Sway")
    clock.t += 1  # progress 0.25
    s.set_speed(2.0)
    assert s.playback_snapshot()["progress"] == pytest.approx(0.25)
    clock.t += 1  # 2x speed: +0.5
    assert s.playback_snapshot()["progress"] == pytest.approx(0.75)


def test_emotion_preset_and_dominant():
    s = WebState()
    s.apply_preset("joy")
    snap = s.emotion_snapshot()
    assert snap["dominant"] == "joy" and snap["expressions"]["joy"] == 1.0
    s.set_expressions({"joy": 0.2, "sorrow": 0.7, "unknown": 1})
    assert s.emotion_snapshot()["dominant"] == "sorrow"
    s.reset_emotion()
    assert s.emotion_snapshot()["dominant"] == "neutral"


# --- /api/v1/call ------------------------------------------------------------------------------


def test_call_updates_state_and_forwards_with_params_wrapper(client, state, mcp):
    res = client.post(
        "/api/v1/call",
        json={"name": "emotion_manager", "arguments": {"operation": "apply_personality", "preset": "joy"}},
    )
    # The tool's OSC send failed, but the web avatar shows the change: still a success.
    assert res.status_code == 200
    body = res.json()
    assert body["success"] and body["applied_to_web_avatar"]
    assert "forwarding to emotion_manager failed" in body["message"]
    assert mcp.calls == [("emotion_manager", {"params": {"operation": "apply_personality", "preset": "joy"}})]
    assert client.get("/api/v1/emotion/state").json()["dominant"] == "joy"


def test_call_maps_clip_names_for_the_animation_tool(client, state, mcp):
    client.post("/api/v1/call", json={"name": "animation_manager", "arguments": {"operation": "play", "clip": "Bow"}})
    assert mcp.calls[0][1]["params"]["name"] == "Bow_Formal"
    pb = client.get("/api/v1/animation/playback").json()
    assert pb["current_clip"] == "Bow_Formal" and pb["playing"] and pb["play_id"] == 1


def test_web_only_animation_ops_are_not_forwarded(client, state, mcp):
    res = client.post("/api/v1/call", json={"name": "animation_manager", "arguments": {"operation": "next"}})
    assert res.status_code == 200 and res.json()["result"]["clip"] == "Idle_Breathe"
    assert mcp.calls == []


def test_tool_method_params_shape_returns_tool_result(client, state, mcp):
    res = client.post("/api/v1/call", json={"tool": "artifact_manager", "method": "monitor_scan", "params": {}})
    assert res.status_code == 200
    assert res.json()["result"]["artifacts"] == [{"name": "a.vrm"}]
    assert mcp.calls == [("artifact_manager", {"params": {"operation": "monitor_scan"}})]


def test_failed_call_that_changed_nothing_is_an_error(client, state, mcp):
    res = client.post("/api/v1/call", json={"name": "missing", "arguments": {"operation": "x"}})
    assert res.status_code == 422 and res.json()["success"] is False
    assert client.post("/api/v1/call", json={"arguments": {}}).status_code == 400


def test_control_center_bones_and_morphs_reach_live_state(client, state, mcp):
    client.post(
        "/api/v1/call",
        json={
            "name": "unity_integration",
            "arguments": {"operation": "control_animation", "bones": {"Head": {"x": 20, "y": 0, "z": 0}, "Neck": {}}},
        },
    )
    client.post(
        "/api/v1/call",
        json={"name": "unity_integration", "arguments": {"operation": "set_expression", "expressions": {"angry": 0.8}}},
    )
    live = client.get("/api/v1/avatar/live").json()
    assert live["bones"] == {"Head": {"x": 20.0, "y": 0.0, "z": 0.0}}
    assert live["emotion"]["expressions"]["angry"] == 0.8


def test_tts_creates_speech_for_the_avatar(client, state, mcp):
    client.patch("/api/v1/audio/config", json={"tts_voice": "Echo", "tts_speed": 1.5, "bogus": 1})
    client.post(
        "/api/v1/call",
        json={"name": "audio_manager", "arguments": {"operation": "singing_synthesize", "lyrics": "Hello there"}},
    )
    live = client.get("/api/v1/avatar/live").json()
    assert live["speech"]["text"] == "Hello there" and live["speech"]["rate"] == 1.5
    audio = client.get("/api/v1/audio/state").json()
    assert audio["tts_voice"] == "Echo" and audio["tts_active"] is True and "bogus" not in audio


# --- read-only endpoints ------------------------------------------------------------------------


def test_clips_and_visualizer(client, state, mcp):
    clips = client.get("/api/v1/animation/clips").json()["clips"]
    assert {"Wave_Friendly", "T_Pose"} <= {c["name"] for c in clips}

    empty = client.get("/api/v1/visualizer").json()
    assert empty["vrm"] is None and empty["last_update"] == "Never" and empty["osc_active"] is True

    report = {"vrm": {"model_name": "M"}, "bones": [{"name": "head"}], "blend_shapes": [], "fps": 60, "frame": 9}
    assert client.post("/api/v1/visualizer/report", json=report).json()["success"]
    data = client.get("/api/v1/visualizer").json()
    assert data["vrm"]["model_name"] == "M" and data["fps"] == 60 and data["source"] == "avatar page"


# --- logs ---------------------------------------------------------------------------------------


def test_activity_log_tail_keeps_entries_from_the_same_second():
    log = ActivityLog()
    first = log.add("INFO", "a", "one")
    log.add("INFO", "a", "two")
    log.add("WARNING", "b", "three")
    tail = log.query(after_id=first, sort="asc")["entries"]
    assert [e["detail"] for e in tail] == ["two", "three"]
    assert [e["detail"] for e in log.query(level="WARNING")["entries"]] == ["three"]


def test_log_routes_show_backend_logging(client, monkeypatch):
    log = ActivityLog()
    monkeypatch.setattr(web_routes, "activity_log", log)
    log.add("INFO", "web_routes", "hello from the backend")
    data = client.get("/api/logs", params={"search": "hello"}).json()
    assert data["total"] == 1
    assert "hello from the backend" in client.get("/api/logs/export", params={"format": "csv"}).text
    assert client.delete("/api/logs").json()["success"]
    assert client.get("/api/logs").json()["total"] == 0


def test_logging_records_reach_the_activity_log():
    import logging

    from avatarmcp.activity_log import ActivityLogHandler

    log = ActivityLog()
    lg = logging.getLogger("avatarmcp.test_logging_records")
    handler = ActivityLogHandler(log)
    lg.addHandler(handler)
    try:
        lg.warning("disk %s", "low")
    finally:
        lg.removeHandler(handler)
    entry = log.query()["entries"][0]
    assert entry["level"] == "WARNING" and entry["kind"] == "test_logging_records" and entry["detail"] == "disk low"


# --- LLM ----------------------------------------------------------------------------------------


def test_llm_providers_and_chat(client, monkeypatch):
    async def fake_get_json(url, timeout=4.0):
        if url.endswith("/api/tags"):
            return {"models": [{"name": "llama3.2:3b"}]}
        return None  # LM Studio not running

    posted = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "Hi! I'm your avatar."}}

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json):
            posted["url"], posted["json"] = url, json
            return FakeResponse()

    import httpx

    monkeypatch.setattr(web_routes, "_get_json", fake_get_json)
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(web_routes, "llm_settings", {})

    assert client.get("/api/llm/providers").json() == {"ollama": [{"name": "llama3.2:3b"}], "lm_studio": []}

    res = client.post(
        "/api/ai/chat",
        json={
            "message": "hi",
            "system_prompt": "Be nice",
            "context": {"history": [{"role": "user", "content": "hi"}]},
        },
    )
    body = res.json()
    assert body["reply"] == "Hi! I'm your avatar." and body["model"] == "llama3.2:3b"
    assert posted["url"].endswith("/api/chat")
    assert posted["json"]["messages"] == [{"role": "system", "content": "Be nice"}, {"role": "user", "content": "hi"}]


def test_llm_providers_leave_out_embedding_models(client, monkeypatch):
    async def fake_get_json(url, timeout=4.0):
        if url.endswith("/api/tags"):
            return {"models": [{"name": "nomic-embed-text:latest"}, {"name": "llama3.2:3b"}]}
        return {"data": [{"id": "text-embedding-nomic-embed-text-v1.5"}, {"id": "google/gemma-4-e4b"}]}

    monkeypatch.setattr(web_routes, "_get_json", fake_get_json)
    assert client.get("/api/llm/providers").json() == {
        "ollama": [{"name": "llama3.2:3b"}],
        "lm_studio": [{"name": "google/gemma-4-e4b"}],
    }


def test_chat_without_any_llm_is_503(client, monkeypatch):
    async def nothing(url, timeout=4.0):
        return None

    monkeypatch.setattr(web_routes, "_get_json", nothing)
    monkeypatch.setattr(web_routes, "llm_settings", {})
    res = client.post("/api/ai/chat", json={"message": "hi"})
    assert res.status_code == 503 and "No LLM available" in res.json()["message"]


# --- what the installed app and MCP clients rely on --------------------------------------------


def test_diagnostics_lists_the_real_tools(client, monkeypatch):
    tools = [SimpleNamespace(name="avatar_manager", description="", parameters={})]
    monkeypatch.setattr(http_server, "mcp_srv", SimpleNamespace(mcp=SimpleNamespace(list_tools=lambda: tools)))
    body = client.get("/api/v1/diagnostics").json()
    assert body["success"] is True and body["tools"] == ["avatar_manager"]
    assert body["version"] == avatarmcp.__version__


def test_request_log_counts_page_requests_but_not_health_polls(client):
    before = client.get("/api/v1/request-log").json()["count"]
    client.get("/api/v1/health")
    client.get("/api/v1/intelligence/loops")
    after = client.get("/api/v1/request-log").json()
    assert after["count"] == before + 1
    assert after["requests"][-1]["path"] == "/api/v1/intelligence/loops"
    assert after["requests"][-1]["status"] == 200


@pytest.mark.parametrize("wrap", [False, True])
def test_execute_reaches_the_real_tool_and_returns_its_dict(client, monkeypatch, wrap):
    """The Creative Pipeline page sends flat arguments; the tools take one "params" object."""
    monkeypatch.setattr(http_server, "mcp_srv", avatarmcp.server._web_server)
    args = {"operation": "list_staging", "vrm_filename": "x.vrm", "export_after": False}
    body = {"tool_name": "avatar_pipeline", "arguments": {"params": args} if wrap else args}
    res = client.post("/api/v1/tools/execute", json=body)
    assert res.status_code == 200, res.text
    assert isinstance(res.json()["result"], dict)
    assert res.json()["result"]["success"] is True


def test_the_web_backend_really_sends_osc(monkeypatch):
    """The status said "streaming" while no sender existed, so nothing ever left the backend."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.settimeout(5)
        config = avatarmcp.server.OSCConfig(client_port=listener.getsockname()[1])
        monkeypatch.setattr(avatarmcp.server, "OSCConfig", lambda: config)
        with TestClient(http_server.app) as client:
            assert client.get("/api/v1/status").json()["osc_output"] == "on"
            assert http_server.mcp_srv._send_osc_message("/unity/avatar/expression", "happy", 0.5)
            message = OscMessage(listener.recv(4096))
    assert message.address == "/unity/avatar/expression"
    assert message.params == ["happy", 0.5]


def test_importing_the_package_leaves_stdout_alone():
    """Over stdio, stdout is the MCP protocol stream: one log line there breaks the client."""
    code = "import logging, avatarmcp; logging.getLogger('x').warning('hello')"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=True)
    assert done.stdout == ""
    assert "hello" in done.stderr


# --- no invented status ------------------------------------------------------------------------


def test_trifecta_counts_real_tools_and_admits_what_is_not_connected(client, monkeypatch):
    tools = [SimpleNamespace(name=f"tool_{i}", description="", parameters={}) for i in range(5)]
    srv = SimpleNamespace(mcp=SimpleNamespace(list_tools=lambda: tools))
    monkeypatch.setattr(http_server, "mcp_srv", srv)
    body = client.get("/api/v1/intelligence/trifecta").json()
    assert body["avatarmcp_connectors"]["active_portmanteaus"] == 5
    assert body["openfang"] == {"status": "not_connected", "telemetry": None, "latency_ms": None}
    assert body["blackfang_agents"]["status"] == "not_connected"
    assert body["blackfang_agents"]["connected_agents"] == 0


def test_loops_are_listed_as_planned_not_running(client):
    body = client.get("/api/v1/intelligence/loops").json()
    assert body["runnable"] is False
    assert body["loops"] and {loop["status"] for loop in body["loops"]} == {"planned"}


@pytest.mark.asyncio
async def test_unbuilt_chat_tools_say_not_implemented():
    from avatarmcp.chat_tools.knowledge_base_tool import KnowledgeBaseTool
    from avatarmcp.chat_tools.web_search_tool import WebSearchTool

    for result in (await WebSearchTool().execute(query="x"), await KnowledgeBaseTool().execute(query="x")):
        assert "not_implemented" in str(result.to_dict())
        assert "example.com" not in str(result.to_dict())
