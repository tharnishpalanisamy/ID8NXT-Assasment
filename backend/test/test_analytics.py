import unittest

from app.services.analytics import calculate_analytics
from app.services.data_cleaner import clean_usage_data


def row(**overrides):
    record = {
        "date": "2026-10-01",
        "service": "auth-api",
        "region": "ap-south-1",
        "requests": 100,
        "errors": 1,
        "p95_ms": 100,
        "cost_usd": 10.0,
    }
    record.update(overrides)
    return record


class AnalyticsTests(unittest.TestCase):
    def test_overall_and_daily_kpi_formulas_are_weighted_and_separated(self):
        result = calculate_analytics(clean_usage_data([
            row(requests=100, errors=10, cost_usd=10, p95_ms=100),
            row(date="2026-10-02", service="ledger", requests=300, errors=6, cost_usd=-2, p95_ms=300),
        ]))
        overall = result.overall
        self.assertEqual(overall.total_requests, 400)
        self.assertEqual(overall.total_errors, 16)
        self.assertAlmostEqual(overall.weighted_error_rate, 0.04)
        self.assertEqual(overall.total_valid_usage_cost, 10)
        self.assertEqual(overall.negative_cost_adjustments, -2)
        self.assertEqual(overall.average_daily_p95_ms, 200)
        self.assertEqual(overall.latency_coverage.available_observations, 2)
        self.assertEqual(overall.latency_coverage.expected_observations, 4)
        self.assertEqual(overall.latency_coverage.missing_observations, 2)
        self.assertEqual(result.daily_trends[1].valid_usage_cost, 0)
        self.assertEqual(result.daily_trends[1].negative_cost_adjustments, -2)

    def test_missing_latency_is_not_zero_and_coverage_is_reported(self):
        cleaned = clean_usage_data([
            row(p95_ms=None),
            row(service="ledger", date="2026-10-01", p95_ms=200),
            row(date="2026-10-02", p95_ms=300),
        ])
        result = calculate_analytics(cleaned)
        self.assertEqual(result.overall.average_daily_p95_ms, 250)
        self.assertEqual(result.overall.latency_coverage.available_observations, 2)
        self.assertEqual(result.overall.latency_coverage.expected_observations, 4)
        self.assertEqual(result.services["auth-api"].latency_coverage.expected_observations, 2)
        self.assertEqual(result.services["auth-api"].latency_coverage.missing_observations, 1)
        self.assertEqual(result.daily_trends[0].latency_coverage.expected_observations, 2)
        self.assertEqual(result.daily_trends[0].latency_coverage.missing_observations, 1)

    def test_service_aggregation_and_collision_warning_are_exposed(self):
        cleaned = clean_usage_data([
            row(requests=100, errors=1, p95_ms=100, cost_usd=5),
            row(service="Auth-API", date="2026-10-02", requests=300, errors=9, p95_ms=500, cost_usd=7),
        ])
        result = calculate_analytics(cleaned)
        service = result.services["auth-api"]
        self.assertEqual(service.total_requests, 400)
        self.assertEqual(service.total_errors, 10)
        self.assertAlmostEqual(service.weighted_error_rate, 0.025)
        self.assertEqual(service.average_daily_p95_ms, 300)
        self.assertEqual(service.maximum_daily_p95_ms, 500)
        self.assertEqual(service.valid_usage_cost, 12)
        self.assertEqual(service.observed_days, 2)
        self.assertEqual(len(result.service_name_collision_warnings), 1)

    def test_threshold_and_deterioration_alerts_compare_previous_observation(self):
        result = calculate_analytics(clean_usage_data([
            row(date="2026-10-01", requests=1000, errors=10, p95_ms=100),
            row(date="2026-10-03", requests=1000, errors=16, p95_ms=120),
            row(date="2026-10-04", requests=1000, errors=17, p95_ms=600),
        ]))
        alerts = result.alerts
        deterioration = [alert for alert in alerts if alert.kind == "deterioration"]
        self.assertEqual([alert.details["previous_date"] for alert in deterioration], ["2026-10-01", "2026-10-03"])
        self.assertEqual(sum(alert.kind == "error_rate_threshold" for alert in alerts), 2)
        self.assertEqual(sum(alert.kind == "latency_threshold" for alert in alerts), 1)
        self.assertIn("error_rate", deterioration[0].details["changes"])
        self.assertIn("p95_ms", deterioration[0].details["changes"])

    def test_empty_dataset_is_safe(self):
        result = calculate_analytics(clean_usage_data([]))
        self.assertEqual(result.overall.total_requests, 0)
        self.assertEqual(result.overall.total_errors, 0)
        self.assertIsNone(result.overall.weighted_error_rate)
        self.assertIsNone(result.overall.average_daily_p95_ms)
        self.assertEqual(result.overall.total_valid_usage_cost, 0)
        self.assertEqual(result.overall.latency_coverage.available_observations, 0)
        self.assertEqual(result.overall.latency_coverage.expected_observations, 0)
        self.assertEqual(result.services, {})
        self.assertEqual(result.daily_trends, [])
        self.assertEqual(result.alerts, [])

    def test_deterioration_threshold_edges_do_not_alert(self):
        result = calculate_analytics(clean_usage_data([
            row(date="2026-10-01", requests=1000, errors=10, p95_ms=100),
            row(date="2026-10-02", requests=1000, errors=14, p95_ms=119),
        ]))
        self.assertFalse(any(alert.kind == "deterioration" for alert in result.alerts))


if __name__ == "__main__":
    unittest.main()
