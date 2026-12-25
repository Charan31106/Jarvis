"""Background watchers for Jarvis: reminders/timers and clipboard history."""

from __future__ import annotations

import threading
import time
from typing import Any

from . import config, storage, system_ops

_alert_lock = threading.Lock()
_pending_alerts: list[dict[str, Any]] = []
_started = False


def pop_alerts() -> list[dict[str, Any]]:
    with _alert_lock:
        alerts = list(_pending_alerts)
        _pending_alerts.clear()
    return alerts


def push_alert(title: str, message: str, kind: str = "reminder", data: dict[str, Any] | None = None) -> None:
    with _alert_lock:
        _pending_alerts.append(
            {
                "id": f"{time.time():.4f}",
                "title": title,
                "message": message,
                "kind": kind,
                "data": data or {},
                "created_at": time.time(),
            }
        )


def _reminder_loop() -> None:
    while True:
        try:
            due = storage.pop_due_reminders()
            for r in due:
                push_alert(
                    title="Reminder",
                    message=r["message"],
                    kind="reminder",
                    data={"reminder_id": r["id"]},
                )
        except Exception:
            pass
        time.sleep(1.0)


def _clipboard_loop() -> None:
    last_seen = ""
    while True:
        try:
            cfg = config.load_config()
            if cfg.get("clipboard_watcher", True):
                current = system_ops.get_clipboard_text()
                if current and current != last_seen:
                    last_seen = current
                    storage.add_clipboard(current)
        except Exception:
            pass
        time.sleep(2.5)


def start_watchers() -> None:
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_reminder_loop, daemon=True, name="jarvis-reminders").start()
    threading.Thread(target=_clipboard_loop, daemon=True, name="jarvis-clipboard").start()
