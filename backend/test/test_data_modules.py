import json
import tempfile
import unittest
from pathlib import Path

from app.services.data_cleaner import clean_usage_data
from app.services.data_loader import load_usage_data


def row(**overrides):
    record = {
        "date": "2026-10-01",
        "service": "auth-api",
        "region": "ap-south-1",
        "requests": 100,
        "errors": 2,
        "p95_ms": 50,
        "cost_usd": 1.25,
    }
    record.update(overrides)
    return record


class DataModuleTests(unittest.TestCase):
    def test_loader_reads_json_and_handles_missing_or_invalid_files(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp_dir:
            path = Path(temp_dir) / "usage.json"
            path.write_text(json.dumps([row()]), encoding="utf-8")
            self.assertEqual(load_usage_data(path), [row()])
            with self.assertRaises(FileNotFoundError):
                load_usage_data(Path(temp_dir) / "missing.json")
            path.write_text("{invalid", encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                load_usage_data(path)

    def test_exact_duplicate_is_excluded(self):
        result = clean_usage_data([row(), row()])
        self.assertEqual(len(result.records), 1)
        self.assertEqual(
            result.quality.excluded_duplicates,
            [{"row_index": 1, "duplicate_of_row_index": 0}],
        )

    def test_normalized_names_are_separate_and_collisions_are_flagged(self):
        result = clean_usage_data([row(), row(service="Auth-API", date="2026-10-02")])
        self.assertEqual(result.records[0]["service"], "auth-api")
        self.assertEqual(result.records[1]["service"], "Auth-API")
        self.assertEqual({entry["normalized_service"] for entry in result.records}, {"auth-api"})
        self.assertEqual(
            result.quality.service_name_collisions,
            [{"normalized_service": "auth-api", "original_names": ["Auth-API", "auth-api"]}],
        )

    def test_null_latency_is_preserved_and_reported(self):
        result = clean_usage_data([row(p95_ms=None)])
        self.assertIsNone(result.records[0]["p95_ms"])
        self.assertEqual(len(result.quality.null_latency_records), 1)

    def test_negative_cost_is_separated_from_ordinary_cost_rows(self):
        result = clean_usage_data([row(cost_usd=-3.5), row(date="2026-10-02")])
        self.assertEqual(len(result.records), 2)
        self.assertEqual(len(result.negative_cost_records), 1)
        self.assertEqual(result.negative_cost_records[0]["cost_usd"], -3.5)
        self.assertEqual(len(result.ordinary_usage_cost_records), 1)
        self.assertEqual(len(result.quality.negative_cost_records), 1)

    def test_missing_service_date_observations_are_reported(self):
        result = clean_usage_data(
            [row(date="2026-10-01"), row(service="ledger", date="2026-10-02")]
        )
        self.assertEqual(
            result.quality.missing_observations,
            [
                {"date": "2026-10-01", "normalized_service": "ledger"},
                {"date": "2026-10-02", "normalized_service": "auth-api"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
