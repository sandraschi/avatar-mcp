"""The metrics server must not listen on the network unless asked to (Windows Firewall prompt)."""

import pytest

from avatarmcp import metrics


@pytest.mark.parametrize(("env", "addr"), [(None, "127.0.0.1"), ("192.0.2.1", "192.0.2.1")])
def test_metrics_server_bind_address(monkeypatch, env, addr):
    calls = []
    monkeypatch.setattr(metrics, "start_http_server", lambda *a, **k: calls.append((a, k)))
    monkeypatch.delenv("PROMETHEUS_HOST", raising=False)
    if env:
        monkeypatch.setenv("PROMETHEUS_HOST", env)

    # Under pytest the constructor does not start the server itself.
    metrics.MetricsCollector(port=19091).start_metrics_server()

    assert calls == [((19091,), {"addr": addr})]
