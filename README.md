# Sigmatic

> Zero-dependency real-time metric aggregation, rolling quantile estimation, and threshold alert policy engine for Python 3.12.

Sigmatic provides standard-library-only telemetry primitives for collecting application metrics, computing rolling window quantiles (P50, P90, P95, P99), and evaluating declarative threshold alerting rules.

## Features

- **Metric Types**: Counters, Gauges, Histograms, and Sliding-Window Summaries.
- **Dimensional Labels**: Flexible key-value labeling support for multidimensional metric tagging.
- **Quantile Computation**: Deterministic percentiles (P50, P90, P95, P99) without third-party dependencies.
- **Alert Policy Engine**: Declarative threshold comparison rules across metric values, rates, and quantiles.
- **JSON Telemetry Export**: Simple, structured snapshot export for integration into existing logging or telemetry pipelines.
- **Pure Python 3.12**: Zero external dependencies, fast, thread-safe primitives.

## Quickstart

```python
from sigmatic import MetricRegistry, AlertRule, AlertEvaluator, Comparison, AlertSeverity

# Initialize metric registry
registry = MetricRegistry()

# Register metrics
counter = registry.counter("http_requests_total", description="Total HTTP requests")
summary = registry.summary("http_request_duration_seconds", description="Latency of HTTP requests")

# Record observations
counter.inc(1, labels={"method": "GET", "status": "200"})
summary.observe(0.045, labels={"path": "/api/v1/resource"})
summary.observe(0.120, labels={"path": "/api/v1/resource"})
summary.observe(0.350, labels={"path": "/api/v1/resource"})

# Evaluate alert rules
evaluator = AlertEvaluator()
evaluator.register_rule(AlertRule(
    name="HighLatencyP95",
    metric_name="http_request_duration_seconds",
    field="p95",
    operator=Comparison.GREATER_THAN,
    threshold=0.300,
    severity=AlertSeverity.WARNING,
    description="Triggered when P95 request latency exceeds 300ms."
))

alerts = evaluator.evaluate(registry.snapshot())
for alert in alerts:
    print(f"[{alert.severity.value}] {alert.rule_name}: {alert.message}")
```

## Running Tests

Execute tests via standard library unittest runner:

```bash
python -m unittest discover -v
```
