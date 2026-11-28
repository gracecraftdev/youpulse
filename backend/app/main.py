import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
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
from .simulator import SCENARIOS, simulate


_BACKEND = Path(__file__).resolve().parents[1]
logger = logging.getLogger(__name__)
PageLimit = Annotated[int, Query(ge=1, le=100)]
PageOffset = Annotated[int, Query(ge=0, le=1_000_000_000)]


def create_app(database_path: Path | None = None, ai_service: AIService | None = None) -> FastAPI:
    file_values = dotenv_values(_BACKEND / ".env")
    location = database_path or Path(os.getenv("YOUPULSE_DB_PATH", file_values.get("YOUPULSE_DB_PATH")) or "youpulse.sqlite3")
    repository = AnalysisRepository(_BACKEND / location)
    ai = ai_service if ai_service is not None else AIService.from_environment(file_values)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        repository.initialize()
        if ai_service is None:
            if ai.api_key and ai.model:
                origin = "backend/.env" if file_values.get("YOUPULSE_AI_API_KEY") is not None else "ambiente do processo"
                logging.getLogger("uvicorn.error").info("IA configurada. Origem da credencial: %s.", origin)
            else:
                logging.getLogger("uvicorn.error").info("IA desativada. Chave ou modelo ausente.")
        yield

    app = FastAPI(
        title="YouPulse",
        description="Inteligência que conecta sinais antes que se tornem crises.",
        lifespan=lifespan,
    )
    origins = ["http://localhost:5173"]
    origins.extend(
        origin.strip() for origin in (os.getenv("YOUPULSE_CORS_ORIGINS", file_values.get("YOUPULSE_CORS_ORIGINS")) or "").split(",")
        if origin.strip() and origin.strip() != "*"
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(sqlite3.Error)
    async def database_error(_: Request, error: sqlite3.Error) -> JSONResponse:
        logger.error("Falha de armazenamento (%s).", type(error).__name__)
        return JSONResponse(status_code=503, content={"detail": "Armazenamento indisponível."})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        issues = [
            {key: item[key] for key in ("loc", "msg", "type")}
            for item in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": issues})

    def run_analysis(request: AnalysisRequest, scenario: Scenario | None = None) -> AnalysisResult:
        result = analyze(request.events, scenario)
        for incident in result.incidents:
            ai.enrich(incident)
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
        if request is None:
            request = AnalysisRequest(events=repository.latest_events())
        return run_analysis(request)

    @app.post("/api/reset", status_code=204)
    def reset(request: Request) -> Response:
        origin = request.headers.get("origin")
        if origin is not None and origin not in origins:
            raise HTTPException(status_code=403, detail="Origem não permitida.")
        repository.reset()
        return Response(status_code=204)

    @app.post("/analyses", status_code=201, include_in_schema=False)
    def analyze_events(request: AnalysisRequest) -> AnalysisResult:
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
