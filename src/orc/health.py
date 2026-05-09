"""
健康检查模块
监控任务执行状态，检测异常并发送告警
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass
class TaskHealthRecord:
    task_id: str
    status: HealthStatus
    last_run: Optional[float] = None
    last_success: Optional[float] = None
    last_failure: Optional[float] = None
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    avg_duration: float = 0.0
    total_runs: int = 0
    error_message: Optional[str] = None
    checks: list[str] = field(default_factory=list)

    @property
    def failure_rate(self) -> float:
        if self.total_runs == 0:
            return 0.0
        return (self.total_runs - self.consecutive_successes) / self.total_runs

    @property
    def time_since_last_run(self) -> Optional[float]:
        if self.last_run is None:
            return None
        return time.time() - self.last_run

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "status": self.status.value,
            "last_run": self.last_run,
            "last_success": self.last_success,
            "last_failure": self.last_failure,
            "consecutive_failures": self.consecutive_failures,
            "consecutive_successes": self.consecutive_successes,
            "avg_duration": self.avg_duration,
            "total_runs": self.total_runs,
            "failure_rate": round(self.failure_rate, 4),
            "checks": self.checks,
        }


class HealthChecker:
    """Monitor task health and detect anomalies."""

    def __init__(self, config=None):
        self.records: dict[str, TaskHealthRecord] = {}
        self.alert_rules = {
            "consecutive_failures": 3,
            "task_overdue": 3600,
            "high_failure_rate": 0.5,
        }
        if config:
            self._parse_alert_rules(config)

    def _parse_alert_rules(self, config: Any) -> None:
        for rule in getattr(config, "alert_on", []):
            if rule.startswith("consecutive_failures"):
                try:
                    self.alert_rules["consecutive_failures"] = int(rule.split(":")[-1].strip())
                except (ValueError, IndexError):
                    pass
            elif rule.startswith("task_overdue"):
                try:
                    self.alert_rules["task_overdue"] = int(rule.split(":")[-1].strip())
                except (ValueError, IndexError):
                    pass

    def register_task(self, task_id: str) -> TaskHealthRecord:
        """Register a new task for health monitoring."""
        if task_id not in self.records:
            self.records[task_id] = TaskHealthRecord(task_id=task_id, status=HealthStatus.UNKNOWN)
        return self.records[task_id]

    def record_success(self, task_id: str, duration: float) -> None:
        """Record a successful task execution."""
        record = self.register_task(task_id)
        record.last_run = time.time()
        record.last_success = time.time()
        record.consecutive_successes += 1
        record.consecutive_failures = 0
        record.total_runs += 1
        record.avg_duration = (
            (record.avg_duration * (record.total_runs - 1) + duration) / record.total_runs
        )
        self._evaluate_health(record)

    def record_failure(self, task_id: str, error: str = "") -> None:
        """Record a failed task execution."""
        record = self.register_task(task_id)
        record.last_run = time.time()
        record.last_failure = time.time()
        record.consecutive_failures += 1
        record.consecutive_successes = 0
        record.total_runs += 1
        record.error_message = error
        self._evaluate_health(record)

    def _evaluate_health(self, record: TaskHealthRecord) -> None:
        """Evaluate and update health status."""
        record.checks = []

        # Check consecutive failures
        if record.consecutive_failures >= self.alert_rules["consecutive_failures"]:
            record.status = HealthStatus.CRITICAL
            record.checks.append(
                f"连续失败 {record.consecutive_failures} 次 "
                f"(阈值: {self.alert_rules['consecutive_failures']})"
            )

        # Check failure rate
        if record.total_runs >= 5 and record.failure_rate >= self.alert_rules["high_failure_rate"]:
            record.status = HealthStatus.WARNING
            record.checks.append(f"失败率过高: {record.failure_rate:.1%}")

        # If no issues, mark as healthy
        if not record.checks:
            if record.total_runs == 0:
                record.status = HealthStatus.UNKNOWN
            else:
                record.status = HealthStatus.HEALTHY

    def get_health_report(self) -> dict[str, Any]:
        """Generate a comprehensive health report."""
        healthy = []
        warnings = []
        critical = []
        unknown = []

        for record in self.records.values():
            if record.status == HealthStatus.HEALTHY:
                healthy.append(record.to_dict())
            elif record.status == HealthStatus.WARNING:
                warnings.append(record.to_dict())
            elif record.status == HealthStatus.CRITICAL:
                critical.append(record.to_dict())
            else:
                unknown.append(record.to_dict())

        total = len(self.records)
        health_score = (
            (len(healthy) / total * 100) if total > 0 else 0
        )

        return {
            "overall_score": round(health_score, 1),
            "summary": {
                "total": total,
                "healthy": len(healthy),
                "warning": len(warnings),
                "critical": len(critical),
                "unknown": len(unknown),
            },
            "healthy_tasks": healthy,
            "warning_tasks": warnings,
            "critical_tasks": critical,
            "unknown_tasks": unknown,
        }

    def check_overdue(self, expected_interval: dict[str, int]) -> list[dict[str, Any]]:
        """Check for tasks that are overdue based on expected intervals."""
        overdue: list[dict[str, Any]] = []
        now = time.time()

        for task_id, interval in expected_interval.items():
            record = self.records.get(task_id)
            if record and record.last_run:
                elapsed = now - record.last_run
                if elapsed > interval + 600:  # 10 min grace period
                    overdue.append(
                        {
                            "task_id": task_id,
                            "last_run": record.last_run,
                            "elapsed_seconds": int(elapsed),
                            "expected_interval": interval,
                        }
                    )

        return overdue
