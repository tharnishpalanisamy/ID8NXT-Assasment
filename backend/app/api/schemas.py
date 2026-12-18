"""Public response schemas for the usage API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LatencyCoverageResponse(ResponseModel):
    available_observations: int
    expected_observations: int
    missing_observations: int


class OverallResponse(ResponseModel):
    total_requests: int
    total_errors: int
    weighted_error_rate: float | None
    total_valid_usage_cost: float
    negative_cost_adjustments: float
    average_daily_p95_ms: float | None
    latency_coverage: LatencyCoverageResponse


class ServiceAnalyticsResponse(ResponseModel):
    normalized_service: str
    total_requests: int
    total_errors: int
    weighted_error_rate: float | None
    average_daily_p95_ms: float | None
    maximum_daily_p95_ms: int | None
    valid_usage_cost: float
    negative_cost_adjustments: float
    observed_days: int
    latency_coverage: LatencyCoverageResponse


class ServiceListResponse(ResponseModel):
    services: list[ServiceAnalyticsResponse]
    service_name_collision_warnings: list[dict[str, Any]]


class UsageRecordResponse(ResponseModel):
    date: str
    service: str
    region: str
    requests: int
    errors: int
    p95_ms: int | None
    cost_usd: float


class UsageListResponse(ResponseModel):
    records: list[UsageRecordResponse]


class AlertResponse(ResponseModel):
    kind: str
    normalized_service: str
    date: str
    message: str
    details: dict[str, Any]


class AlertListResponse(ResponseModel):
    alerts: list[AlertResponse]


class DataQualityResponse(ResponseModel):
    source_available: bool
    source_status: Literal["available", "unavailable"]
    validation_issues: list[dict[str, Any]]
    excluded_duplicates: list[dict[str, Any]]
    service_name_collisions: list[dict[str, Any]]
    null_latency_records: list[dict[str, Any]]
    negative_cost_records: list[dict[str, Any]]
    missing_observations: list[dict[str, str]]


class OverviewResponse(ResponseModel):
    overall: OverallResponse | None
    data_quality: DataQualityResponse
