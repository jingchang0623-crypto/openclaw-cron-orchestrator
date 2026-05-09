"""
配置解析模块
支持 YAML / JSON / TOML 格式的编排配置文件
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

import yaml


class BackoffStrategy(str, Enum):
    EXPONENTIAL = "exponential"
    LINEAR = "linear"
    FIXED = "fixed"


class NotificationType(str, Enum):
    FEISHU = "feishu"
    WEBHOOK = "webhook"
    LOG = "log"


@dataclass
class RetryConfig:
    max_attempts: int = 3
    backoff: BackoffStrategy = BackoffStrategy.EXPONENTIAL
    base_delay: int = 60
    max_delay: int = 3600
    jitter: bool = True
    retry_on: list[str] = field(default_factory=lambda: ["timeout", "error"])

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RetryConfig:
        if not data:
            return cls()
        backoff = data.get("backoff", "exponential")
        return cls(
            max_attempts=data.get("max_attempts", 3),
            backoff=BackoffStrategy(backoff) if isinstance(backoff, str) else backoff,
            base_delay=data.get("base_delay", 60),
            max_delay=data.get("max_delay", 3600),
            jitter=data.get("jitter", True),
            retry_on=data.get("retry_on", ["timeout", "error"]),
        )


@dataclass
class HealthCheckConfig:
    enabled: bool = True
    interval: int = 300
    alert_on: list[str] = field(default_factory=lambda: ["task_timeout", "consecutive_failures: 3"])
    notification_type: NotificationType = NotificationType.LOG
    webhook_url: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HealthCheckConfig:
        if not data:
            return cls()
        notif = data.get("notification", {})
        return cls(
            enabled=data.get("enabled", True),
            interval=data.get("interval", 300),
            alert_on=data.get("alert_on", []),
            notification_type=NotificationType(notif.get("type", "log")),
            webhook_url=notif.get("webhook_url"),
        )


@dataclass
class TaskConfig:
    id: str
    name: str
    schedule: str
    command: str
    timeout: int = 1800
    retry: RetryConfig = field(default_factory=RetryConfig)
    depends_on: list[str] = field(default_factory=list)
    delay_after_dependency: int = 0
    condition: Optional[str] = None
    tags: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    working_dir: Optional[str] = None
    enabled: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskConfig:
        retry_data = data.get("retry", {})
        return cls(
            id=data["id"],
            name=data.get("name", data["id"]),
            schedule=data.get("schedule", ""),
            command=data.get("command", ""),
            timeout=data.get("timeout", 1800),
            retry=RetryConfig.from_dict(retry_data),
            depends_on=data.get("depends_on", []),
            delay_after_dependency=data.get("delay_after_dependency", 0),
            condition=data.get("condition"),
            tags=data.get("tags", []),
            env=data.get("env", {}),
            working_dir=data.get("working_dir"),
            enabled=data.get("enabled", True),
        )


@dataclass
class GlobalSettings:
    max_concurrent_tasks: int = 3
    default_timeout: int = 1800
    log_level: str = "INFO"
    log_file: str = "./logs/orchestrator.log"
    state_file: str = "./state/orchestrator_state.json"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlobalSettings:
        if not data:
            return cls()
        return cls(
            max_concurrent_tasks=data.get("max_concurrent_tasks", 3),
            default_timeout=data.get("default_timeout", 1800),
            log_level=data.get("log_level", "INFO"),
            log_file=data.get("log_file", "./logs/orchestrator.log"),
            state_file=data.get("state_file", "./state/orchestrator_state.json"),
        )


@dataclass
class OrchestrationConfig:
    version: str = "1.0"
    name: str = "unnamed"
    timezone: str = "UTC"
    tasks: list[TaskConfig] = field(default_factory=list)
    health_check: HealthCheckConfig = field(default_factory=HealthCheckConfig)
    settings: GlobalSettings = field(default_factory=GlobalSettings)

    @classmethod
    def from_file(cls, path: str | Path) -> OrchestrationConfig:
        """Load configuration from YAML or JSON file."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {path}")

        with open(path, "r", encoding="utf-8") as f:
            if path.suffix in (".yaml", ".yml"):
                data = yaml.safe_load(f) or {}
            elif path.suffix == ".json":
                data = json.load(f)
            else:
                raise ValueError(f"Unsupported config format: {path.suffix}")

        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OrchestrationConfig:
        tasks_data = data.get("tasks", [])
        tasks = [TaskConfig.from_dict(t) for t in tasks_data]
        return cls(
            version=data.get("version", "1.0"),
            name=data.get("name", "unnamed"),
            timezone=data.get("timezone", "UTC"),
            tasks=tasks,
            health_check=HealthCheckConfig.from_dict(data.get("health_check", {})),
            settings=GlobalSettings.from_dict(data.get("settings", {})),
        )

    def validate(self) -> list[str]:
        """Validate configuration and return list of errors."""
        errors: list[str] = []
        task_ids = {t.id for t in self.tasks}

        for task in self.tasks:
            # Check for empty command
            if not task.command and not task.schedule:
                errors.append(f"Task '{task.id}' has neither command nor schedule")

            # Check dependencies exist
            for dep in task.depends_on:
                if dep not in task_ids:
                    errors.append(f"Task '{task.id}' depends on unknown task '{dep}'")

        # Check for circular dependencies
        cycles = self._detect_cycles()
        if cycles:
            errors.append(f"Circular dependencies detected: {cycles}")

        return errors

    def _detect_cycles(self) -> list[str]:
        """Detect circular dependencies using DFS."""
        task_map = {t.id: t for t in self.tasks}
        visited: set[str] = set()
        recursion_stack: set[str] = set()
        cycles: list[str] = []

        def dfs(task_id: str) -> bool:
            visited.add(task_id)
            recursion_stack.add(task_id)

            task = task_map.get(task_id)
            if task:
                for dep in task.depends_on:
                    if dep not in visited:
                        if dfs(dep):
                            cycles.append(dep)
                            return True
                    elif dep in recursion_stack:
                        cycles.append(dep)
                        return True

            recursion_stack.discard(task_id)
            return False

        for task in self.tasks:
            if task.id not in visited:
                dfs(task.id)

        return list(set(cycles))

    def get_task(self, task_id: str) -> Optional[TaskConfig]:
        """Get task by ID."""
        for task in self.tasks:
            if task.id == task_id:
                return task
        return None

    def get_tasks_by_tag(self, tag: str) -> list[TaskConfig]:
        """Get all tasks with a specific tag."""
        return [t for t in self.tasks if tag in t.tags]
