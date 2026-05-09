"""
Dashboard 生成模块
生成任务依赖图和执行状态的 HTML 可视化仪表板
"""

from __future__ import annotations

import json
import time
from typing import Any, Optional

from .config import OrchestrationConfig, TaskConfig
from .dependency import DependencyGraph
from .executor import TaskResult, TaskStatus
from .health import HealthChecker


class DashboardGenerator:
    """Generate HTML dashboard for task orchestration."""

    def __init__(self, config: OrchestrationConfig, graph: DependencyGraph,
                 health_checker: Optional[HealthChecker] = None):
        self.config = config
        self.graph = graph
        self.health_checker = health_checker or HealthChecker()
        self.results: dict[str, TaskResult] = {}

    def set_results(self, results: dict[str, TaskResult]) -> None:
        self.results = results

    def generate_html(self) -> str:
        """Generate a complete HTML dashboard."""
        health = self.health_checker.get_health_report()
        stats = self.graph.statistics()
        mermaid = self.graph.to_mermaid()

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{self.config.name} - Cron Orchestrator Dashboard</title>
    <script src="https://cdn.jsdelivr.net/npm/mermaid/dist/mermaid.min.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #0d1117;
            color: #c9d1d9;
            min-height: 100vh;
        }}
        .container {{ max-width: 1400px; margin: 0 auto; padding: 20px; }}
        header {{
            background: linear-gradient(135deg, #161b22, #1c2333);
            padding: 24px 32px;
            border-radius: 12px;
            margin-bottom: 24px;
            border: 1px solid #30363d;
        }}
        header h1 {{
            font-size: 24px;
            color: #f0f6fc;
            margin-bottom: 4px;
        }}
        header p {{ color: #8b949e; font-size: 14px; }}
        .metrics {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        .metric-card {{
            background: #161b22;
            border: 1px solid #30363d;
            border-radius: 8px;
            padding: 20px;
            text-align: center;
        }}
        .metric-card .value {{
            font-size: 32px;
            font-weight: 700;
            color: #f0f6fc;
        }}
        .metric-card .label {{
            font-size: 13px;
            color: #8b949e;
            margin-top: 4px;
        }}
        .metric-card.healthy .value {{ color: #3fb950; }}
        .metric-card.warning .value {{ color: #d29922; }}
        .metric-card.critical .value {{ color: #f85149; }}
        .section {{
            background: #161b22;
            border: 1px solid #30363d;
            border-radius: 8px;
            padding: 24px;
            margin-bottom: 24px;
        }}
        .section h2 {{
            font-size: 18px;
            color: #f0f6fc;
            margin-bottom: 16px;
            padding-bottom: 8px;
            border-bottom: 1px solid #21262d;
        }}
        .task-table {{
            width: 100%;
            border-collapse: collapse;
        }}
        .task-table th {{
            text-align: left;
            padding: 12px 16px;
            background: #1c2128;
            color: #8b949e;
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            border-bottom: 1px solid #30363d;
        }}
        .task-table td {{
            padding: 12px 16px;
            border-bottom: 1px solid #21262d;
            font-size: 14px;
        }}
        .task-table tr:hover {{ background: #1c2128; }}
        .status-badge {{
            display: inline-block;
            padding: 2px 8px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 500;
        }}
        .status-success {{ background: #12261e; color: #3fb950; }}
        .status-failed {{ background: #2d1214; color: #f85149; }}
        .status-running {{ background: #1c1917; color: #d29922; }}
        .status-pending {{ background: #1c2128; color: #8b949e; }}
        .status-timeout {{ background: #2d1a12; color: #db6d28; }}
        .status-skipped {{ background: #1c2128; color: #8b949e; }}
        .graph-container {{
            display: flex;
            justify-content: center;
            padding: 20px;
            background: #0d1117;
            border-radius: 8px;
            min-height: 300px;
        }}
        .mermaid {{ max-width: 100%; }}
        .tag {{
            display: inline-block;
            padding: 2px 6px;
            background: #1c2128;
            border-radius: 4px;
            font-size: 11px;
            color: #8b949e;
            margin-right: 4px;
        }}
        .critical-path {{
            background: #1c1917;
            border-left: 3px solid #d29922;
            padding: 12px 16px;
            margin-top: 16px;
            border-radius: 0 8px 8px 0;
        }}
        .critical-path h3 {{
            color: #d29922;
            font-size: 14px;
            margin-bottom: 8px;
        }}
        footer {{
            text-align: center;
            padding: 20px;
            color: #484f58;
            font-size: 12px;
        }}
        footer a {{ color: #58a6ff; text-decoration: none; }}
        footer a:hover {{ text-decoration: underline; }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>{self.config.name}</h1>
            <p>OpenClaw Cron Orchestrator Dashboard | Generated: {_now_str()} | Timezone: {self.config.timezone}</p>
        </header>

        <div class="metrics">
            <div class="metric-card healthy">
                <div class="value">{health['summary']['healthy']}</div>
                <div class="label">Healthy Tasks</div>
            </div>
            <div class="metric-card warning">
                <div class="value">{health['summary']['warning']}</div>
                <div class="label">Warnings</div>
            </div>
            <div class="metric-card critical">
                <div class="value">{health['summary']['critical']}</div>
                <div class="label">Critical</div>
            </div>
            <div class="metric-card">
                <div class="value">{stats['total_tasks']}</div>
                <div class="label">Total Tasks</div>
            </div>
            <div class="metric-card">
                <div class="value">{stats['total_dependencies']}</div>
                <div class="label">Dependencies</div>
            </div>
            <div class="metric-card">
                <div class="value">{round(health['overall_score'])}%</div>
                <div class="label">Health Score</div>
            </div>
        </div>

        <div class="section">
            <h2>Task Dependency Graph</h2>
            <div class="graph-container">
                <pre class="mermaid">
{mermaid}
                </pre>
            </div>
        </div>

        <div class="section">
            <h2>Task Overview</h2>
            <table class="task-table">
                <thead>
                    <tr>
                        <th>Task ID</th>
                        <th>Name</th>
                        <th>Schedule</th>
                        <th>Status</th>
                        <th>Last Run</th>
                        <th>Duration</th>
                        <th>Dependencies</th>
                        <th>Tags</th>
                    </tr>
                </thead>
                <tbody>
                    {_render_task_rows(self.config.tasks, self.results, self.health_checker)}
                </tbody>
            </table>
        </div>

        <div class="section">
            <h2>Critical Path</h2>
            <div class="critical-path">
                <h3>Longest Execution Chain</h3>
                <p style="color:#c9d1d9;font-size:14px;">{" → ".join(self.graph.get_critical_path())}</p>
            </div>
        </div>

        <div class="section">
            <h2>Graph Statistics</h2>
            <pre style="color:#8b949e;font-size:13px;">
Root tasks (no dependencies): {', '.join(stats['root_tasks']) or 'None'}
Leaf tasks (no dependents): {', '.join(stats['leaf_tasks']) or 'None'}
Max dependency depth: {stats['max_depth']}
Circular dependencies: {'Yes - needs resolution!' if stats['has_cycles'] else 'None'}
            </pre>
        </div>
    </div>

    <footer>
        <p>Powered by <a href="https://miaoquai.com">妙趣AI</a> | 
           <a href="https://github.com/jingchang0623-crypto/openclaw-cron-orchestrator">openclaw-cron-orchestrator</a> v1.0.0</p>
    </footer>

    <script>
        mermaid.initialize({{ startOnLoad: true, theme: 'dark', themeVariables: {{
            primaryColor: '#1c2128',
            primaryTextColor: '#c9d1d9',
            primaryBorderColor: '#30363d',
            lineColor: '#484f58'
        }} }});
    </script>
</body>
</html>"""

    def generate_json(self) -> str:
        """Export dashboard data as JSON."""
        data = {
            "name": self.config.name,
            "timezone": self.config.timezone,
            "generated_at": time.time(),
            "graph": self.graph.statistics(),
            "health": self.health_checker.get_health_report(),
            "tasks": [],
        }
        for task in self.config.tasks:
            task_data = {
                "id": task.id,
                "name": task.name,
                "schedule": task.schedule,
                "command": task.command,
                "timeout": task.timeout,
                "depends_on": task.depends_on,
                "tags": task.tags,
                "enabled": task.enabled,
            }
            result = self.results.get(task.id)
            if result:
                task_data["last_result"] = result.to_dict()
            data["tasks"].append(task_data)

        return json.dumps(data, indent=2, ensure_ascii=False)


def _now_str() -> str:
    from datetime import datetime
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _render_task_rows(tasks: list[TaskConfig], results: dict[str, TaskResult],
                      health: HealthChecker) -> str:
    """Render HTML table rows for tasks."""
    rows = []
    for task in tasks:
        result = results.get(task.id)
        record = health.records.get(task.id)

        # Status
        if result:
            status = result.status.value
            status_class = f"status-{status}"
        elif record:
            status = record.status.value
            status_class = f"status-{status}"
        else:
            status = "pending"
            status_class = "status-pending"

        # Duration
        duration = f"{result.duration:.1f}s" if result else "-"

        # Last run
        if record and record.last_run:
            from datetime import datetime
            last_run = datetime.fromtimestamp(record.last_run).strftime("%Y-%m-%d %H:%M")
        else:
            last_run = "-"

        # Tags
        tags_html = "".join(f'<span class="tag">{t}</span>' for t in task.tags)

        deps = ", ".join(task.depends_on) if task.depends_on else "-"

        rows.append(f"""<tr>
            <td><code>{task.id}</code></td>
            <td>{task.name}</td>
            <td><code>{task.schedule or 'dependency-only'}</code></td>
            <td><span class="status-badge {status_class}">{status}</span></td>
            <td>{last_run}</td>
            <td>{duration}</td>
            <td>{deps}</td>
            <td>{tags_html}</td>
        </tr>""")

    return "\n".join(rows)
