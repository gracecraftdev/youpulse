import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from app.ai_service import AIService
from app.main import create_app


@pytest.fixture(autouse=True)
def isolate_settings(tmp_path, monkeypatch):
    monkeypatch.setattr("app.main._BACKEND", tmp_path)
    monkeypatch.setenv("YOUPULSE_ENV", "development")


def test_client_limits_use_connection_address_and_share_legacy_quota(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("app.security.monotonic", lambda: clock[0])
    app = create_app(ai_service=AIService("", "", ""))
    with TestClient(app, client=("203.0.113.10", 12345)) as client:
        for minute in range(4):
            for _ in range(5):
                assert client.post("/api/scenarios/normal/run").status_code == 201
            response = client.post(
                "/analyses", json={"events": []},
                headers={"X-Forwarded-For": "198.51.100.17", "X-Real-IP": "192.0.2.100"},
            )
            assert response.status_code == 429
            assert int(response.headers["Retry-After"]) == (60 if minute < 3 else 3420)
            clock[0] += 60

        assert client.post("/api/analyze").status_code == 429
        other = TestClient(app, client=("203.0.113.11", 12345))
        assert other.post("/api/scenarios/normal/run").status_code == 201
        clock[0] = 3700
        assert client.post("/api/analyze").status_code == 201


def test_concurrency_limit_releases_slot(monkeypatch):
    monkeypatch.setenv("YOUPULSE_MAX_CONCURRENT_ANALYSES", "1")
    entered, release = Event(), Event()

    def slow_reply(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        raise httpx.ReadTimeout("mock timeout")

    monkeypatch.setattr(httpx, "post", slow_reply)
    app = create_app(ai_service=AIService("test-key", "test-model", "https://example.test/v1"))
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(client.post, "/api/scenarios/checkout/run")
        try:
            assert entered.wait(5)
            response = client.post("/api/analyze")
            assert response.status_code == 429
            assert response.headers["Retry-After"] == "2"
        finally:
            release.set()
        assert pending.result(timeout=5).status_code == 201
        assert client.post("/api/scenarios/normal/run").status_code == 201


@pytest.mark.parametrize("provider_http", [429, 503])
def test_provider_budget_and_cooldown(monkeypatch, provider_http):
    clock = [100.]
    monkeypatch.setattr("app.security.monotonic", lambda: clock[0])
    monkeypatch.setenv("YOUPULSE_AI_CALLS_PER_HOUR", "1" if provider_http == 503 else "10")
    calls = []

    def provider(url, **kwargs):
        calls.append(url)
        return httpx.Response(provider_http, request=httpx.Request("POST", url), headers={"Retry-After": "30"})

    monkeypatch.setattr(httpx, "post", provider)
    with TestClient(create_app(ai_service=AIService("test-key", "test-model", "https://example.test/v1"))) as client:
        for _ in range(2):
            response = client.post("/api/scenarios/checkout/run")
            assert response.status_code == 201
            assert response.json()["analysis_method"] == "regras"
            assert response.json()["incidents"][0]["ai_status"] == "indisponível"
        assert len(calls) == 1
        clock[0] += 30 if provider_http == 429 else 3600
        assert client.post("/api/scenarios/checkout/run").status_code == 201
        assert len(calls) == 2


def test_public_demo_protects_records_and_uses_hosted_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("YOUPULSE_ENV", "production")
    monkeypatch.setenv("YOUPULSE_CORS_ORIGINS", "https://demo.example")
    monkeypatch.setenv("YOUPULSE_AI_API_KEY", "test-hosted-key")
    monkeypatch.setenv("YOUPULSE_AI_MODEL", "test-model")
    monkeypatch.setenv("YOUPULSE_AI_BASE_URL", "https://example.test/v1")
    calls = []

    def provider(url, *, headers, **kwargs):
        assert headers["Authorization"] == "Bearer test-hosted-key"
        calls.append(url)
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "post", provider)
    assert not (tmp_path / ".env").exists()
    allowed = {"Origin": "https://demo.example"}
    app = create_app()
    with TestClient(app) as owner, TestClient(app, client=("203.0.113.25", 56000)) as visitor:
        assert owner.get("/").json()["reset_enabled"] is False
        run = owner.post("/api/scenarios/checkout/run", headers=allowed)
        assert run.status_code == 201 and len(calls) == 1
        original = run.json()
        assert visitor.post("/api/reset", headers=allowed).status_code == 403
        assert visitor.post("/api/reset").status_code == 403
        modified = {**original["events"][0], "value": 1}
        for path in ("/api/analyze", "/analyses"):
            assert visitor.post(path, json={"events": [modified]}, headers=allowed).status_code == 403
        assert visitor.get(f"/analyses/{original['id']}").json() == original
        assert visitor.get("/api/dashboard").json()["total_analyses"] == 1
        assert owner.get("/health").headers["Strict-Transport-Security"] == "max-age=31536000"
        assert owner.get("/docs").status_code == 200
        preflight = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "Content-Type"}
        response = owner.options("/api/analyze", headers={**preflight, **allowed})
        assert response.status_code == 200 and response.headers["Access-Control-Allow-Origin"] == allowed["Origin"]
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        denied = {"Origin": "http://localhost:5173"}
        assert owner.options("/api/analyze", headers={**preflight, **denied}).status_code == 400
        assert owner.post("/api/analyze", headers=denied).status_code == 403
        assert owner.get("/", headers=denied).headers.get("Access-Control-Allow-Origin") is None


def test_body_limit_including_streamed_requests(monkeypatch):
    monkeypatch.setenv("YOUPULSE_MAX_BODY_BYTES", "32")
    with TestClient(create_app(ai_service=AIService("", "", ""))) as client:
        response = client.post(
            "/api/analyze", content=iter([b'{"events":', b" " * 32, b"[]}"]),
            headers={"Content-Type": "application/json", "Origin": "http://localhost:5173"},
        )
        assert response.status_code == 413
        assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
        assert client.post("/api/analyze", json={"events": []}).status_code == 201


def test_deployment_configs_and_unsafe_proxy_setting(monkeypatch):
    root = Path(__file__).resolve().parents[2]
    service, = yaml.safe_load((root / "render.yaml").read_text(encoding="utf-8"))["services"]
    assert service["rootDir"] == "backend" and service["plan"] == "free"
    assert service["healthCheckPath"] == "/health" and service["autoDeployTrigger"] == "off"
    assert '"$PORT"' in service["startCommand"] and "--workers 1" in service["startCommand"]
    assert {"key": "YOUPULSE_AI_API_KEY", "sync": False} in service["envVars"]
    config = json.loads((root / "frontend/vercel.json").read_text(encoding="utf-8"))
    assert config["framework"] == "vite" and config["outputDirectory"] == "dist"
    monkeypatch.setenv("YOUPULSE_ENV", "production")
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "*")
    with pytest.raises(ValueError, match="proxies verificados"):
        create_app()


def test_insecure_provider_url_is_rejected_in_production(monkeypatch):
    monkeypatch.setenv("YOUPULSE_ENV", "production")
    with pytest.raises(ValueError, match="HTTPS"):
        create_app(ai_service=AIService("test-key", "test-model", "http://example.test/v1"))
