"""Validation and data-quality handling for service usage records."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence


REQUIRED_FIELDS = ("date", "service", "region", "requests", "errors", "p95_ms", "cost_usd")
_INTEGER_FIELDS = ("requests", "errors", "p95_ms")
_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


@dataclass
class DataQualityMetadata:
    """Structured findings collected while processing input records."""

    validation_issues: list[dict[str, Any]] = field(default_factory=list)
    excluded_duplicates: list[dict[str, Any]] = field(default_factory=list)
    service_name_collisions: list[dict[str, Any]] = field(default_factory=list)
    null_latency_records: list[dict[str, Any]] = field(default_factory=list)
    negative_cost_records: list[dict[str, Any]] = field(default_factory=list)
    missing_observations: list[dict[str, str]] = field(default_factory=list)


@dataclass
class CleanedUsageData:
    """Validated rows and explicit cost partitions, with quality metadata."""

    records: list[dict[str, Any]]
    ordinary_usage_cost_records: list[dict[str, Any]]
    negative_cost_records: list[dict[str, Any]]
    quality: DataQualityMetadata


def normalize_service_name(name: str) -> str:
    """Return a lowercase, trimmed service key without changing the source name."""
    return name.strip().casefold()


def _validate_record(record: Mapping[str, Any], row_index: int) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []

    def issue(field_name: str, reason: str) -> None:
        issues.append({"row_index": row_index, "field": field_name, "reason": reason})

    for field_name in REQUIRED_FIELDS:
        if field_name not in record:
            issue(field_name, "missing required field")

    for field_name in ("service", "region"):
        value = record.get(field_name)
        if field_name in record and (not isinstance(value, str) or not value.strip()):
            issue(field_name, "must be a non-empty string")

    raw_date = record.get("date")
    if "date" in record:
        if not isinstance(raw_date, str) or not _DATE_PATTERN.fullmatch(raw_date):
            issue("date", "must be a valid YYYY-MM-DD date string")
        else:
            try:
                date.fromisoformat(raw_date)
            except ValueError:
                issue("date", "must be a valid YYYY-MM-DD date string")

    for field_name in _INTEGER_FIELDS:
        value = record.get(field_name)
        if field_name not in record:
            continue
        if field_name == "p95_ms" and value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            issue(field_name, "must be an integer" + (" or null" if field_name == "p95_ms" else ""))

    if "cost_usd" in record:
        value = record["cost_usd"]
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            issue("cost_usd", "must be a number")
        else:
            try:
                if not Decimal(str(value)).is_finite():
                    issue("cost_usd", "must be a finite number")
            except (InvalidOperation, ValueError):
                issue("cost_usd", "must be a finite number")

    return issues


def _exact_record_key(record: Mapping[str, Any]) -> str:
    """Canonicalize JSON-compatible values for exact-content duplicate checks."""
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def clean_usage_data(records: Sequence[Mapping[str, Any]]) -> CleanedUsageData:
    """Validate rows, exclude exact duplicates, and record quality findings.

    Invalid rows and later exact duplicates are excluded from ``records``. A
    valid negative-cost row remains in ``records`` and is exposed separately
    from ordinary usage-cost rows. Null p95 values are retained as null.
    """
    quality = DataQualityMetadata()
    cleaned: list[dict[str, Any]] = []
    seen: dict[str, int] = {}

    for row_index, source in enumerate(records):
        if not isinstance(source, Mapping):
            quality.validation_issues.append(
                {"row_index": row_index, "field": None, "reason": "record must be an object"}
            )
            continue

        row_issues = _validate_record(source, row_index)
        quality.validation_issues.extend(row_issues)
        if row_issues:
            continue

        exact_key = _exact_record_key(source)
        if exact_key in seen:
            quality.excluded_duplicates.append(
                {"row_index": row_index, "duplicate_of_row_index": seen[exact_key]}
            )
            continue
        seen[exact_key] = row_index

        row = dict(source)
        row["normalized_service"] = normalize_service_name(row["service"])
        cleaned.append(row)
        if row["p95_ms"] is None:
            quality.null_latency_records.append(
                {"row_index": row_index, "date": row["date"], "service": row["service"], "region": row["region"]}
            )
        if Decimal(str(row["cost_usd"])) < 0:
            quality.negative_cost_records.append(
                {"row_index": row_index, "date": row["date"], "service": row["service"], "region": row["region"], "cost_usd": row["cost_usd"]}
            )

    spellings: dict[str, set[str]] = defaultdict(set)
    for row in cleaned:
        spellings[row["normalized_service"]].add(row["service"])
    quality.service_name_collisions = [
        {"normalized_service": normalized, "original_names": sorted(names)}
        for normalized, names in sorted(spellings.items())
        if len(names) > 1
    ]

    dates = sorted({row["date"] for row in cleaned})
    services = sorted({row["normalized_service"] for row in cleaned})
    observed = {(row["date"], row["normalized_service"]) for row in cleaned}
    quality.missing_observations = [
        {"date": day, "normalized_service": service}
        for day in dates
        for service in services
        if (day, service) not in observed
    ]

    negative_rows = [row for row in cleaned if Decimal(str(row["cost_usd"])) < 0]
    ordinary_rows = [row for row in cleaned if Decimal(str(row["cost_usd"])) >= 0]
    return CleanedUsageData(
        records=cleaned,
        ordinary_usage_cost_records=ordinary_rows,
        negative_cost_records=negative_rows,
        quality=quality,
    )
