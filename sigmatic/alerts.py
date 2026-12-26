from dataclasses import dataclass
from enum import Enum
import time
from typing import Any, Dict, List, Optional


class Comparison(Enum):
    GREATER_THAN = ">"
    GREATER_EQUAL = ">="
    LESS_THAN = "<"
    LESS_EQUAL = "<="
    EQUAL = "=="
    NOT_EQUAL = "!="

    def evaluate(self, observed: float, threshold: float) -> bool:
        if self == Comparison.GREATER_THAN:
            return observed > threshold
        elif self == Comparison.GREATER_EQUAL:
            return observed >= threshold
        elif self == Comparison.LESS_THAN:
            return observed < threshold
        elif self == Comparison.LESS_EQUAL:
            return observed <= threshold
        elif self == Comparison.EQUAL:
            return abs(observed - threshold) < 1e-9
        elif self == Comparison.NOT_EQUAL:
            return abs(observed - threshold) >= 1e-9
        return False


class AlertSeverity(Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


@dataclass
class AlertRule:
    name: str
    metric_name: str
    field: str
    operator: Comparison
    threshold: float
    severity: AlertSeverity = AlertSeverity.WARNING
    labels_filter: Optional[Dict[str, str]] = None
    description: str = ""


@dataclass
class AlertEvent:
    rule_name: str
    metric_name: str
    labels: Dict[str, str]
    field: str
    observed_value: float
    threshold: float
    severity: AlertSeverity
    timestamp: float
    message: str


class AlertEvaluator:
    """Evaluates registered AlertRules against a MetricRegistry snapshot."""

    def __init__(self):
        self._rules: Dict[str, AlertRule] = {}

    def register_rule(self, rule: AlertRule) -> None:
        self._rules[rule.name] = rule

    def unregister_rule(self, rule_name: str) -> None:
        self._rules.pop(rule_name, None)

    def get_rules(self) -> List[AlertRule]:
        return list(self._rules.values())

    def evaluate(self, registry_snapshot: List[Dict[str, Any]], timestamp: Optional[float] = None) -> List[AlertEvent]:
        eval_time = timestamp if timestamp is not None else time.time()
        triggered_events: List[AlertEvent] = []

        for rule in self._rules.values():
            matching_metrics = [
                m for m in registry_snapshot if m.get("name") == rule.metric_name
            ]
            for metric_data in matching_metrics:
                labels = metric_data.get("labels", {})
                if rule.labels_filter:
                    if not all(labels.get(k) == v for k, v in rule.labels_filter.items()):
                        continue

                observed_val = metric_data.get(rule.field)
                if observed_val is None:
                    continue

                if rule.operator.evaluate(float(observed_val), rule.threshold):
                    msg = (
                        f"Rule '{rule.name}' triggered on metric '{rule.metric_name}' "
                        f"({rule.field}={observed_val} {rule.operator.value} {rule.threshold})"
                    )
                    triggered_events.append(
                        AlertEvent(
                            rule_name=rule.name,
                            metric_name=rule.metric_name,
                            labels=labels,
                            field=rule.field,
                            observed_value=float(observed_val),
                            threshold=rule.threshold,
                            severity=rule.severity,
                            timestamp=eval_time,
                            message=msg,
                        )
                    )

        return triggered_events
