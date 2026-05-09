"""
状态持久化模块
管理编排器运行状态，支持断点恢复
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional


class StateManager:
    """Manage orchestrator state persistence for crash recovery."""

    def __init__(self, state_file: str = "./state/orchestrator_state.json"):
        self.state_file = Path(state_file)
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self._state = self._load()

    def _load(self) -> dict[str, Any]:
        """Load state from file."""
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, KeyError):
                return self._default_state()
        return self._default_state()

    def _default_state(self) -> dict[str, Any]:
        return {
            "version": "1.0",
            "last_run": None,
            "tasks": {},
            "execution_history": [],
        }

    def save(self) -> None:
        """Persist current state to file."""
        self._state["last_updated"] = time.time()
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(self._state, f, indent=2, ensure_ascii=False, default=str)

    def update_task(self, task_id: str, status: str, **kwargs: Any) -> None:
        """Update state for a specific task."""
        if task_id not in self._state["tasks"]:
            self._state["tasks"][task_id] = {
                "status": status,
                "first_run": time.time(),
                "last_run": time.time(),
                "run_count": 1,
                "success_count": 0,
                "failure_count": 0,
            }
        else:
            self._state["tasks"][task_id]["status"] = status
            self._state["tasks"][task_id]["last_run"] = time.time()
            self._state["tasks"][task_id]["run_count"] += 1

        self._state["tasks"][task_id].update(kwargs)

        if status == "success":
            self._state["tasks"][task_id]["success_count"] = (
                self._state["tasks"][task_id].get("success_count", 0) + 1
            )
        elif status in ("failed", "timeout"):
            self._state["tasks"][task_id]["failure_count"] = (
                self._state["tasks"][task_id].get("failure_count", 0) + 1
            )

        # Add to history
        self._state["execution_history"].append(
            {
                "task_id": task_id,
                "status": status,
                "timestamp": time.time(),
                **kwargs,
            }
        )

        # Keep only last 1000 history entries
        if len(self._state["execution_history"]) > 1000:
            self._state["execution_history"] = self._state["execution_history"][-500:]

        self.save()

    def get_task_state(self, task_id: str) -> Optional[dict[str, Any]]:
        """Get state for a specific task."""
        return self._state["tasks"].get(task_id)

    def get_all_tasks(self) -> dict[str, dict[str, Any]]:
        """Get state for all tasks."""
        return self._state["tasks"]

    def get_history(self, task_id: Optional[str] = None, limit: int = 50) -> list[dict]:
        """Get execution history, optionally filtered by task_id."""
        history = self._state.get("execution_history", [])
        if task_id:
            history = [h for h in history if h.get("task_id") == task_id]
        return history[-limit:]

    def reset(self) -> None:
        """Reset all state."""
        self._state = self._default_state()
        self.save()

    def get_summary(self) -> dict[str, Any]:
        """Get a summary of the orchestrator state."""
        tasks = self._state.get("tasks", {})
        total_runs = sum(t.get("run_count", 0) for t in tasks.values())
        total_success = sum(t.get("success_count", 0) for t in tasks.values())
        total_failures = sum(t.get("failure_count", 0) for t in tasks.values())

        return {
            "last_updated": self._state.get("last_updated"),
            "total_tasks": len(tasks),
            "total_runs": total_runs,
            "total_success": total_success,
            "total_failures": total_failures,
            "success_rate": round(total_success / total_runs, 4) if total_runs > 0 else 0,
            "tasks": tasks,
        }
