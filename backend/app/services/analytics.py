"""Read-only operational analytics over cleaner-produced usage data."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from .data_cleaner import CleanedUsageData


@dataclass(frozen=True)
class LatencyCoverage:
    available_observations: int
    expected_observations: int
    missing_observations: int


@dataclass(frozen=True)
class OverallAnalytics:
    total_requests: int
    total_errors: int
    weighted_error_rate: float | None
    total_valid_usage_cost: float
    negative_cost_adjustments: float
    average_daily_p95_ms: float | None
    latency_coverage: LatencyCoverage


@dataclass(frozen=True)
class ServiceAnalytics:
    normalized_service: str
    total_requests: int
    total_errors: int
    weighted_error_rate: float | None
    average_daily_p95_ms: float | None
    maximum_daily_p95_ms: int | None
    valid_usage_cost: float
    negative_cost_adjustments: float
    observed_days: int
    latency_coverage: LatencyCoverage


@dataclass(frozen=True)
class DailyTrend:
    date: str
    requests: int
    errors: int
    weighted_error_rate: float | None
    valid_usage_cost: float
    negative_cost_adjustments: float
    average_available_daily_p95_ms: float | None
    latency_coverage: LatencyCoverage


@dataclass(frozen=True)
class OperationalAlert:
    kind: str
    normalized_service: str
    date: str
    message: str
    details: dict[str, Any]


@dataclass(frozen=True)
class AnalyticsResult:
    overall: OverallAnalytics
    services: dict[str, ServiceAnalytics]
    daily_trends: list[DailyTrend]
    alerts: list[OperationalAlert]
    service_name_collision_warnings: list[dict[str, Any]]


def _ratio(errors: int, requests: int) -> float | None:
    return errors / requests if requests else None


def _mean(values: list[int]) -> float | None:
    return sum(values) / len(values) if values else None


def _coverage(available: int, expected: int) -> LatencyCoverage:
    return LatencyCoverage(
        available_observations=available,
        expected_observations=expected,
        missing_observations=max(expected - available, 0),
    )


def calculate_analytics(data: CleanedUsageData) -> AnalyticsResult:
    """Calculate operational summaries without mutating cleaner output.

    Expected latency observations are one per service/date combination in the
    dataset's observed date range. For a daily trend, the expectation is one
    observation per service represented in the dataset. A p95 average here is
    only a descriptive mean of reported daily p95 values, never a combined p95.
    """
    rows = data.records
    services = sorted({str(row["normalized_service"]) for row in rows})
    dates = sorted({str(row["date"]) for row in rows})
    expected_overall = len(services) * len(dates)

    by_service: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_service[str(row["normalized_service"])].append(row)
        by_date[str(row["date"])].append(row)

    service_results: dict[str, ServiceAnalytics] = {}
    alerts: list[OperationalAlert] = []
    for service in services:
        service_rows = sorted(by_service[service], key=lambda row: row["date"])
        requests = sum(row["requests"] for row in service_rows)
        errors = sum(row["errors"] for row in service_rows)
        latencies = [row["p95_ms"] for row in service_rows if row["p95_ms"] is not None]
        service_results[service] = ServiceAnalytics(
            normalized_service=service,
            total_requests=requests,
            total_errors=errors,
            weighted_error_rate=_ratio(errors, requests),
            average_daily_p95_ms=_mean(latencies),
            maximum_daily_p95_ms=max(latencies) if latencies else None,
            valid_usage_cost=sum(float(row["cost_usd"]) for row in service_rows if row["cost_usd"] >= 0),
            negative_cost_adjustments=sum(float(row["cost_usd"]) for row in service_rows if row["cost_usd"] < 0),
            observed_days=len({row["date"] for row in service_rows}),
            latency_coverage=_coverage(len(latencies), len(dates)),
        )

        previous: dict[str, Any] | None = None
        for row in service_rows:
            day = str(row["date"])
            rate = _ratio(row["errors"], row["requests"])
            if rate is not None and rate > 0.01:
                alerts.append(OperationalAlert(
                    kind="error_rate_threshold",
                    normalized_service=service,
                    date=day,
                    message="Daily error rate is above 1%.",
                    details={"error_rate": rate, "threshold": 0.01},
                ))
            latency = row["p95_ms"]
            if latency is not None and latency > 500:
                alerts.append(OperationalAlert(
                    kind="latency_threshold",
                    normalized_service=service,
                    date=day,
                    message="Daily p95 latency is above 500 ms.",
                    details={"p95_ms": latency, "threshold_ms": 500},
                ))

            if previous is not None:
                previous_rate = _ratio(previous["errors"], previous["requests"])
                previous_latency = previous["p95_ms"]
                changes: dict[str, Any] = {}
                if rate is not None and previous_rate is not None and rate - previous_rate >= 0.005:
                    changes["error_rate"] = {
                        "previous": previous_rate,
                        "current": rate,
                        "increase_percentage_points": (rate - previous_rate) * 100,
                    }
                if (
                    latency is not None
                    and previous_latency is not None
                    and previous_latency > 0
                    and latency >= previous_latency * 1.2
                ):
                    changes["p95_ms"] = {
                        "previous": previous_latency,
                        "current": latency,
                        "increase_percent": (latency - previous_latency) / previous_latency * 100,
                    }
                if changes:
                    alerts.append(OperationalAlert(
                        kind="deterioration",
                        normalized_service=service,
                        date=day,
                        message="Service metrics deteriorated compared with the previous observed date.",
                        details={"previous_date": previous["date"], "changes": changes},
                    ))
            previous = row

    daily_trends: list[DailyTrend] = []
    for day in dates:
        day_rows = by_date[day]
        requests = sum(row["requests"] for row in day_rows)
        errors = sum(row["errors"] for row in day_rows)
        latencies = [row["p95_ms"] for row in day_rows if row["p95_ms"] is not None]
        daily_trends.append(DailyTrend(
            date=day,
            requests=requests,
            errors=errors,
            weighted_error_rate=_ratio(errors, requests),
            valid_usage_cost=sum(float(row["cost_usd"]) for row in day_rows if row["cost_usd"] >= 0),
            negative_cost_adjustments=sum(float(row["cost_usd"]) for row in day_rows if row["cost_usd"] < 0),
            average_available_daily_p95_ms=_mean(latencies),
            latency_coverage=_coverage(len(latencies), len(services)),
        ))

    all_latencies = [row["p95_ms"] for row in rows if row["p95_ms"] is not None]
    overall_requests = sum(row["requests"] for row in rows)
    overall_errors = sum(row["errors"] for row in rows)
    return AnalyticsResult(
        overall=OverallAnalytics(
            total_requests=overall_requests,
            total_errors=overall_errors,
            weighted_error_rate=_ratio(overall_errors, overall_requests),
            total_valid_usage_cost=sum(float(row["cost_usd"]) for row in rows if row["cost_usd"] >= 0),
            negative_cost_adjustments=sum(float(row["cost_usd"]) for row in rows if row["cost_usd"] < 0),
            average_daily_p95_ms=_mean(all_latencies),
            latency_coverage=_coverage(len(all_latencies), expected_overall),
        ),
        services=service_results,
        daily_trends=daily_trends,
        alerts=alerts,
        service_name_collision_warnings=deepcopy(data.quality.service_name_collisions),
    )
