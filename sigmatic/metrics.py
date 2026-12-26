import bisect
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from threading import Lock
from typing import Any, Dict, List, Sequence, Tuple


class MetricType(Enum):
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    SUMMARY = "summary"


def _normalize_labels(labels: Dict[str, str] | None) -> Tuple[Tuple[str, str], ...]:
    if not labels:
        return ()
    return tuple(sorted((str(k), str(v)) for k, v in labels.items()))


def _labels_to_dict(labels_tuple: Tuple[Tuple[str, str], ...]) -> Dict[str, str]:
    return dict(labels_tuple)


class Counter:
    """Monotonically increasing cumulative counter."""

    def __init__(self, name: str, description: str = ""):
        self.name = name
        self.description = description
        self.metric_type = MetricType.COUNTER
        self._counts: Dict[Tuple[Tuple[str, str], ...], float] = {}
        self._lock = Lock()

    def inc(self, amount: float = 1.0, labels: Dict[str, str] | None = None) -> None:
        if amount < 0:
            raise ValueError("Counter increment amount must be non-negative.")
        key = _normalize_labels(labels)
        with self._lock:
            self._counts[key] = self._counts.get(key, 0.0) + amount

    def get(self, labels: Dict[str, str] | None = None) -> float:
        key = _normalize_labels(labels)
        with self._lock:
            return self._counts.get(key, 0.0)

    def snapshot(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {
                    "name": self.name,
                    "type": self.metric_type.value,
                    "labels": _labels_to_dict(key),
                    "value": val,
                }
                for key, val in self._counts.items()
            ]


class Gauge:
    """Gauge metric supporting set, inc, and dec actions."""

    def __init__(self, name: str, description: str = ""):
        self.name = name
        self.description = description
        self.metric_type = MetricType.GAUGE
        self._values: Dict[Tuple[Tuple[str, str], ...], float] = {}
        self._lock = Lock()

    def set(self, value: float, labels: Dict[str, str] | None = None) -> None:
        key = _normalize_labels(labels)
        with self._lock:
            self._values[key] = float(value)

    def inc(self, amount: float = 1.0, labels: Dict[str, str] | None = None) -> None:
        key = _normalize_labels(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + amount

    def dec(self, amount: float = 1.0, labels: Dict[str, str] | None = None) -> None:
        key = _normalize_labels(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) - amount

    def get(self, labels: Dict[str, str] | None = None) -> float:
        key = _normalize_labels(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def snapshot(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {
                    "name": self.name,
                    "type": self.metric_type.value,
                    "labels": _labels_to_dict(key),
                    "value": val,
                }
                for key, val in self._values.items()
            ]


DEFAULT_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, float("inf"))


class Histogram:
    """Histogram tracking observations across defined cumulative upper bounds."""

    def __init__(self, name: str, description: str = "", buckets: Sequence[float] | None = None):
        self.name = name
        self.description = description
        self.metric_type = MetricType.HISTOGRAM
        raw_buckets = sorted(set(buckets if buckets is not None else DEFAULT_BUCKETS))
        if float("inf") not in raw_buckets:
            raw_buckets.append(float("inf"))
        self.buckets: Tuple[float, ...] = tuple(raw_buckets)

        self._data: Dict[Tuple[Tuple[str, str], ...], Dict[str, Any]] = {}
        self._lock = Lock()

    def observe(self, value: float, labels: Dict[str, str] | None = None) -> None:
        key = _normalize_labels(labels)
        val = float(value)
        with self._lock:
            if key not in self._data:
                self._data[key] = {
                    "sum": 0.0,
                    "count": 0,
                    "bucket_counts": {b: 0 for b in self.buckets},
                }
            entry = self._data[key]
            entry["sum"] += val
            entry["count"] += 1
            for b in self.buckets:
                if val <= b:
                    entry["bucket_counts"][b] += 1

    def snapshot(self) -> List[Dict[str, Any]]:
        with self._lock:
            result = []
            for key, entry in self._data.items():
                b_counts = {
                    ("+inf" if b == float("inf") else str(b)): count
                    for b, count in entry["bucket_counts"].items()
                }
                result.append({
                    "name": self.name,
                    "type": self.metric_type.value,
                    "labels": _labels_to_dict(key),
                    "sum": entry["sum"],
                    "count": entry["count"],
                    "buckets": b_counts,
                })
            return result


@dataclass
class Sample:
    timestamp: float
    value: float


class Summary:
    """Sliding-window metric tracking samples over a duration for statistical quantile computation."""

    def __init__(
        self,
        name: str,
        description: str = "",
        window_seconds: float = 60.0,
        max_samples: int = 1000,
    ):
        self.name = name
        self.description = description
        self.metric_type = MetricType.SUMMARY
        self.window_seconds = window_seconds
        self.max_samples = max_samples
        self._series: Dict[Tuple[Tuple[str, str], ...], deque[Sample]] = {}
        self._lock = Lock()

    def observe(self, value: float, labels: Dict[str, str] | None = None, timestamp: float | None = None) -> None:
        key = _normalize_labels(labels)
        ts = timestamp if timestamp is not None else time.time()
        val = float(value)

        with self._lock:
            if key not in self._series:
                self._series[key] = deque(maxlen=self.max_samples)
            dq = self._series[key]
            dq.append(Sample(timestamp=ts, value=val))
            self._prune(dq, current_time=ts)

    def _prune(self, dq: deque[Sample], current_time: float) -> None:
        cutoff = current_time - self.window_seconds
        while dq and dq[0].timestamp < cutoff:
            dq.popleft()

    def get_samples(self, labels: Dict[str, str] | None = None, current_time: float | None = None) -> List[float]:
        key = _normalize_labels(labels)
        ts = current_time if current_time is not None else time.time()
        with self._lock:
            if key not in self._series:
                return []
            dq = self._series[key]
            self._prune(dq, current_time=ts)
            return [s.value for s in dq]

    def snapshot(self, current_time: float | None = None) -> List[Dict[str, Any]]:
        ts = current_time if current_time is not None else time.time()
        with self._lock:
            result = []
            for key, dq in self._series.items():
                self._prune(dq, current_time=ts)
                vals = sorted(s.value for s in dq)
                count = len(vals)
                sum_val = sum(vals) if count > 0 else 0.0
                mean_val = sum_val / count if count > 0 else 0.0
                min_val = vals[0] if count > 0 else 0.0
                max_val = vals[-1] if count > 0 else 0.0

                result.append({
                    "name": self.name,
                    "type": self.metric_type.value,
                    "labels": _labels_to_dict(key),
                    "count": count,
                    "sum": sum_val,
                    "mean": mean_val,
                    "min": min_val,
                    "max": max_val,
                    "values": vals,
                })
            return result
