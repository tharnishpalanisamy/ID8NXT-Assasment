import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def row(**overrides):
    record = {
        "date": "2026-10-01",
        "service": "auth-api",
        "region": "ap-south-1",
        "requests": 100,
        "errors": 2,
        "p95_ms": 80,
        "cost_usd": 4.5,
    }
    record.update(overrides)
    return record


class ApiTests(unittest.TestCase):
    def test_dashboard_and_assets_are_served_by_fastapi(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            path = Path(directory) / "usage.json"
            path.write_text("[]", encoding="utf-8")
            with TestClient(create_app(path)) as client:
                page = client.get("/")
                self.assertEqual(page.status_code, 200)
                self.assertIn('/static/css/styles.css', page.text)
                self.assertIn('/static/js/api.js', page.text)
                self.assertIn('/static/js/dashboard.js', page.text)
                for asset in (
                    "/static/css/styles.css",
                    "/static/js/api.js",
                    "/static/js/dashboard.js",
                    "/static/favicon.svg",
                ):
                    self.assertEqual(client.get(asset).status_code, 200, asset)

    def test_successful_endpoints_filtering_and_public_usage_shape(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            path = Path(directory) / "usage.json"
            path.write_text(json.dumps([
                row(),
                row(date="2026-10-02", service="Auth-API", requests=50, errors=1, p95_ms=None),
                row(date="2026-10-01", service="ledger", requests=200, errors=0),
            ]), encoding="utf-8")
            with TestClient(create_app(path)) as client:
                overview = client.get("/api/overview")
                self.assertEqual(overview.status_code, 200)
                payload = overview.json()
                self.assertTrue(payload["data_quality"]["source_available"])
                self.assertEqual(payload["data_quality"]["source_status"], "available")
                self.assertEqual(payload["overall"]["total_requests"], 350)
                self.assertEqual(
                    payload["overall"]["latency_coverage"]["available_observations"], 2
                )
                self.assertEqual(len(payload["data_quality"]["service_name_collisions"]), 1)

                services = client.get("/api/services").json()
                self.assertEqual(len(services["services"]), 2)
                self.assertEqual(len(services["service_name_collision_warnings"]), 1)

                usage = client.get("/api/usage").json()["records"]
                self.assertEqual(len(usage), 3)
                self.assertTrue(all("normalized_service" not in item for item in usage))
                self.assertIsNone(usage[1]["p95_ms"])
                filtered = client.get("/api/usage", params={"service": "AUTH-api"})
                self.assertEqual(filtered.status_code, 200)
                self.assertEqual(len(filtered.json()["records"]), 2)
                self.assertEqual(filtered.json()["records"][1]["service"], "Auth-API")

                alerts = client.get("/api/alerts")
                self.assertEqual(alerts.status_code, 200)
                self.assertIsInstance(alerts.json()["alerts"], list)

    def test_unknown_service_filter_returns_404(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            path = Path(directory) / "usage.json"
            path.write_text(json.dumps([row()]), encoding="utf-8")
            with TestClient(create_app(path)) as client:
                response = client.get("/api/usage", params={"service": "unknown"})
                self.assertEqual(response.status_code, 404)

    def test_valid_empty_dataset_is_available_with_zero_metrics(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            path = Path(directory) / "empty.json"
            path.write_text("[]", encoding="utf-8")
            with TestClient(create_app(path)) as client:
                payload = client.get("/api/overview").json()
                self.assertTrue(payload["data_quality"]["source_available"])
                self.assertEqual(payload["data_quality"]["source_status"], "available")
                self.assertEqual(payload["overall"]["total_requests"], 0)
                self.assertIsNone(payload["overall"]["weighted_error_rate"])
                self.assertEqual(client.get("/api/usage").json()["records"], [])
                self.assertEqual(client.get("/api/services").json()["services"], [])
                self.assertEqual(client.get("/api/alerts").json()["alerts"], [])

    def test_missing_dataset_is_unavailable_with_null_overall(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            missing_path = Path(directory) / "missing.json"
            with TestClient(create_app(missing_path)) as client:
                payload = client.get("/api/overview").json()
                self.assertFalse(payload["data_quality"]["source_available"])
                self.assertEqual(payload["data_quality"]["source_status"], "unavailable")
                self.assertIsNone(payload["overall"])
                self.assertEqual(client.get("/api/usage").json()["records"], [])
                self.assertEqual(client.get("/api/services").json()["services"], [])
                self.assertEqual(client.get("/api/alerts").json()["alerts"], [])

    def test_malformed_dataset_remains_startup_error(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            path = Path(directory) / "invalid.json"
            path.write_text("{bad json", encoding="utf-8")
            with self.assertRaises(json.JSONDecodeError):
                with TestClient(create_app(path)):
                    pass


if __name__ == "__main__":
    unittest.main()
