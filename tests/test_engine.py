import json
import unittest
from sigmatic.alerts import AlertEvaluator, AlertRule, AlertSeverity, Comparison
from sigmatic.engine import MetricRegistry, QuantileEstimator


class TestEngineAndAlerts(unittest.TestCase):
    def test_quantile_estimator(self):
        data = [10.0, 20.0, 30.0, 40.0, 50.0]
        p0 = QuantileEstimator.calculate_percentile(data, 0)
        p50 = QuantileEstimator.calculate_percentile(data, 50)
        p100 = QuantileEstimator.calculate_percentile(data, 100)

        self.assertEqual(p0, 10.0)
        self.assertEqual(p50, 30.0)
        self.assertEqual(p100, 50.0)

        data_even = [10.0, 20.0, 30.0, 40.0]
        p50_even = QuantileEstimator.calculate_percentile(data_even, 50)
        self.assertEqual(p50_even, 25.0)

        self.assertEqual(QuantileEstimator.calculate_percentile([], 50), 0.0)
        self.assertEqual(QuantileEstimator.calculate_percentile([42.0], 50), 42.0)

    def test_registry_metrics_and_quantiles(self):
        reg = MetricRegistry()
        summary = reg.summary("latency_seconds")
        for v in [0.01, 0.02, 0.05, 0.10, 0.20, 0.50, 1.00]:
            summary.observe(v)

        snapshot = reg.snapshot()
        self.assertEqual(len(snapshot), 1)
        snap = snapshot[0]
        self.assertIn("p50", snap)
        self.assertIn("p90", snap)
        self.assertIn("p95", snap)
        self.assertIn("p99", snap)
        self.assertGreater(snap["p99"], snap["p50"])

    def test_registry_export_json(self):
        reg = MetricRegistry()
        c = reg.counter("requests_total")
        c.inc(5)
        raw_json = reg.export_json()
        parsed = json.loads(raw_json)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["name"], "requests_total")
        self.assertEqual(parsed[0]["value"], 5.0)

    def test_type_conflict_in_registry(self):
        reg = MetricRegistry()
        reg.counter("shared_name")
        with self.assertRaises(TypeError):
            reg.gauge("shared_name")

    def test_alert_evaluator(self):
        reg = MetricRegistry()
        summary = reg.summary("http_latency")
        for v in [0.1, 0.2, 0.3, 0.4, 0.9]:
            summary.observe(v, labels={"service": "payment"})

        gauge = reg.gauge("active_connections")
        gauge.set(150, labels={"node": "web-1"})

        evaluator = AlertEvaluator()
        rule_latency = AlertRule(
            name="HighLatencyP90",
            metric_name="http_latency",
            field="p90",
            operator=Comparison.GREATER_THAN,
            threshold=0.5,
            severity=AlertSeverity.CRITICAL,
            labels_filter={"service": "payment"},
        )
        rule_conns = AlertRule(
            name="HighConnections",
            metric_name="active_connections",
            field="value",
            operator=Comparison.GREATER_EQUAL,
            threshold=100.0,
            severity=AlertSeverity.WARNING,
        )
        evaluator.register_rule(rule_latency)
        evaluator.register_rule(rule_conns)

        snapshot = reg.snapshot()
        alerts = evaluator.evaluate(snapshot)

        self.assertEqual(len(alerts), 2)
        rule_names = {a.rule_name for a in alerts}
        self.assertIn("HighLatencyP90", rule_names)
        self.assertIn("HighConnections", rule_names)

        evaluator.unregister_rule("HighConnections")
        alerts_after = evaluator.evaluate(snapshot)
        self.assertEqual(len(alerts_after), 1)
        self.assertEqual(alerts_after[0].rule_name, "HighLatencyP90")


if __name__ == "__main__":
    unittest.main()
