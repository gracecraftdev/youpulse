from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from .models import AnalysisResult, Event, Evidence, Impact, Incident, Metric, Scenario, Severity


@dataclass(frozen=True)
class MetricRule:
    area: str
    direction: int
    minimum_delta: int


_METRICS = {
    Metric.PAYMENT_ERRORS: MetricRule("tecnologia", 1, 5),
    Metric.CONVERSION: MetricRule("vendas", -1, 100),
    Metric.BUYER_COMPLAINTS: MetricRule("atendimento", 1, 4),
    Metric.COMMISSIONS: MetricRule("creators", -1, 5),
    Metric.SALES: MetricRule("vendas", -1, 10),
    Metric.MISSING_ATTRIBUTIONS: MetricRule("tecnologia", 1, 4),
    Metric.CREATOR_COMPLAINTS: MetricRule("creators", 1, 3),
    Metric.FINANCIAL_MISMATCHES: MetricRule("financeiro", 1, 3),
    Metric.LATE_DELIVERIES: MetricRule("operações de entrega", 1, 5),
    Metric.REFUNDS: MetricRule("financeiro", 1, 3),
    Metric.AFFECTED_PRODUCERS: MetricRule("produtores", 1, 2),
}


@dataclass(frozen=True)
class IncidentRule:
    anchor: Metric
    signals: tuple[Metric, ...]
    audiences: tuple[str, ...]
    hypothesis: str
    actions: tuple[str, ...]
    impact_metric: Metric
    impact_label: str
    context: Metric | None = None


_RULES = {
    Scenario.CHECKOUT: IncidentRule(
        Metric.PAYMENT_ERRORS,
        (Metric.CONVERSION, Metric.BUYER_COMPLAINTS, Metric.COMMISSIONS),
        ("compradores", "creators"),
        "Uma instabilidade no fluxo de pagamento pode ter contribuído para a queda na conversão.",
        ("Comparar códigos de erro por meio de pagamento e verificar mudanças recentes no checkout.",
         "Revisar o fluxo de pagamento alternativo e preparar comunicação para compradores."),
        Metric.CONVERSION,
        "conversões abaixo da referência",
    ),
    Scenario.TRACKING: IncidentRule(
        Metric.MISSING_ATTRIBUTIONS,
        (Metric.CREATOR_COMPLAINTS, Metric.FINANCIAL_MISMATCHES),
        ("creators",),
        "Uma falha na vinculação entre vendas e indicações pode ter gerado divergências nas comissões.",
        ("Conferir a trilha de atribuição das vendas e reconciliar os registros de comissão.",
         "Revisar os registros divergentes antes do próximo ciclo de repasses."),
        Metric.MISSING_ATTRIBUTIONS,
        "comissões sem atribuição acima da referência",
        context=Metric.SALES,
    ),
    Scenario.DELIVERY: IncidentRule(
        Metric.LATE_DELIVERIES,
        (Metric.BUYER_COMPLAINTS, Metric.REFUNDS, Metric.AFFECTED_PRODUCERS),
        ("compradores", "produtores"),
        "Um gargalo de expedição ou transporte pode estar associado aos atrasos e reembolsos.",
        ("Localizar pedidos em risco por produtor e transportadora.",
         "Atualizar as previsões de entrega e avisar compradores e produtores afetados."),
        Metric.LATE_DELIVERIES,
        "entregas atrasadas acima da referência",
    ),
}

_WINDOW = timedelta(minutes=60)
_SEVERITIES = tuple(Severity)


def inspect_event(event: Event) -> Evidence:
    rule = _METRICS[event.metric]
    delta = event.value - event.baseline
    threshold = max(rule.minimum_delta, (event.baseline + 4) // 5)
    return Evidence(
        event_id=event.id,
        metric=event.metric,
        observed_at=event.observed_at,
        area=rule.area,
        value=event.value,
        baseline=event.baseline,
        delta=delta,
        threshold=threshold,
        anomalous=delta * rule.direction >= threshold,
    )


def _severity(signals: list[Evidence]) -> Severity:
    areas = {signal.area for signal in signals}
    if len(areas) >= 4 and sum(abs(signal.delta) >= 2 * signal.threshold for signal in signals) >= 3:
        return Severity.CRITICAL
    if len(areas) >= 3:
        return Severity.HIGH
    return Severity.MODERATE


def _correlate(rule: IncidentRule, observations: list[Evidence]) -> list[Evidence]:
    relevant = {rule.anchor, *rule.signals, rule.context}
    candidates = [item for item in observations if item.metric in relevant]
    best: list[Evidence] = []
    best_score = (0, 0, 0.0)
    for start in candidates:
        window: dict[Metric, Evidence] = {}
        for item in candidates:
            if not timedelta(0) <= item.observed_at - start.observed_at <= _WINDOW:
                continue
            if item.metric == rule.context:
                if item.value > 0:
                    window[item.metric] = item
            elif item.anomalous:
                previous = window.get(item.metric)
                if previous is None or abs(item.delta) >= abs(previous.delta):
                    window[item.metric] = item
        signals = [item for item in window.values() if item.metric != rule.context]
        if rule.anchor not in window or len({item.area for item in signals}) < 2:
            continue
        score = (
            _SEVERITIES.index(_severity(signals)),
            len(window),
            sum(abs(item.delta) / item.threshold for item in signals),
        )
        if score >= best_score:
            best = sorted(window.values(), key=lambda item: item.observed_at)
            best_score = score
    return best


def _impact(rule: IncidentRule, evidence: list[Evidence], events: dict[UUID, Event]) -> Impact | None:
    signal = next((item for item in evidence if item.metric == rule.impact_metric), None)
    if signal is None:
        return None
    quantity = abs(signal.delta)
    method = "Diferença entre a contagem observada e a referência no período do evento."
    if signal.metric == Metric.CONVERSION:
        volume = events[signal.event_id].volume
        if volume is None:
            return None
        quantity = round(volume * quantity / 10_000)
        method = "Volume de sessões observado multiplicado pela queda na taxa de conversão."
    return Impact(metric=rule.impact_label, quantity=quantity, method=method, event_id=signal.event_id)


def analyze(events: list[Event], scenario: Scenario | None = None) -> AnalysisResult:
    by_scope: dict[str, list[Evidence]] = {}
    event_index = {event.id: event for event in events}
    anomalies = []
    for event in sorted(events, key=lambda item: (item.observed_at, item.id)):
        evidence = inspect_event(event)
        by_scope.setdefault(event.scope, []).append(evidence)
        if evidence.anomalous:
            anomalies.append(evidence)

    incidents = []
    for scope, observations in by_scope.items():
        for kind, rule in _RULES.items():
            evidence = _correlate(rule, observations)
            if evidence:
                signals = [item for item in evidence if item.metric != rule.context]
                incidents.append(Incident(
                    kind=kind,
                    scope=scope,
                    severity=_severity(signals),
                    evidence=evidence,
                    affected_areas=sorted({item.area for item in evidence}),
                    affected_audiences=list(rule.audiences),
                    possible_cause=rule.hypothesis,
                    preventive_actions=list(rule.actions),
                    impact=_impact(rule, evidence, event_index),
                ))

    incidents.sort(key=lambda item: _SEVERITIES.index(item.severity), reverse=True)
    if incidents:
        severity = incidents[0].severity
        summary = "Foram identificados sinais correlacionados. As causas são hipóteses para investigação."
    elif anomalies:
        severity = Severity.LOW
        summary = "Há anomalias isoladas, com evidências insuficientes para abrir um incidente."
    else:
        severity = Severity.NORMAL
        summary = (
            "As métricas observadas estão dentro dos limiares. Nenhum incidente identificado."
            if events else "Nenhum evento recebido. Evidências insuficientes para avaliar a operação."
        )

    return AnalysisResult(
        created_at=datetime.now(UTC),
        scenario=scenario,
        severity=severity,
        summary=summary,
        anomalies=anomalies,
        incidents=incidents,
        events=events,
    )
