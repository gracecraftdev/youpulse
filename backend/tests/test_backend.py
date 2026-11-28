import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from uuid import uuid4

from json import dumps as json_dumps, loads as json_loads

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ai_service import AIService
from app.analyzer import analyze
from app.main import create_app
from app.models import Metric, Scenario, Severity
from app.simulator import simulate


@pytest.mark.parametrize(
    ("scenario", "severity", "impact"),
    [
        (Scenario.CHECKOUT, Severity.CRITICAL, 120),
        (Scenario.TRACKING, Severity.HIGH, 22),
        (Scenario.DELIVERY, Severity.CRITICAL, 27),
        (Scenario.NORMAL, Severity.NORMAL, None),
    ],
)
def test_scenarios_and_persistence(tmp_path, scenario, severity, impact):
    database = tmp_path / "runs.sqlite3"
    ai = AIService("", "", "")
    with TestClient(create_app(database, ai)) as client:
        response = client.post(f"/api/scenarios/{scenario}/run")
        assert response.status_code == 201
        result = response.json()
        assert result["severity"] == severity
        assert result["analysis_method"] == "regras"
        assert result["simulated"] and all(event["simulated"] for event in result["events"])
        if impact is None:
            assert result["incidents"] == result["anomalies"] == []
        else:
            incident, = result["incidents"]
            assert incident["impact"]["quantity"] == impact
            assert incident["ai_status"] == "desativada"
            assert incident["review_status"] == "pendente"
            events = {event["id"]: event for event in result["events"]}
            assert all(events[item["event_id"]]["value"] == item["value"] for item in incident["evidence"])
            if scenario == Scenario.TRACKING:
                sales = next(item for item in incident["evidence"] if item["metric"] == Metric.SALES)
                assert sales["value"] == 103 and not sales["anomalous"]

    with TestClient(create_app(database, ai)) as client:
        assert client.get(f"/analyses/{result['id']}").json() == result
        assert client.get("/analyses?limit=1").json()[0]["id"] == result["id"]
        assert client.get("/analyses?offset=1").json() == []
        assert client.get(f"/analyses/{uuid4()}").status_code == 404
        assert len(client.get("/api/scenarios").json()) == 4


def test_window_scope_and_missing_volume():
    anchor, conversion, *_ = simulate(Scenario.CHECKOUT)
    conversion.volume = None
    moderate = analyze([conversion, anchor])
    assert moderate.severity == Severity.MODERATE
    assert moderate.incidents[0].impact is None

    conversion.observed_at = anchor.observed_at + timedelta(hours=1)
    assert analyze([anchor, conversion]).severity == Severity.MODERATE
    conversion.observed_at += timedelta(seconds=1)
    assert analyze([anchor, conversion]).severity == Severity.LOW
    conversion.observed_at = anchor.observed_at
    conversion.scope = "outra_loja"
    isolated = analyze([anchor, conversion])
    assert isolated.incidents == []
    assert len(isolated.anomalies) == 2


def test_custom_request_validation(tmp_path, monkeypatch):
    monkeypatch.setenv("YOUPULSE_ANALYSES_PER_MINUTE", "10")
    with TestClient(create_app(tmp_path / "runs.sqlite3", AIService("", "", ""))) as client:
        assert client.get("/").json()["name"] == "YouPulse"
        assert client.get("/health").json() == {"status": "ok"}
        empty = client.post("/api/analyze", json={"events": []})
        assert empty.status_code == 201
        assert "insuficientes" in empty.json()["summary"]
        event = simulate(Scenario.CHECKOUT)[0].model_dump(mode="json")
        assert client.post("/api/analyze", json={"events": [event, event]}).status_code == 422
        assert client.post("/api/analyze", json={"events": [{**event, "simulated": False}]}).status_code == 422
        invalid = client.post("/api/analyze", json={"events": [{**event, "extra": "sentinela"}]})
        assert invalid.status_code == 422 and "sentinela" not in invalid.text
        assert client.post("/api/analyze", json={"events": [event]}).json()["severity"] == Severity.LOW
        assert client.post("/api/scenarios/desconhecido/run").status_code == 422


@pytest.mark.parametrize("provider_result", ["valid", "unknown_id", "timeout", "invalid_json", "401", "429", "truncated"])
@pytest.mark.parametrize("groq", [False, True])
def test_ai_enriches_or_preserves_rules(tmp_path, monkeypatch, caplog, provider_result, groq):
    base_url = "https://api.groq.com/openai/v1" if groq else "https://example.test/v1"
    model = "openai/gpt-oss-20b" if groq else "test-model"

    def mock_post(url, *, headers, json: dict, timeout):
        assert url == f"{base_url}/chat/completions"
        assert headers["Authorization"] == "Bearer test-key"
        assert json["model"] == model
        payload = json_loads(json["messages"][1]["content"])
        if groq:
            config = json["response_format"]
            assert config["type"] == "json_schema" and config["json_schema"]["strict"]
            schema = config["json_schema"]["schema"]
            assert not schema["additionalProperties"]
            assert set(schema["required"]) == set(schema["properties"])
            finding_schema = schema["$defs"]["SupportedFinding"]
            assert not finding_schema["additionalProperties"]
            assert finding_schema["properties"]["event_ids"]["items"]["enum"] == sorted(
                item["event_id"] for item in payload["evidence"]
            )
        else:
            assert json["response_format"] == {"type": "json_object"}
        if provider_result == "timeout":
            raise httpx.ReadTimeout("timeout")
        if provider_result in {"401", "429"}:
            return httpx.Response(
                int(provider_result), request=httpx.Request("POST", url),
                json={"error": {"message": "conteúdo sensível de teste"}},
            )
        event_id = str(uuid4()) if provider_result == "unknown_id" else payload["evidence"][0]["event_id"]
        finding = {"text": "Verificar uma possível relação com os pagamentos.", "event_ids": [event_id]}
        insight = {
            "interpretation": finding,
            "possible_causes": [finding],
            "preventive_actions": [finding],
        }
        content = "{" if provider_result == "invalid_json" else json_dumps(insight)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{
                "message": {"content": content},
                "finish_reason": "length" if provider_result == "truncated" else "stop",
            }]},
        )

    monkeypatch.setattr(httpx, "post", mock_post)
    service = AIService("test-key", model, base_url)
    with TestClient(create_app(tmp_path / "runs.sqlite3", service)) as client:
        result = client.post("/api/scenarios/checkout/run").json()
        incident, = result["incidents"]
        assert incident["severity"] == Severity.CRITICAL
        assert incident["impact"]["quantity"] == 120
        if provider_result == "valid":
            assert incident["ai_status"] == "aplicada"
            assert incident["ai_insight"]["interpretation"]["event_ids"] == [incident["evidence"][0]["event_id"]]
            assert incident["analysis_method"] == result["analysis_method"] == "híbrida"
        else:
            assert incident["ai_status"] == "indisponível"
            assert incident["ai_insight"] is None
            assert incident["analysis_method"] == result["analysis_method"] == "regras"
            assert "IA indisponível" in caplog.text
            assert "test-key" not in caplog.text and "conteúdo sensível de teste" not in caplog.text


def test_dashboard_reanalysis_and_reset(tmp_path):
    database = tmp_path / "demo.sqlite3"
    ai = AIService("", "", "")
    with TestClient(create_app(database, ai)) as client:
        assert client.post("/api/reset").status_code == 204
        run = client.post("/api/scenarios/checkout/run").json()
        analysis = client.post("/api/analyze").json()
        assert analysis["events"] == run["events"]
        assert analysis["scenario"] is None
        assert len(client.get("/api/events?limit=2&offset=2").json()) == 2
        assert client.get("/api/events?limit=0").status_code == 422
        assert client.get("/api/incidents?offset=2").json() == []

    with TestClient(create_app(database, ai)) as client:
        incidents = client.get("/api/incidents").json()
        assert len(incidents) == 2
        incident_id = run["incidents"][0]["id"]
        detail = client.get(f"/api/incidents/{incident_id}").json()
        assert detail["analysis_id"] == run["id"] and detail["simulated"]
        assert detail["evidence"] == run["incidents"][0]["evidence"]
        assert client.get(f"/api/incidents/{uuid4()}").status_code == 404
        dashboard = client.get("/api/dashboard").json()
        assert dashboard["total_events"] == 4
        assert dashboard["total_incidents"] == dashboard["total_analyses"] == 2
        assert dashboard["total_simulations"] == 1
        assert dashboard["incidents_by_severity"][Severity.CRITICAL] == 2
        assert dashboard["latest_analysis"]["id"] == analysis["id"]
        response = client.post("/api/reset")
        assert response.status_code == 204 and response.content == b""

    with TestClient(create_app(database, ai)) as client:
        for route in ("/api/events", "/api/incidents", "/analyses"):
            assert client.get(route).json() == []
        assert client.get(f"/api/incidents/{incident_id}").status_code == 404
        dashboard = client.get("/api/dashboard").json()
        assert all(dashboard[key] == 0 for key in ("total_events", "total_incidents", "total_analyses", "total_simulations"))
        assert dashboard["latest_analysis"] is None


def test_cors_and_missing_key(tmp_path, monkeypatch):
    monkeypatch.setattr("app.main._BACKEND", tmp_path)
    monkeypatch.setenv("YOUPULSE_CORS_ORIGINS", " https://demo.example , * ")
    monkeypatch.setenv("YOUPULSE_AI_API_KEY", "")
    monkeypatch.setenv("YOUPULSE_AI_MODEL", "test-model")

    def unexpected_call(*args, **kwargs):
        pytest.fail("A API de IA foi chamada sem chave.")

    monkeypatch.setattr(httpx, "post", unexpected_call)
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as client:
        for origin in ("http://localhost:5173", "https://demo.example"):
            response = client.options("/api/analyze", headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            })
            assert response.status_code == 200
            assert response.headers["Access-Control-Allow-Origin"] == origin
        response = client.get("/", headers={"Origin": "https://other.example"})
        assert "Access-Control-Allow-Origin" not in response.headers
        result = client.post("/api/scenarios/checkout/run").json()
        assert result["analysis_method"] == "regras"
        assert result["incidents"][0]["ai_status"] == "desativada"
        assert client.post("/api/reset", headers={"Origin": "https://other.example"}).status_code == 403
        assert client.get("/api/dashboard").json()["total_simulations"] == 1


def test_ai_configuration_prefers_current_dotenv_without_mutating_environment(tmp_path, monkeypatch):
    monkeypatch.setattr("app.main._BACKEND", tmp_path)
    monkeypatch.setenv("YOUPULSE_AI_API_KEY", "old-test-key")
    monkeypatch.setenv("YOUPULSE_AI_MODEL", "old-test-model")
    monkeypatch.setenv("YOUPULSE_AI_BASE_URL", "https://old.example.test/v1")
    (tmp_path / ".env").write_text(
        "YOUPULSE_AI_API_KEY=new-test-key\nYOUPULSE_AI_MODEL=test-model\n"
        "YOUPULSE_AI_BASE_URL=https://new.example.test/v1\n",
        encoding="utf-8",
    )
    def capture(url, *, headers, json, timeout):
        assert url == "https://new.example.test/v1/chat/completions"
        assert headers["Authorization"] == "Bearer new-test-key"
        assert json["model"] == "test-model"
        raise httpx.ReadTimeout("test")

    monkeypatch.setattr(httpx, "post", capture)
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as client:
        assert client.post("/api/scenarios/checkout/run").json()["incidents"][0]["ai_status"] == "indisponível"
    assert AIService.from_environment().api_key == "old-test-key"


def test_legacy_incident_gains_stable_id(tmp_path):
    database = tmp_path / "demo.sqlite3"
    ai = AIService("", "", "")
    with TestClient(create_app(database, ai)) as client:
        result = client.post("/api/scenarios/tracking/run").json()
    del result["incidents"][0]["id"]
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE analyses SET payload = ?", (json.dumps(result),))
    with TestClient(create_app(database, ai)) as client:
        incident_id = client.get("/api/incidents").json()[0]["id"]
    with TestClient(create_app(database, ai)) as client:
        assert client.get(f"/api/incidents/{incident_id}").status_code == 200


def test_health_handles_database_failure(tmp_path):
    database = tmp_path / "demo.sqlite3"
    with TestClient(create_app(database, AIService("", "", ""))) as client:
        database.write_bytes(b"invalid SQLite content")
        response = client.get("/health")
        assert response.status_code == 503
        assert response.json() == {"detail": "Armazenamento indisponível."}
