"""Tests for the VRM file listing/serving endpoints used by the web avatar page."""

from fastapi.testclient import TestClient

from avatarmcp import http_server


def _client(monkeypatch, tmp_path):
    models = tmp_path / "models"
    (models / "nested").mkdir(parents=True)
    (models / "Alice.vrm").write_bytes(b"glTF-alice")
    (models / "nested" / "Bob.VRM").write_bytes(b"glTF-bob")
    (models / "Stub.vrm").write_bytes(b"mock_vrm_data")  # not binary glTF: must be skipped
    (models / "notes.txt").write_text("not a model")
    monkeypatch.setenv("MODELS_DIR", str(models))
    monkeypatch.setattr(http_server, "mcp_srv", None)
    # No lifespan: the endpoints must work without the full MCP server.
    return TestClient(http_server.app)


def test_lists_vrm_files_from_models_dir(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    data = client.get("/api/v1/avatars/files").json()
    names = {f["name"] for f in data["files"]}
    assert {"Alice", "Bob"} <= names
    assert "notes" not in names
    assert "Stub" not in names
    assert str((tmp_path / "models").resolve()) in data["searched"]
    alice = next(f for f in data["files"] if f["name"] == "Alice")
    assert alice["url"] == "/api/v1/avatars/files/Alice"
    assert alice["size"] == len(b"glTF-alice")


def test_serves_listed_file(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    res = client.get("/api/v1/avatars/files/Bob")
    assert res.status_code == 200
    assert res.content == b"glTF-bob"


def test_unknown_or_traversal_ids_are_404(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    assert client.get("/api/v1/avatars/files/nope").status_code == 404
    assert client.get("/api/v1/avatars/files/..%2F..%2Fetc%2Fpasswd").status_code == 404
