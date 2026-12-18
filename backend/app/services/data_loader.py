"""Read the service usage JSON dataset without changing its source file."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_usage_data(path: str | Path) -> list[dict[str, Any]]:
    """Load a JSON array of objects from *path*.

    Raises:
        FileNotFoundError: The dataset does not exist.
        json.JSONDecodeError: The file is not valid JSON.
        ValueError: The JSON root is not an array of objects.
    """
    dataset_path = Path(path)
    with dataset_path.open("r", encoding="utf-8") as dataset_file:
        payload = json.load(dataset_file)

    if not isinstance(payload, list):
        raise ValueError("Usage dataset must be a JSON array of objects")
    if any(not isinstance(record, dict) for record in payload):
        raise ValueError("Every usage dataset entry must be a JSON object")
    return payload
