"""Smart multi-step routines / workflows for Jarvis."""

from __future__ import annotations

import datetime
import time
from typing import Any

from . import storage, system_ops

ROUTINES: dict[str, dict[str, Any]] = {
    "good_morning": {
        "id": "good_morning",
        "name": "Good Morning",
        "icon": "☀",
        "description": "Briefing with time, weather, battery, system stats, and active reminders",
        "triggers": ["good morning routine", "morning briefing", "start my day", "good morning jarvis"],
    },
    "work_mode": {
        "id": "work_mode",
        "name": "Work Mode",
        "icon": "⚡",
        "description": "Brightness 85%, Volume 30%, open VS Code & GitHub",
        "triggers": ["work mode", "start work", "coding mode", "dev mode"],
    },
    "focus_mode": {
        "id": "focus_mode",
        "name": "Focus Mode",
        "icon": "◎",
        "description": "Mute audio, Brightness 70%, set 25-min Pomodoro timer",
        "triggers": ["focus mode", "deep work", "study mode", "pomodoro mode"],
    },
    "chill_mode": {
        "id": "chill_mode",
        "name": "Chill Mode",
        "icon": "♫",
        "description": "Brightness 55%, Volume 50%, open YouTube",
        "triggers": ["chill mode", "relax mode", "entertainment mode", "break mode"],
    },
    "night_mode": {
        "id": "night_mode",
        "name": "Night Mode",
        "icon": "☾",
        "description": "Lowers brightness to 20%, Volume 25%, lists pending reminders",
        "triggers": ["night mode", "sleep mode", "wind down", "bedtime mode"],
    },
}


def list_routines() -> list[dict[str, Any]]:
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "icon": r["icon"],
            "description": r["description"],
        }
        for r in ROUTINES.values()
    ]


def match_routine(text: str) -> str | None:
    low = text.lower().strip(" .!?")
    for rid, r in ROUTINES.items():
        if low == rid.replace("_", " ") or low == f"run {rid.replace('_', ' ')}":
            return rid
        if any(t in low for t in r["triggers"]):
            return rid
    return None


def run_routine(routine_id: str, user_name: str = "Sir") -> dict[str, Any]:
    rid = routine_id.lower().strip().replace(" ", "_")
    if rid not in ROUTINES:
        return {"ok": False, "reply": f"Unknown routine: {routine_id}", "source": "local"}

    steps: list[str] = []
    refresh = None

    if rid == "good_morning":
        now_str = datetime.datetime.now().strftime("%A, %B %d · %I:%M %p")
        weather = system_ops.get_weather("")
        st = system_ops.get_system_status(force=True)
        bat = f"{st['battery_pct']}%" if st.get("battery_pct", -1) >= 0 else "AC"
        rems = storage.list_reminders(include_done=False)
        steps.append(f"Good morning, {user_name}! It's {now_str}.")
        steps.append(f"Weather: {weather}")
        steps.append(f"Laptop: Battery {bat}, CPU {st['cpu']}%, RAM {st['ram_pct']}%, Disk {st['disk_free_gb']} GB free.")
        steps.append(
            f"Reminders: {len(rems)} active reminder(s)."
            + (f" Next: \"{rems[0]['message']}\"." if rems else " Your schedule is clear.")
        )

    elif rid == "work_mode":
        steps.append("Activating Work Mode:")
        steps.append("• " + system_ops.set_brightness(85))
        steps.append("• " + system_ops.control_volume("set", 30))
        steps.append("• " + system_ops.open_app("vscode"))
        steps.append("• " + system_ops.open_website("github"))

    elif rid == "focus_mode":
        due_at = time.time() + 25 * 60
        storage.add_reminder("Pomodoro focus session complete — take a 5-min break!", due_at)
        refresh = "reminders"
        steps.append("Activating Focus Mode:")
        steps.append("• " + system_ops.set_brightness(70))
        steps.append("• " + system_ops.control_volume("mute"))
        steps.append("• Started a 25-minute Pomodoro timer.")

    elif rid == "chill_mode":
        steps.append("Activating Chill Mode:")
        steps.append("• " + system_ops.set_brightness(55))
        steps.append("• " + system_ops.control_volume("set", 50))
        steps.append("• " + system_ops.open_website("youtube"))

    elif rid == "night_mode":
        rems = storage.list_reminders(include_done=False)
        steps.append("Activating Night Mode:")
        steps.append("• " + system_ops.set_brightness(20))
        steps.append("• " + system_ops.control_volume("set", 25))
        if rems:
            steps.append(f"• Pending reminders ({len(rems)}): " + ", ".join(r["message"] for r in rems[:4]))
        else:
            steps.append("• No pending reminders. Rest well!")

    reply = "\n".join(steps)
    storage.add_history("assistant", reply, "routine")
    out: dict[str, Any] = {"ok": True, "routine": rid, "reply": reply, "source": "routine"}
    if refresh:
        out["refresh"] = refresh
    return out
