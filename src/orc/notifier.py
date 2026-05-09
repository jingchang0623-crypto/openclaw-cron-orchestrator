"""
通知模块
支持飞书、Webhook、日志等多种告警渠道
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from typing import Any, Optional
from urllib.request import Request, urlopen
from urllib.error import URLError

logger = logging.getLogger(__name__)


class Notifier:
    """Send alerts and notifications through multiple channels."""

    def __init__(self, notification_type: str = "log", webhook_url: Optional[str] = None):
        self.notification_type = notification_type
        self.webhook_url = webhook_url or os.environ.get("ORC_WEBHOOK_URL")

    def send_alert(self, title: str, message: str, level: str = "warning",
                   extra: Optional[dict] = None) -> bool:
        """Send an alert through the configured channel."""
        if self.notification_type == "feishu":
            return self._send_feishu(title, message, level, extra)
        elif self.notification_type == "webhook" and self.webhook_url:
            return self._send_webhook(title, message, level, extra)
        else:
            return self._send_log(title, message, level)

    def _send_feishu(self, title: str, message: str, level: str,
                     extra: Optional[dict]) -> bool:
        """Send alert via Feishu webhook."""
        if not self.webhook_url:
            logger.warning("Feishu webhook URL not configured")
            return False

        color_map = {"warning": "orange", "critical": "red", "info": "blue", "success": "green"}
        color = color_map.get(level, "grey")

        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": f"[Orchestrator] {title}"},
                    "template": color,
                },
                "elements": [
                    {"tag": "markdown", "content": message},
                ],
            },
        }

        if extra:
            fields = []
            for k, v in extra.items():
                fields.append(
                    {"is_short": True, "text": {"tag": "lark_md", "content": f"**{k}**: {v}"}}
                )
            payload["card"]["elements"].append({"tag": "column_set", "flex_mode": "bisect", "fields": fields})

        try:
            data = json.dumps(payload).encode("utf-8")
            req = Request(self.webhook_url, data=data, headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except (URLError, Exception) as e:
            logger.error(f"Failed to send Feishu alert: {e}")
            return False

    def _send_webhook(self, title: str, message: str, level: str,
                      extra: Optional[dict]) -> bool:
        """Send alert via generic webhook."""
        if not self.webhook_url:
            logger.warning("Webhook URL not configured")
            return False

        payload = {
            "title": f"[Orchestrator] {title}",
            "message": message,
            "level": level,
            "timestamp": datetime.now().isoformat(),
            "extra": extra,
        }

        try:
            data = json.dumps(payload).encode("utf-8")
            req = Request(self.webhook_url, data=data, headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except (URLError, Exception) as e:
            logger.error(f"Failed to send webhook alert: {e}")
            return False

    def _send_log(self, title: str, message: str, level: str) -> bool:
        """Log the alert (fallback channel)."""
        log_level = {
            "critical": logging.CRITICAL,
            "warning": logging.WARNING,
            "info": logging.INFO,
            "success": logging.INFO,
        }.get(level, logging.INFO)

        logger.log(log_level, f"[ALERT] {title}: {message}")
        return True

    def send_task_failure(self, task_id: str, error: str, attempt: int,
                          max_attempts: int) -> bool:
        """Send a task failure alert."""
        return self.send_alert(
            title=f"Task Failed: {task_id}",
            message=f"Task `{task_id}` failed on attempt {attempt}/{max_attempts}\n\nError: {error}",
            level="critical",
            extra={"task_id": task_id, "attempt": attempt, "max_attempts": max_attempts},
        )

    def send_health_report(self, health: dict[str, Any]) -> bool:
        """Send periodic health report."""
        s = health["summary"]
        return self.send_alert(
            title="Health Report",
            message=(
                f"Health Score: **{health['overall_score']}%**\n\n"
                f"Healthy: {s['healthy']} | Warning: {s['warning']} | "
                f"Critical: {s['critical']} | Unknown: {s['unknown']}"
            ),
            level="info" if health["overall_score"] >= 80 else "warning",
            extra={"score": health["overall_score"]},
        )
