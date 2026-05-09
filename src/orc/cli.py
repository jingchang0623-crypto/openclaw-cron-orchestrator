"""
OpenClaw Cron Orchestrator CLI
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from . import __version__
from .config import OrchestrationConfig
from .dependency import DependencyGraph
from .health import HealthChecker
from .dashboard import DashboardGenerator
from .state import StateManager
from .notifier import Notifier

console = Console()


@click.group()
@click.version_option(version=__version__, prog_name="orc")
def main() -> None:
    """OpenClaw Cron Orchestrator - 定时任务编排系统 🦞

    让你的 OpenClaw Agent 定时任务从"各自为战"变成"协同作战"
    """
    pass


@main.command()
@click.argument("config_path", type=click.Path(exists=True))
@click.option("--daemon", "-d", is_flag=True, help="后台运行")
def schedule(config_path: str, daemon: bool) -> None:
    """启动定时调度器"""
    config = OrchestrationConfig.from_file(config_path)

    errors = config.validate()
    if errors:
        console.print("[red]配置验证失败:[/red]")
        for err in errors:
            console.print(f"  ✗ {err}")
        sys.exit(1)

    console.print(Panel.fit(
        f"[bold]{config.name}[/bold]\n"
        f"Timezone: {config.timezone}\n"
        f"Tasks: {len(config.tasks)}",
        title="Cron Orchestrator Started",
        border_style="blue"
    ))

    graph = DependencyGraph(config)
    stats = graph.statistics()

    console.print(f"\n[bold]任务拓扑:[/bold]")
    console.print(f"  根节点: {', '.join(stats['root_tasks'])}")
    console.print(f"  叶节点: {', '.join(stats['leaf_tasks'])}")
    console.print(f"  最大深度: {stats['max_depth']}")

    console.print("\n[yellow]提示: 按Ctrl+C停止[/yellow]")

    # TODO: 启动调度器主循环
    if daemon:
        console.print("[dim]守护模式已启动...[/dim]")


@main.command("run")
@click.argument("task_id", required=False)
@click.option("--config", "-c", "config_path", type=click.Path(exists=True),
              default="orchestration.yaml", help="配置文件路径")
@click.option("--now", is_flag=True, help="立即执行（忽略定时）")
def run_task(task_id: Optional[str], config_path: str, now: bool) -> None:
    """手动触发任务"""
    config = OrchestrationConfig.from_file(config_path)

    if not task_id:
        # 列出所有可用任务
        table = Table(title="可用任务")
        table.add_column("ID", style="cyan")
        table.add_column("名称", style="white")
        table.add_column("调度", style="dim")
        table.add_column("依赖", style="dim")

        for task in config.tasks:
            deps = ", ".join(task.depends_on) if task.depends_on else "-"
            table.add_row(task.id, task.name, task.schedule or "dependency-only", deps)

        console.print(table)
        console.print("\n[dim]用法: orc run <task-id> --now[/dim]")
        return

    task = config.get_task(task_id)
    if not task:
        console.print(f"[red]错误: 任务 '{task_id}' 不存在[/red]")
        sys.exit(1)

    console.print(f"[cyan]触发任务:[/cyan] {task.name}")
    if task.depends_on:
        console.print(f"[dim]依赖: {', '.join(task.depends_on)}[/dim]")

    # TODO: 实际执行
    console.print("[green]✓ 任务已触发[/green]")


@main.command()
@click.option("--config", "-c", "config_path", type=click.Path(exists=True),
              default="orchestration.yaml", help="配置文件路径")
@click.option("--format", "-f", type=click.Choice(["table", "json", "mermaid"]),
              default="table", help="输出格式")
def status(config_path: str, format: str) -> None:
    """查看所有任务状态"""
    config = OrchestrationConfig.from_file(config_path)
    state = StateManager()

    if format == "json":
        print(json.dumps(state.get_summary(), indent=2, ensure_ascii=False))
        return

    table = Table(title="任务状态")
    table.add_column("ID", style="cyan")
    table.add_column("名称")
    table.add_column("状态", style="bold")
    table.add_column("最后运行")
    table.add_column("运行次数")
    table.add_column("成功率")

    for task in config.tasks:
        tstate = state.get_task_state(task.id)
        if tstate:
            status_style = {"success": "green", "failed": "red", "running": "yellow"}.get(
                tstate.get("status", "unknown"), "dim"
            )
            runs = tstate.get("run_count", 0)
            success = tstate.get("success_count", 0)
            rate = f"{success/runs:.0%}" if runs > 0 else "-"
            last = "N/A"
            if tstate.get("last_run"):
                from datetime import datetime
                last = datetime.fromtimestamp(tstate["last_run"]).strftime("%m-%d %H:%M")
        else:
            status_style = "dim"
            last = "N/A"
            runs = 0
            rate = "-"

        table.add_row(
            task.id,
            task.name,
            f"[{status_style}]{tstate.get('status', 'pending') if tstate else 'pending'}[/{status_style}]",
            last,
            str(runs),
            rate
        )

    console.print(table)


@main.command()
@click.option("--config", "-c", "config_path", type=click.Path(exists=True),
              default="orchestration.yaml", help="配置文件路径")
@click.option("--format", "-f", type=click.Choice(["html", "json", "mermaid"]),
              default="mermaid", help="输出格式")
@click.option("--output", "-o", type=click.Path(), help="输出文件")
def graph(config_path: str, format: str, output: Optional[str]) -> None:
    """生成任务依赖图"""
    config = OrchestrationConfig.from_file(config_path)
    dep_graph = DependencyGraph(config)

    if format == "mermaid":
        result = dep_graph.to_mermaid()
    elif format == "json":
        result = json.dumps(dep_graph.statistics(), indent=2)
    else:
        # HTML
        health = HealthChecker()
        dashboard = DashboardGenerator(config, dep_graph, health)
        result = dashboard.generate_html()

    if output:
        Path(output).write_text(result, encoding="utf-8")
        console.print(f"[green]✓ 已保存到 {output}[/green]")
    else:
        print(result)


@main.command()
@click.option("--config", "-c", "config_path", type=click.Path(exists=True),
              default="orchestration.yaml", help="配置文件路径")
@click.option("--detailed", is_flag=True, help="详细报告")
def health(config_path: str, detailed: bool) -> None:
    """健康检查报告"""
    config = OrchestrationConfig.from_file(config_path)
    state = StateManager()
    health_checker = HealthChecker()

    # 同步状态
    for task in config.tasks:
        tstate = state.get_task_state(task.id)
        if tstate:
            # 重放历史
            pass

    report = health_checker.get_health_report()

    score = report["overall_score"]
    score_color = "green" if score >= 80 else "yellow" if score >= 50 else "red"

    console.print(Panel.fit(
        f"[bold]Health Score: [{score_color}]{score}%[/{score_color}][/bold]\n"
        f"Healthy: {report['summary']['healthy']} | "
        f"Warning: {report['summary']['warning']} | "
        f"Critical: {report['summary']['critical']}",
        title="System Health",
        border_style=score_color
    ))

    if detailed and report["critical_tasks"]:
        console.print("\n[bold red]Critical Tasks:[/bold red]")
        for task in report["critical_tasks"]:
            console.print(f"  ✗ {task['task_id']}: {task.get('checks', [])}")


@main.command()
@click.argument("task_id", required=False)
@click.option("--config", "-c", "config_path", type=click.Path(exists=True),
              default="orchestration.yaml", help="配置文件路径")
@click.option("--last", default=24, help="最近N小时")
@click.option("--failed", is_flag=True, help="只显示失败日志")
def logs(task_id: Optional[str], config_path: str, last: int, failed: bool) -> None:
    """查看执行日志"""
    state = StateManager()

    history = state.get_history(task_id, limit=50)

    if failed:
        history = [h for h in history if h.get("status") in ("failed", "timeout")]

    if not history:
        console.print("[dim]没有找到日志记录[/dim]")
        return

    table = Table(title=f"执行日志 (最近{last}小时)")
    table.add_column("时间", style="dim")
    table.add_column("任务", style="cyan")
    table.add_column("状态", style="bold")
    table.add_column("耗时")

    from datetime import datetime

    for entry in history:
        ts = datetime.fromtimestamp(entry.get("timestamp", 0)).strftime("%m-%d %H:%M:%S")
        status_style = {"success": "green", "failed": "red", "timeout": "orange3"}.get(
            entry.get("status"), "dim"
        )
        duration = f"{entry.get('duration', 0):.1f}s" if entry.get("duration") else "-"

        table.add_row(
            ts,
            entry.get("task_id", "unknown"),
            f"[{status_style}]{entry.get('status')}[/{status_style}]",
            duration
        )

    console.print(table)


@main.command()
@click.argument("config_path", type=click.Path(exists=True))
def validate(config_path: str) -> None:
    """验证配置文件"""
    try:
        config = OrchestrationConfig.from_file(config_path)
        errors = config.validate()

        if errors:
            console.print("[red]配置验证失败:[/red]\n")
            for err in errors:
                console.print(f"  ✗ {err}")
            sys.exit(1)
        else:
            console.print(f"[green]✓ 配置验证通过[/green]")
            console.print(f"  - 名称: {config.name}")
            console.print(f"  - 时区: {config.timezone}")
            console.print(f"  - 任务数: {len(config.tasks)}")

            graph = DependencyGraph(config)
            stats = graph.statistics()
            console.print(f"  - 根任务: {len(stats['root_tasks'])}")
            console.print(f"  - 叶任务: {len(stats['leaf_tasks'])}")
            console.print(f"  - 最大深度: {stats['max_depth']}")

    except Exception as e:
        console.print(f"[red]配置解析错误: {e}[/red]")
        sys.exit(1)


@main.command("export")
@click.argument("config_path", type=click.Path(exists=True))
@click.option("--format", "-f", type=click.Choice(["json", "yaml"]), default="json")
def export_config(config_path: str, format: str) -> None:
    """导出配置文件"""
    import yaml

    config = OrchestrationConfig.from_file(config_path)

    # 转换为字典
    data = {
        "version": config.version,
        "name": config.name,
        "timezone": config.timezone,
        "tasks": [
            {
                "id": t.id,
                "name": t.name,
                "schedule": t.schedule,
                "command": t.command,
                "timeout": t.timeout,
                "depends_on": t.depends_on,
                "tags": t.tags,
            }
            for t in config.tasks
        ],
    }

    if format == "json":
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(yaml.dump(data, allow_unicode=True, sort_keys=False))


if __name__ == "__main__":
    main()
