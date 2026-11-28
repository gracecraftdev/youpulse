import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .ai_service import AIService
from .analyzer import analyze
from .models import AnalysisRequest, AnalysisResult, AnalysisSummary, Dashboard, Event, IncidentRecord, Scenario
from .repository import AnalysisRepository
from .security import AnalysisLimits, Limits, RequestProtection, SecurityHeaders
from .simulator import SCENARIOS, simulate


_BACKEND = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)
PageLimit = Annotated[int, Query(ge=1, le=100)]
PageOffset = Annotated[int, Query(ge=0, le=1_000_000_000)]


def create_app(database_path: Path | None = None, ai_service: AIService | None = None) -> FastAPI:
    file_values = dotenv_values(_BACKEND / ".env")
    settings = {**file_values, **os.environ}
    environment = settings.get("YOUPULSE_ENV") or ("production" if settings.get("RENDER") == "true" else "development")
    if environment not in {"production", "development"}:
        raise ValueError("YOUPULSE_ENV deve ser production ou development.")
    public_demo = environment == "production"
    if public_demo and "*" in {item.strip() for item in (settings.get("FORWARDED_ALLOW_IPS") or "").split(",")}:
        raise ValueError("FORWARDED_ALLOW_IPS deve listar apenas proxies verificados.")
    limits = AnalysisLimits(Limits.from_settings(settings))
    location = database_path or Path(settings.get("YOUPULSE_DB_PATH") or "youpulse.sqlite3")
    repository = AnalysisRepository(_BACKEND / location)
    ai_file_values = {} if public_demo else file_values
    ai = ai_service if ai_service is not None else AIService.from_environment(ai_file_values)
    if public_demo and ai.api_key and ai.model:
        try:
            provider_url = urlsplit(ai.base_url)
            safe_url = provider_url.scheme == "https" and provider_url.hostname and not any(
                (provider_url.username, provider_url.password, provider_url.query, provider_url.fragment)
            )
        except ValueError:
            safe_url = False
        if not safe_url:
            raise ValueError("YOUPULSE_AI_BASE_URL deve ser uma URL HTTPS válida sem credenciais ou parâmetros.")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        repository.initialize()
        if ai_service is None:
            if ai.api_key and ai.model:
                origin = "backend/.env" if ai_file_values.get("YOUPULSE_AI_API_KEY") is not None else "ambiente do processo"
                logging.getLogger("uvicorn.error").info("IA configurada. Origem da credencial: %s.", origin)
            else:
                logging.getLogger("uvicorn.error").info("IA desativada. Chave ou modelo ausente.")
        yield

    app = FastAPI(
        title="YouPulse",
        description="Inteligência que conecta sinais antes que se tornem crises.",
        lifespan=lifespan,
    )
    origins = [] if public_demo else ["http://localhost:5173"]
    origins.extend(
        origin.strip() for origin in (settings.get("YOUPULSE_CORS_ORIGINS") or "").split(",")
        if origin.strip() and origin.strip() != "*"
    )
    app.add_middleware(RequestProtection, limits=limits, origins=origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["Retry-After"],
    )
    app.add_middleware(SecurityHeaders, production=public_demo)

    @app.exception_handler(sqlite3.Error)
    async def database_error(_: Request, error: sqlite3.Error) -> JSONResponse:
        logger.error("Falha de armazenamento (%s).", type(error).__name__)
        return JSONResponse(status_code=503, content={"detail": "Armazenamento indisponível."})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        if public_demo:
            return JSONResponse(status_code=422, content={"detail": "Dados da requisição inválidos."})
        issues = [
            {key: item[key] for key in ("loc", "msg", "type")}
            for item in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": issues})

    def run_analysis(request: AnalysisRequest, scenario: Scenario | None = None) -> AnalysisResult:
        result = analyze(request.events, scenario)
        for incident in result.incidents:
            if ai.api_key and ai.model:
                if limits.reserve_provider_call():
                    delay = ai.enrich(incident)
                    if delay is not None:
                        limits.pause_provider(delay)
                else:
                    incident.ai_status = "indisponível"
        repository.save(result)
        return result

    @app.get("/")
    def project() -> dict[str, str | bool]:
        return {
            "name": "YouPulse",
            "slogan": "Inteligência que conecta sinais antes que se tornem crises.",
            "description": "Inteligência operacional preventiva para o Desafio de Inovação YouShop 2027.",
            "simulated": True,
            "docs": "/docs",
            "reset_enabled": not public_demo,
        }

    @app.get("/health")
    def health() -> dict[str, str]:
        repository.ping()
        return {"status": "ok"}

    @app.get("/scenarios", include_in_schema=False)
    @app.get("/api/scenarios")
    def list_scenarios() -> list[dict[str, str | bool]]:
        return [
            {"id": scenario.value, "name": name, "simulated": True}
            for scenario, name in SCENARIOS.items()
        ]

    @app.post("/scenarios/{scenario_id}/run", status_code=201, include_in_schema=False)
    @app.post("/api/scenarios/{scenario_id}/run", status_code=201)
    def run_scenario(scenario_id: Scenario) -> AnalysisResult:
        return run_analysis(AnalysisRequest(events=simulate(scenario_id)), scenario_id)

    @app.get("/api/events")
    def list_events(limit: PageLimit = 20, offset: PageOffset = 0) -> list[Event]:
        return repository.list_events(limit, offset)

    @app.get("/api/incidents")
    def list_incidents(limit: PageLimit = 20, offset: PageOffset = 0) -> list[IncidentRecord]:
        return repository.list_incidents(limit, offset)

    @app.get("/api/incidents/{incident_id}")
    def get_incident(incident_id: UUID) -> IncidentRecord:
        incident = repository.get_incident(incident_id)
        if incident is None:
            raise HTTPException(status_code=404, detail="Incidente não encontrado.")
        return incident

    @app.get("/api/dashboard")
    def dashboard() -> Dashboard:
        return repository.dashboard()

    @app.post("/api/analyze", status_code=201)
    def analyze_demo(request: AnalysisRequest | None = None) -> AnalysisResult:
        if public_demo and request is not None:
            raise HTTPException(status_code=403, detail="A demonstração pública aceita apenas os cenários disponíveis.")
        if request is None:
            request = AnalysisRequest(events=repository.latest_events())
        return run_analysis(request)

    @app.post("/api/reset", status_code=204)
    def reset() -> Response:
        if public_demo:
            raise HTTPException(status_code=403, detail="A limpeza de dados está desativada na demonstração pública.")
        repository.reset()
        return Response(status_code=204)

    @app.post("/analyses", status_code=201, include_in_schema=False)
    def analyze_events(request: AnalysisRequest) -> AnalysisResult:
        if public_demo:
            raise HTTPException(status_code=403, detail="A demonstração pública aceita apenas os cenários disponíveis.")
        return run_analysis(request)

    @app.get("/analyses")
    def list_analyses(
        limit: PageLimit = 20,
        offset: PageOffset = 0,
    ) -> list[AnalysisSummary]:
        return repository.list(limit, offset)

    @app.get("/analyses/{analysis_id}")
    def get_analysis(analysis_id: UUID) -> AnalysisResult:
        result = repository.get(analysis_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Análise não encontrada.")
        return result

    return app


app = create_app()
