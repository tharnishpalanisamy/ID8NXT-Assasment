"""Thin API route handlers backed by startup-prepared application state."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from ..services.data_cleaner import normalize_service_name
from .schemas import (
    AlertListResponse,
    OverviewResponse,
    ServiceListResponse,
    UsageListResponse,
)


router = APIRouter(prefix="/api")


@router.get("/overview", response_model=OverviewResponse)
def get_overview(request: Request) -> dict[str, Any]:
    state = request.app.state
    quality = state.cleaned_data.quality
    return {
        "overall": state.analytics.overall if state.source_available else None,
        "data_quality": {
            "source_available": state.source_available,
            "source_status": "available" if state.source_available else "unavailable",
            "validation_issues": quality.validation_issues,
            "excluded_duplicates": quality.excluded_duplicates,
            "service_name_collisions": quality.service_name_collisions,
            "null_latency_records": quality.null_latency_records,
            "negative_cost_records": quality.negative_cost_records,
            "missing_observations": quality.missing_observations,
        },
    }


@router.get("/services", response_model=ServiceListResponse)
def get_services(request: Request) -> dict[str, Any]:
    analytics = request.app.state.analytics
    return {
        "services": list(analytics.services.values()) if analytics is not None else [],
        "service_name_collision_warnings": (
            analytics.service_name_collision_warnings if analytics is not None else []
        ),
    }


@router.get("/usage", response_model=UsageListResponse)
def get_usage(
    request: Request,
    service: str | None = Query(default=None, min_length=1),
) -> dict[str, Any]:
    records = request.app.state.cleaned_data.records
    if service is not None:
        normalized = normalize_service_name(service)
        available = {record["normalized_service"] for record in records}
        if normalized not in available:
            raise HTTPException(status_code=404, detail=f"Unknown service: {service}")
        records = [record for record in records if record["normalized_service"] == normalized]

    public_records = [
        {field: value for field, value in record.items() if field != "normalized_service"}
        for record in records
    ]
    return {"records": public_records}


@router.get("/alerts", response_model=AlertListResponse)
def get_alerts(request: Request) -> dict[str, Any]:
    analytics = request.app.state.analytics
    return {"alerts": analytics.alerts if analytics is not None else []}
