from datetime import UTC, datetime, timedelta

from .models import Event, Metric, Scenario


SCENARIOS = {
    Scenario.CHECKOUT: "Falha no checkout",
    Scenario.TRACKING: "Falha no rastreamento",
    Scenario.DELIVERY: "Problemas de entrega",
    Scenario.NORMAL: "Operação normal",
}

# Cada observação compara um período fictício com um período de referência equivalente.
_SCENARIO_METRICS = {
    Scenario.CHECKOUT: [
        (Metric.PAYMENT_ERRORS, 48, 5),
        (Metric.CONVERSION, 260, 500),
        (Metric.BUYER_COMPLAINTS, 25, 4),
        (Metric.COMMISSIONS, 31, 65),
    ],
    Scenario.TRACKING: [
        (Metric.SALES, 103, 100),
        (Metric.MISSING_ATTRIBUTIONS, 24, 2),
        (Metric.CREATOR_COMPLAINTS, 13, 2),
        (Metric.FINANCIAL_MISMATCHES, 21, 1),
    ],
    Scenario.DELIVERY: [
        (Metric.LATE_DELIVERIES, 33, 6),
        (Metric.BUYER_COMPLAINTS, 16, 4),
        (Metric.REFUNDS, 11, 2),
        (Metric.AFFECTED_PRODUCERS, 6, 1),
    ],
    Scenario.NORMAL: [
        (Metric.PAYMENT_ERRORS, 6, 5),
        (Metric.CONVERSION, 490, 500),
        (Metric.BUYER_COMPLAINTS, 5, 4),
        (Metric.COMMISSIONS, 64, 65),
        (Metric.SALES, 102, 100),
        (Metric.MISSING_ATTRIBUTIONS, 2, 2),
        (Metric.CREATOR_COMPLAINTS, 3, 2),
        (Metric.FINANCIAL_MISMATCHES, 1, 1),
        (Metric.LATE_DELIVERIES, 7, 6),
        (Metric.REFUNDS, 2, 2),
        (Metric.AFFECTED_PRODUCERS, 1, 1),
    ],
}


def simulate(scenario: Scenario) -> list[Event]:
    metrics = _SCENARIO_METRICS[scenario]
    start = datetime.now(UTC) - timedelta(minutes=5 * (len(metrics) - 1))
    return [
        Event(
            scope="loja_demo",
            observed_at=start + timedelta(minutes=5 * index),
            metric=metric,
            value=value,
            baseline=baseline,
            volume=5_000 if metric == Metric.CONVERSION else None,
        )
        for index, (metric, value, baseline) in enumerate(metrics)
    ]
