"""
依赖解析模块
基于有向无环图 (DAG) 管理任务间的依赖关系
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Optional

from .config import OrchestrationConfig, TaskConfig


class DependencyGraph:
    """Task dependency graph using adjacency list representation."""

    def __init__(self, config: OrchestrationConfig):
        self.config = config
        self.task_map = {t.id: t for t in config.tasks}
        self.adj: dict[str, list[str]] = defaultdict(list)  # dependency -> dependents
        self.reverse_adj: dict[str, list[str]] = defaultdict(list)  # dependent -> dependencies
        self._build_graph()

    def _build_graph(self) -> None:
        """Build adjacency lists from task configurations."""
        self.adj = defaultdict(list)
        self.reverse_adj = defaultdict(list)

        for task in self.config.tasks:
            for dep in task.depends_on:
                self.adj[dep].append(task.id)
                self.reverse_adj[task.id].append(dep)

    def topological_sort(self) -> list[str]:
        """Return tasks in topological order (dependencies first)."""
        in_degree = defaultdict(int)
        for task in self.config.tasks:
            in_degree[task.id] = len(task.depends_on)

        queue = deque([tid for tid, deg in in_degree.items() if deg == 0])
        result: list[str] = []

        while queue:
            task_id = queue.popleft()
            result.append(task_id)
            for dependent in self.adj[task_id]:
                in_degree[dependent] -= 1
                if in_degree[dependent] == 0:
                    queue.append(dependent)

        if len(result) != len(self.config.tasks):
            raise ValueError("Circular dependency detected in task graph")

        return result

    def get_execution_order(self, task_id: str) -> list[str]:
        """
        Get ordered list of tasks that must complete before the given task can run.
        Includes transitive dependencies.
        """
        visited: set[str] = set()
        order: list[str] = []

        def collect(tid: str) -> None:
            if tid in visited:
                return
            visited.add(tid)
            task = self.task_map.get(tid)
            if task:
                for dep in task.depends_on:
                    collect(dep)
            order.append(tid)

        collect(task_id)
        return order

    def get_dependents(self, task_id: str) -> list[str]:
        """Get all tasks that directly or transitively depend on the given task."""
        visited: set[str] = set()
        result: list[str] = []

        def collect(tid: str) -> None:
            if tid in visited:
                return
            visited.add(tid)
            for dependent in self.adj[tid]:
                result.append(dependent)
                collect(dependent)

        collect(task_id)
        return result

    def get_ready_tasks(self, completed: set[str]) -> list[str]:
        """
        Get tasks that are ready to run (all dependencies completed).
        """
        ready: list[str] = []
        for task in self.config.tasks:
            if task.id in completed:
                continue
            if not task.enabled:
                continue
            if all(dep in completed for dep in task.depends_on):
                ready.append(task.id)
        return ready

    def get_critical_path(self) -> list[str]:
        """
        Find the critical path (longest dependency chain) in the task graph.
        Useful for identifying bottlenecks.
        """
        topo = self.topological_sort()
        memo: dict[str, int] = {}

        def longest_path(tid: str) -> int:
            if tid in memo:
                return memo[tid]
            task = self.task_map.get(tid)
            max_dep = 0
            if task:
                for dep in task.depends_on:
                    max_dep = max(max_dep, longest_path(dep))
            memo[tid] = max_dep + 1
            return memo[tid]

        # Calculate longest paths
        for tid in topo:
            longest_path(tid)

        # Trace back the critical path
        path: list[str] = []
        remaining = topo[:]
        while remaining:
            max_tid = max(remaining, key=lambda t: memo.get(t, 0))
            path.append(max_tid)
            remaining = [t for t in remaining if t != max_tid]

        return path

    def to_mermaid(self) -> str:
        """Export dependency graph as Mermaid diagram."""
        lines = ["graph TD"]
        for task in self.config.tasks:
            status = "✅" if task.enabled else "❌"
            label = f"{task.id}\\n{task.name}"
            lines.append(f'    {task.id}["{label}"]')

        for task in self.config.tasks:
            for dep in task.depends_on:
                lines.append(f"    {dep} --> {task.id}")
                if task.delay_after_dependency:
                    lines.append(
                        f'    {dep} -->|"+{task.delay_after_dependency}s"| {task.id}'
                    )

        return "\n".join(lines)

    def to_ascii(self) -> str:
        """Export dependency graph as ASCII art."""
        topo = self.topological_sort()
        lines: list[str] = []
        for i, task_id in enumerate(topo):
            task = self.task_map.get(task_id)
            name = task.name if task else task_id
            deps = task.depends_on if task else []
            indent = "  " * (len(deps) if deps else 0)

            connector = "└── " if i < len(topo) - 1 else "└── "
            dep_str = f" (after: {', '.join(deps)})" if deps else ""
            lines.append(f"{indent}{connector}{task_id}: {name}{dep_str}")

        return "\n".join(lines)

    def statistics(self) -> dict:
        """Return graph statistics."""
        task_ids = [t.id for t in self.config.tasks]
        edge_count = sum(len(t.depends_on) for t in self.config.tasks)

        # Find tasks with no dependencies (roots) and no dependents (leaves)
        roots = [t.id for t in self.config.tasks if not t.depends_on]
        leaves = [t.id for t in self.config.tasks if t.id not in self.adj or not self.adj[t.id]]

        return {
            "total_tasks": len(task_ids),
            "total_dependencies": edge_count,
            "root_tasks": roots,
            "leaf_tasks": leaves,
            "max_depth": max(memo.values()) if (memo := self._depth_memo()) else 0,
            "has_cycles": len(self.topological_sort()) != len(task_ids),
        }

    def _depth_memo(self) -> dict[str, int]:
        memo: dict[str, int] = {}
        for task in self.config.tasks:
            self._calc_depth(task.id, memo)
        return memo

    def _calc_depth(self, tid: str, memo: dict[str, int]) -> int:
        if tid in memo:
            return memo[tid]
        task = self.task_map.get(tid)
        if not task:
            return 0
        max_dep = max((self._calc_depth(d, memo) for d in task.depends_on), default=0)
        memo[tid] = max_dep + 1
        return memo[tid]
