from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, Field, computed_field, model_validator


class Scenario(StrEnum):
    CHECKOUT = "checkout"
    TRACKING = "tracking"
    DELIVERY = "delivery"
    NORMAL = "normal"


class Severity(StrEnum):
    NORMAL = "normal"
    LOW = "baixo"
    MODERATE = "moderado"
    HIGH = "alto"
    CRITICAL = "crítico"


class Metric(StrEnum):
    PAYMENT_ERRORS = "erros_pagamento"
    CONVERSION = "conversao"
    BUYER_COMPLAINTS = "reclamacoes_compradores"
    COMMISSIONS = "comissoes_creators"
    SALES = "vendas_concluidas"
    MISSING_ATTRIBUTIONS = "comissoes_sem_atribuicao"
    CREATOR_COMPLAINTS = "reclamacoes_creators"
    FINANCIAL_MISMATCHES = "divergencias_financeiras"
    LATE_DELIVERIES = "entregas_atrasadas"
    REFUNDS = "solicitacoes_reembolso"
    AFFECTED_PRODUCERS = "produtores_afetados"


Count = Annotated[int, Field(ge=0, le=1_000_000_000, strict=True)]


class Event(BaseModel, extra="forbid"):
    id: UUID = Field(default_factory=uuid4)
    scope: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    observed_at: AwareDatetime
    metric: Metric
    value: Count
    baseline: Count
    volume: Count | None = None
    simulated: Literal[True] = True

    @model_validator(mode="after")
    def validate_metric(self) -> Self:
        if self.metric == Metric.CONVERSION and max(self.value, self.baseline) > 10_000:
            raise ValueError("Conversão em pontos-base deve estar entre 0 e 10000.")
        if self.volume is not None and (self.metric != Metric.CONVERSION or self.volume == 0):
            raise ValueError("Use volume positivo apenas para eventos de conversão.")
        return self


class AnalysisRequest(BaseModel, extra="forbid"):
    events: list[Event] = Field(max_length=200)

    @model_validator(mode="after")
    def validate_event_ids(self) -> Self:
        if len({event.id for event in self.events}) != len(self.events):
            raise ValueError("IDs dos eventos devem ser únicos na análise.")
        return self


class Evidence(BaseModel):
    event_id: UUID
    metric: Metric
    observed_at: AwareDatetime
    area: str
    value: Count
    baseline: Count
    delta: int
    threshold: int
    anomalous: bool


class SupportedFinding(BaseModel, extra="forbid"):
    text: str = Field(min_length=1, max_length=500, pattern=r"\S")
    event_ids: list[UUID] = Field(min_length=1, max_length=10)


class AIInsight(BaseModel, extra="forbid"):
    interpretation: SupportedFinding
    possible_causes: list[SupportedFinding] = Field(min_length=1, max_length=3)
    preventive_actions: list[SupportedFinding] = Field(min_length=1, max_length=3)


class Impact(BaseModel):
    metric: str
    quantity: int
    method: str
    event_id: UUID


class Incident(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    kind: Scenario
    scope: str
    severity: Severity
    evidence: list[Evidence]
    affected_areas: list[str]
    affected_audiences: list[str]
    possible_cause: str
    preventive_actions: list[str]
    impact: Impact | None
    ai_status: Literal["aplicada", "desativada", "indisponível"] = "desativada"
    ai_insight: AIInsight | None = None
    review_status: Literal["pendente"] = "pendente"

    @computed_field
    @property
    def analysis_method(self) -> Literal["regras", "híbrida"]:
        return "híbrida" if self.ai_status == "aplicada" and self.ai_insight is not None else "regras"


class IncidentRecord(Incident):
    analysis_id: UUID
    simulated: Literal[True] = True


class AnalysisResult(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    created_at: AwareDatetime
    scenario: Scenario | None = None
    simulated: Literal[True] = True
    severity: Severity
    summary: str
    anomalies: list[Evidence]
    incidents: list[Incident]
    events: list[Event]

    @computed_field
    @property
    def analysis_method(self) -> Literal["regras", "híbrida"]:
        return "híbrida" if any(incident.analysis_method == "híbrida" for incident in self.incidents) else "regras"


class AnalysisSummary(BaseModel):
    id: UUID
    created_at: AwareDatetime
    scenario: Scenario | None
    simulated: Literal[True] = True
    severity: Severity
    summary: str


class Dashboard(BaseModel):
    simulated: Literal[True] = True
    total_events: int
    total_incidents: int
    total_analyses: int
    total_simulations: int
    incidents_by_severity: dict[Severity, int]
    latest_analysis: AnalysisSummary | None
