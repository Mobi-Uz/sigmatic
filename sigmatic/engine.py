import json
from typing import Any, Dict, List, Optional, Sequence
from .alerts import AlertEvaluator, AlertEvent, AlertRule
from .metrics import Counter, Gauge, Histogram, MetricType, Summary


class QuantileEstimator:
    """Calculates linear interpolation percentiles over numeric series."""

    @staticmethod
    def calculate_percentile(data: Sequence[float], percentile: float) -> float:
        """Calculate quantile for percentile in range [0, 100]."""
        if not data:
            return 0.0
        if len(data) == 1:
            return data[0]

        sorted_data = sorted(data)
        if percentile <= 0:
            return sorted_data[0]
        if percentile >= 100:
            return sorted_data[-1]

        rank = (percentile / 100.0) * (len(sorted_data) - 1)
        lower_idx = int(rank)
        upper_idx = lower_idx + 1
        weight = rank - lower_idx

        if upper_idx >= len(sorted_data):
            return sorted_data[-1]

        return sorted_data[lower_idx] * (1.0 - weight) + sorted_data[upper_idx] * weight


class MetricRegistry:
    """Central registry and telemetry aggregator for application metrics."""

    def __init__(self):
        self._metrics: Dict[str, Any] = {}

    def counter(self, name: str, description: str = "") -> Counter:
        if name in self._metrics:
            m = self._metrics[name]
            if not isinstance(m, Counter):
                raise TypeError(f"Metric '{name}' exists and is not a Counter.")
            return m
        c = Counter(name, description)
        self._metrics[name] = c
        return c

    def gauge(self, name: str, description: str = "") -> Gauge:
        if name in self._metrics:
            m = self._metrics[name]
            if not isinstance(m, Gauge):
                raise TypeError(f"Metric '{name}' exists and is not a Gauge.")
            return m
        g = Gauge(name, description)
        self._metrics[name] = g
        return g

    def histogram(
        self, name: str, description: str = "", buckets: Optional[Sequence[float]] = None
    ) -> Histogram:
        if name in self._metrics:
            m = self._metrics[name]
            if not isinstance(m, Histogram):
                raise TypeError(f"Metric '{name}' exists and is not a Histogram.")
            return m
        h = Histogram(name, description, buckets)
        self._metrics[name] = h
        return h

    def summary(
        self,
        name: str,
        description: str = "",
        window_seconds: float = 60.0,
        max_samples: int = 1000,
    ) -> Summary:
        if name in self._metrics:
            m = self._metrics[name]
            if not isinstance(m, Summary):
                raise TypeError(f"Metric '{name}' exists and is not a Summary.")
            return m
        s = Summary(name, description, window_seconds, max_samples)
        self._metrics[name] = s
        return s

    def get(self, name: str) -> Optional[Any]:
        return self._metrics.get(name)

    def clear(self) -> None:
        self._metrics.clear()

    def snapshot(self) -> List[Dict[str, Any]]:
        snapshot_items: List[Dict[str, Any]] = []

        for metric in self._metrics.values():
            if isinstance(metric, Summary):
                raw_snap = metric.snapshot()
                for item in raw_snap:
                    vals = item.pop("values", [])
                    item["p50"] = QuantileEstimator.calculate_percentile(vals, 50)
                    item["p90"] = QuantileEstimator.calculate_percentile(vals, 90)
                    item["p95"] = QuantileEstimator.calculate_percentile(vals, 95)
                    item["p99"] = QuantileEstimator.calculate_percentile(vals, 99)
                    snapshot_items.append(item)
            else:
                snapshot_items.extend(metric.snapshot())

        return snapshot_items

    def export_json(self, indent: Optional[int] = None) -> str:
        return json.dumps(self.snapshot(), indent=indent)
