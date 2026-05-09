"""
任务执行器模块
负责执行任务命令、管理超时、处理重试逻辑
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from .config import BackoffStrategy, TaskConfig
from .health import HealthChecker

logger = logging.getLogger(__name__)


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"
    RETRYING = "retrying"


@dataclass
class TaskResult:
    task_id: str
    status: TaskStatus
    start_time: float
    end_time: float = 0.0
    exit_code: Optional[int] = None
    output: str = ""
    error: str = ""
    attempt: int = 1
    max_attempts: int = 1
    duration: float = 0.0

    @property
    def succeeded(self) -> bool:
        return self.status == TaskStatus.SUCCESS

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "status": self.status.value,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "exit_code": self.exit_code,
            "duration": round(self.duration, 2),
            "attempt": self.attempt,
            "max_attempts": self.max_attempts,
            "output": self.output[:500],  # Truncate output
            "error": self.error[:500],
        }


class TaskExecutor:
    """Execute tasks with timeout, retry, and health tracking."""

    def __init__(self, health_checker: Optional[HealthChecker] = None):
        self.health_checker = health_checker or HealthChecker()
        self._results: dict[str, list[TaskResult]] = {}

    def execute(self, task: TaskConfig) -> TaskResult:
        """Execute a single task with retry logic."""
        if not task.enabled:
            logger.info(f"Task '{task.id}' is disabled, skipping")
            return TaskResult(
                task_id=task.id,
                status=TaskStatus.SKIPPED,
                start_time=time.time(),
                end_time=time.time(),
            )

        for attempt in range(1, task.retry.max_attempts + 1):
            result = self._execute_once(task, attempt)

            if result.succeeded:
                self.health_checker.record_success(task.id, result.duration)
                return result

            logger.warning(
                f"Task '{task.id}' failed (attempt {attempt}/{task.retry.max_attempts}): "
                f"{result.error}"
            )

            if attempt < task.retry.max_attempts:
                delay = self._calculate_delay(task.retry, attempt)
                logger.info(f"Retrying in {delay}s...")
                time.sleep(delay)

        # All attempts failed
        self.health_checker.record_failure(task.id, self._results[task.id][-1].error)
        return self._results[task.id][-1]

    def _execute_once(self, task: TaskConfig, attempt: int) -> TaskResult:
        """Execute task command once."""
        start_time = time.time()
        status = TaskStatus.RUNNING

        try:
            env = {**os.environ, **task.env}

            process = subprocess.Popen(
                task.command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=task.working_dir,
                env=env,
                text=True,
            )

            try:
                stdout, stderr = process.communicate(timeout=task.timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate()
                status = TaskStatus.TIMEOUT
                error = f"Task timed out after {task.timeout}s"
                logger.error(f"Task '{task.id}' {error}")
            else:
                if process.returncode == 0:
                    status = TaskStatus.SUCCESS
                else:
                    status = TaskStatus.FAILED
                    error = stderr.strip() or f"Exit code: {process.returncode}"

            end_time = time.time()

            result = TaskResult(
                task_id=task.id,
                status=status,
                start_time=start_time,
                end_time=end_time,
                exit_code=process.returncode,
                output=stdout,
                error=error,
                attempt=attempt,
                max_attempts=task.retry.max_attempts,
                duration=end_time - start_time,
            )

        except Exception as e:
            end_time = time.time()
            result = TaskResult(
                task_id=task.id,
                status=TaskStatus.FAILED,
                start_time=start_time,
                end_time=end_time,
                error=str(e),
                attempt=attempt,
                max_attempts=task.retry.max_attempts,
                duration=end_time - start_time,
            )

        if task.id not in self._results:
            self._results[task.id] = []
        self._results[task.id].append(result)

        return result

    def _calculate_delay(self, retry_config, attempt: int) -> float:
        """Calculate retry delay based on strategy."""
        base = retry_config.base_delay
        max_delay = retry_config.max_delay
        jitter = retry_config.jitter

        import random

        if retry_config.backoff == BackoffStrategy.EXPONENTIAL:
            delay = min(base * (2 ** (attempt - 1)), max_delay)
        elif retry_config.backoff == BackoffStrategy.LINEAR:
            delay = min(base * attempt, max_delay)
        else:  # FIXED
            delay = base

        if jitter:
            delay *= 0.5 + random.random()

        return delay

    def get_result(self, task_id: str) -> Optional[TaskResult]:
        """Get the latest result for a task."""
        results = self._results.get(task_id)
        return results[-1] if results else None

    def get_all_results(self) -> dict[str, list[TaskResult]]:
        """Get all execution results."""
        return self._results

    async def execute_async(self, task: TaskConfig) -> TaskResult:
        """Async wrapper for task execution."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.execute, task)

    async def execute_parallel(self, tasks: list[TaskConfig], max_concurrent: int = 3) -> list[TaskResult]:
        """Execute multiple tasks in parallel with concurrency limit."""
        semaphore = asyncio.Semaphore(max_concurrent)

        async def _run(t: TaskConfig) -> TaskResult:
            async with semaphore:
                return await self.execute_async(t)

        return await asyncio.gather(*[_run(t) for t in tasks])
