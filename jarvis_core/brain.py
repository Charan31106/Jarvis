"""Hybrid command brain for Jarvis.

Combines:
1. Fast offline rule-based command engine (works immediately with zero API key).
2. Optional Gemini REST API integration with tool/function calling for open-ended
   reasoning and natural-language commands.
"""

from __future__ import annotations

import ast
import base64
import datetime
import json
import math
import operator
import random
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

from . import config, routines, storage, system_ops

# Pending actions requiring user confirmation in the HUD
_pending_lock = threading.Lock()
_pending_actions: dict[str, dict[str, Any]] = {}

JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "I told my laptop I needed a break, and now it won't stop sending me Kit-Kat ads.",
    "There are only 10 types of people in the world: those who understand binary and those who don't.",
    "Why did the developer go broke? Because he used up all his cache.",
    "Debugging is like being the detective in a crime movie where you are also the murderer.",
]

# Safe math evaluator
_MATH_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval_math(expr: str) -> float | None:
    cleaned = (
        expr.lower()
        .replace("x", "*")
        .replace("×", "*")
        .replace("÷", "/")
        .replace("^", "**")
        .replace("plus", "+")
        .replace("minus", "-")
        .replace("times", "*")
        .replace("divided by", "/")
        .replace("?", "")
        .strip()
    )
    if not re.match(r"^[0-9\.\s\+\-\*/\(\)%]+$", cleaned):
        return None
    if len(cleaned) > 100:
        return None
    try:
        tree = ast.parse(cleaned, mode="eval")

        def _eval(node: ast.AST) -> float:
            if isinstance(node, ast.Expression):
                return _eval(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return float(node.value)
            if isinstance(node, ast.BinOp) and type(node.op) in _MATH_OPS:
                left = _eval(node.left)
                right = _eval(node.right)
                if isinstance(node.op, ast.Pow) and abs(right) > 100:
                    raise ValueError("Exponent too large")
                return _MATH_OPS[type(node.op)](left, right)
            if isinstance(node, ast.UnaryOp) and type(node.op) in _MATH_OPS:
                return _MATH_OPS[type(node.op)](_eval(node.operand))
            raise ValueError("Unsupported expression")

        return _eval(tree)
    except Exception:
        return None


def _queue_confirmation(action_type: str, summary: str, payload: dict[str, Any]) -> dict[str, Any]:
    cid = uuid.uuid4().hex[:10]
    item = {
        "id": cid,
        "action_type": action_type,
        "summary": summary,
        "payload": payload,
        "created_at": time.time(),
    }
    with _pending_lock:
        _pending_actions[cid] = item
    return item


def execute_confirmation(confirm_id: str, approved: bool) -> dict[str, Any]:
    with _pending_lock:
        item = _pending_actions.pop(confirm_id, None)
    if not item:
        return {"reply": "That confirmation request has expired or was already handled.", "source": "local"}
    if not approved:
        reply = f"Cancelled: {item['summary']}"
        storage.add_history("assistant", reply, "local")
        return {"reply": reply, "source": "local", "cancelled": True}

    atype = item["action_type"]
    payload = item["payload"]
    if atype == "powershell":
        res = system_ops.run_powershell(payload["command"])
        reply = f"Command executed.\n{res['output']}"
    elif atype == "sleep":
        reply = system_ops.sleep_computer()
    elif atype == "organize_folder":
        reply = system_ops.execute_organize_folder(payload["folder"])
    else:
        reply = "Unknown confirmed action."

    storage.add_history("assistant", reply, "local")
    return {"reply": reply, "source": "local", "executed": True}


def _parse_duration_seconds(text: str) -> float | None:
    pattern = r"(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)"
    matches = re.findall(pattern, text.lower())
    if not matches:
        return None
    total = 0.0
    for val, unit in matches:
        num = float(val)
        if unit.startswith("h"):
            total += num * 3600
        elif unit.startswith("m"):
            total += num * 60
        else:
            total += num
    return total if total > 0 else None


def _format_duration(seconds: float) -> str:
    sec = int(round(seconds))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    parts = []
    if h:
        parts.append(f"{h} hour{'s' if h != 1 else ''}")
    if m:
        parts.append(f"{m} minute{'s' if m != 1 else ''}")
    if s or not parts:
        parts.append(f"{s} second{'s' if s != 1 else ''}")
    return " ".join(parts)


def _strip_wake_word(text: str, wake_word: str) -> str:
    low = text.lower().strip()
    ww = wake_word.lower().strip()
    for prefix in [ww, "jarvis", "hey jarvis", "ok jarvis", "okay jarvis"]:
        if prefix and low.startswith(prefix):
            stripped = text.strip()[len(prefix) :].lstrip(" ,.:;!-")
            if stripped:
                return stripped
    return text.strip()


def _try_local_command(raw_text: str, cfg: dict[str, Any]) -> dict[str, Any] | None:
    user_name = cfg.get("user_name") or "Sir"
    text = raw_text.strip()
    low = text.lower().strip(" .!?")

    # Greetings / identity
    if low in ("hi", "hello", "hey", "good morning", "good afternoon", "good evening", "jarvis"):
        hour = datetime.datetime.now().hour
        greet = "Good morning" if hour < 12 else ("Good afternoon" if hour < 18 else "Good evening")
        return {"reply": f"{greet}, {user_name}. All systems are online. How can I help?", "source": "local"}

    if any(p in low for p in ("who are you", "what are you", "introduce yourself")):
        return {
            "reply": (
                f"I am {cfg.get('assistant_name', 'Jarvis')}, your personal desktop AI assistant. "
                "I can open apps and websites, control volume and brightness, take screenshots, "
                "manage files, set reminders and timers, save notes, watch your clipboard, "
                "run PowerShell commands, check weather, and chat with Gemini AI."
            ),
            "source": "local",
        }

    if low in ("help", "what can you do", "commands", "show commands"):
        return {
            "reply": (
                "Here is what I can do:\n"
                "• AI Vision: \"what's on my screen?\", \"explain this error\", \"read my screen\"\n"
                "• Routines: \"good morning routine\", \"work mode\", \"focus mode\", \"chill mode\", \"night mode\"\n"
                "• Apps & Web: \"open notepad\", \"open chrome\", \"open youtube\", \"search python tutorials\"\n"
                "• System: \"volume 50\", \"volume up\", \"mute\", \"brightness 70\", \"battery\", \"system status\", \"lock screen\", \"take screenshot\"\n"
                "• Files: \"list downloads\", \"find report\", \"open desktop\", \"create folder Projects\", \"organize downloads\"\n"
                "• Productivity: \"remind me in 10 minutes to drink water\", \"set timer for 5 minutes\", \"note buy milk\", \"show notes\", \"clipboard\"\n"
                "• Tools: \"weather\", \"weather in Mumbai\", \"calculate 25 * 48\", \"run Get-Date\"\n"
                "• Shortcuts: Press Ctrl+K for Command Palette, Ctrl+Space for Voice."
            ),
            "source": "local",
        }

    # Smart Routines / Workflows
    matched_routine = routines.match_routine(low)
    if matched_routine:
        return routines.run_routine(matched_routine, user_name=user_name)

    # AI Screen Vision ("what's on my screen?", "explain this error", etc.)
    if any(
        phrase in low
        for phrase in (
            "what's on my screen",
            "whats on my screen",
            "what is on my screen",
            "look at my screen",
            "analyze my screen",
            "analyse my screen",
            "describe my screen",
            "read my screen",
            "explain this screen",
            "explain this error",
            "what error is on my screen",
            "see my screen",
            "check my screen",
        )
    ):
        return analyze_screen_with_gemini(text, cfg)

    # Clear / new conversation
    if low in ("new chat", "new conversation", "start a new conversation", "clear chat", "reset chat", "clear history"):
        storage.clear_history()
        return {"reply": f"Started a fresh conversation, {user_name}. How can I help?", "source": "local", "refresh": "history"}

    # Time & Date
    if re.search(r"\b(what(?:'s| is) the time|current time|time now|tell me the time)\b", low) or low == "time":
        now = datetime.datetime.now().strftime("%I:%M %p")
        return {"reply": f"The current time is {now}.", "source": "local"}

    if re.search(r"\b(what(?:'s| is) the date|today(?:'s)? date|what day is it)\b", low) or low == "date":
        today = datetime.datetime.now().strftime("%A, %B %d, %Y")
        return {"reply": f"Today is {today}.", "source": "local"}

    # Joke
    if "joke" in low:
        return {"reply": random.choice(JOKES), "source": "local"}

    # Math calculator
    m_calc = re.match(r"^(?:calculate|compute|what is|solve)\s+(.+)$", low)
    if m_calc:
        val = _safe_eval_math(m_calc.group(1))
        if val is not None:
            formatted = int(val) if math.isclose(val, round(val)) else round(val, 6)
            return {"reply": f"The answer is {formatted}.", "source": "local"}
    direct_math = _safe_eval_math(low)
    if direct_math is not None and re.search(r"[\+\-\*/\^]", low):
        formatted = int(direct_math) if math.isclose(direct_math, round(direct_math)) else round(direct_math, 6)
        return {"reply": f"{text} = {formatted}", "source": "local"}

    # Screenshot
    if any(k in low for k in ("screenshot", "screen shot", "capture screen", "capture my screen")):
        res = system_ops.take_screenshot()
        return {
            "reply": res["message"],
            "source": "local",
            "attachment": {"type": "image", "url": res.get("url"), "filename": res.get("filename")}
            if res.get("ok")
            else None,
        }

    # Lock / Sleep
    if any(k in low for k in ("lock screen", "lock my laptop", "lock computer", "lock pc", "lock workstation")):
        return {"reply": system_ops.lock_screen(), "source": "local"}

    if any(k in low for k in ("sleep laptop", "sleep computer", "sleep pc", "go to sleep", "put laptop to sleep")):
        confirm = _queue_confirmation("sleep", "Put your laptop to sleep", {})
        return {
            "reply": "Confirm putting your laptop to sleep?",
            "source": "local",
            "confirmation": confirm,
        }

    # Volume controls
    if "unmute" in low:
        return {"reply": system_ops.control_volume("unmute"), "source": "local"}
    if "mute" in low:
        return {"reply": system_ops.control_volume("mute"), "source": "local"}
    m_vol_set = re.search(r"(?:set\s+)?volume\s+(?:to\s+)?(\d{1,3})\s*%?", low)
    if m_vol_set:
        return {"reply": system_ops.control_volume("set", int(m_vol_set.group(1))), "source": "local"}
    if any(k in low for k in ("volume up", "increase volume", "turn up volume", "louder")):
        return {"reply": system_ops.control_volume("up", 12), "source": "local"}
    if any(k in low for k in ("volume down", "decrease volume", "turn down volume", "quieter", "lower volume")):
        return {"reply": system_ops.control_volume("down", 12), "source": "local"}

    # Brightness
    m_bright = re.search(r"brightness\s+(?:to\s+)?(\d{1,3})\s*%?", low)
    if m_bright:
        return {"reply": system_ops.set_brightness(int(m_bright.group(1))), "source": "local"}

    # Media controls & direct YouTube song playback
    if low in ("play", "pause", "pause music", "pause song", "stop music", "play pause", "resume music"):
        return {"reply": system_ops.media_key("play_pause"), "source": "local"}
    if low in ("next track", "next song", "skip song", "skip track"):
        return {"reply": system_ops.media_key("next"), "source": "local"}
    if low in ("previous track", "previous song", "prev song", "last song"):
        return {"reply": system_ops.media_key("previous"), "source": "local"}

    # Play / open on Spotify FIRST (so "play X on spotify" never hits YouTube!)
    m_spotify = re.match(
        r"^(?:play|put on|open)\s+(?:the\s+)?(?:song\s+|playlist\s+|album\s+|track\s+|artist\s+)?(.+?)\s+(?:on|in)\s+[\"']?spotify[\"']?$",
        text,
        flags=re.IGNORECASE,
    )
    if m_spotify:
        sp_query = m_spotify.group(1).strip().strip('"').strip("'")
        res = system_ops.play_spotify(sp_query)
        return {"reply": res["message"], "source": "local", "media": res}

    if low.replace('"', "").replace("'", "") in ("play spotify", "play on spotify", "play music on spotify", "play song on spotify", "play liked songs spotify"):
        sp_q = "liked songs" if "liked" in low else ""
        res = system_ops.play_spotify(sp_q)
        return {"reply": res["message"], "source": "local", "media": res}

    # Play a specific (or any) song in ONE single reusable player/tab (YouTube)
    if low in ("play music", "play song", "play a song", "play any song", "play some music", "play something", "put on music", "put on a song"):
        res = system_ops.play_youtube("trending hit songs official music video", open_browser=False)
        return {"reply": res["message"], "source": "local", "media": res}

    m_play_song = re.match(
        r"^(?:play|put on)\s+(?:the\s+)?(?:song\s+|music\s+|track\s+|video\s+)?(.+?)(?:\s+on\s+youtube(?:\s+music)?)?$",
        text,
        flags=re.IGNORECASE,
    )
    if m_play_song:
        song_query = m_play_song.group(1).strip().strip('"').strip("'")
        if "spotify" in song_query.lower():
            cleaned_sp = re.sub(r"\s*(?:on|in)?\s*spotify\s*", "", song_query, flags=re.IGNORECASE).strip()
            res = system_ops.play_spotify(cleaned_sp, open_browser=False)
            return {"reply": res["message"], "source": "local", "media": res}
        if song_query.lower() not in ("", "pause", "previous", "next"):
            res = system_ops.play_youtube(song_query, open_browser=False)
            return {"reply": res["message"], "source": "local", "media": res}

    # System status / Battery / Network
    if any(k in low for k in ("battery", "charge left", "charging")):
        st = system_ops.get_system_status(force=True)
        pct = st.get("battery_pct", -1)
        if pct < 0:
            return {"reply": "No battery detected (desktop/AC mode).", "source": "local"}
        charging = "and currently charging" if st.get("charging") else "on battery power"
        return {"reply": f"Battery is at {pct}% {charging}.", "source": "local"}

    if any(k in low for k in ("system status", "cpu", "ram usage", "memory usage", "disk space", "laptop status", "health")):
        st = system_ops.get_system_status(force=True)
        bat = f"{st['battery_pct']}%" if st.get("battery_pct", -1) >= 0 else "AC"
        return {
            "reply": (
                f"System telemetry for {st['hostname']}:\n"
                f"• CPU: {st['cpu']}%\n"
                f"• RAM: {st['ram_used_gb']} / {st['ram_total_gb']} GB ({st['ram_pct']}%)\n"
                f"• Disk C: {st['disk_free_gb']} GB free of {st['disk_total_gb']} GB ({st['disk_pct']}% used)\n"
                f"• Battery: {bat}\n"
                f"• Uptime: {st['uptime_hours']} hours\n"
                f"• Local IP: {st['ip']}"
            ),
            "source": "local",
        }

    if any(k in low for k in ("wifi", "wi-fi", "network info", "my ip", "ip address")):
        net = system_ops.get_network_info()
        return {
            "reply": (
                f"Network status:\n"
                f"• Hostname: {net['hostname']}\n"
                f"• Local IP: {net['ip']}\n"
                f"• Wi-Fi: {net['wifi_ssid']} (Signal: {net['wifi_signal']})"
            ),
            "source": "local",
        }

    # Weather
    m_weather = re.match(r"^(?:what(?:'s| is) the )?weather(?:\s+(?:in|at|for)\s+(.+))?$", low)
    if m_weather:
        city = m_weather.group(1) or ""
        return {"reply": system_ops.get_weather(city), "source": "local"}

    # Reminders & Timers
    if low.startswith(("remind me", "set reminder", "set a reminder", "add reminder", "set timer", "set a timer", "timer for")):
        secs = _parse_duration_seconds(low)
        if secs:
            due_at = time.time() + secs
            msg = text
            m_to = re.search(r"\bto\s+(.+)$", text, flags=re.IGNORECASE)
            if m_to:
                msg = m_to.group(1).strip()
            elif "timer" in low:
                msg = f"Timer finished ({_format_duration(secs)})"
            else:
                msg = re.sub(r"^(?:remind me|set (?:a )?reminder|add reminder)\s*", "", text, flags=re.IGNORECASE).strip() or "Reminder"
            storage.add_reminder(msg, due_at)
            due_str = datetime.datetime.fromtimestamp(due_at).strftime("%I:%M:%S %p")
            return {
                "reply": f"Got it, {user_name}. I'll remind you to '{msg}' in {_format_duration(secs)} (at {due_str}).",
                "source": "local",
                "refresh": "reminders",
            }

    if any(k in low for k in ("show reminders", "list reminders", "my reminders", "show timers")):
        items = storage.list_reminders()
        if not items:
            return {"reply": "You have no active reminders.", "source": "local"}
        lines = []
        for r in items[:10]:
            when = datetime.datetime.fromtimestamp(r["due_at"]).strftime("%I:%M %p, %b %d")
            lines.append(f"• {r['message']} — {when}")
        return {"reply": "Active reminders:\n" + "\n".join(lines), "source": "local", "refresh": "reminders"}

    # Notes
    m_note = re.match(r"^(?:take a note|make a note|save note|add note|note)(?:\s*:\s*|\s+)(.+)$", text, flags=re.IGNORECASE)
    if m_note and not low.startswith(("notes", "note list")):
        note = storage.add_note(m_note.group(1))
        return {"reply": f"Saved note: \"{note['content']}\"", "source": "local", "refresh": "notes"}

    if any(k in low for k in ("show notes", "list notes", "my notes", "read notes")):
        notes = storage.list_notes()
        if not notes:
            return {"reply": "You don't have any saved notes yet.", "source": "local"}
        lines = [f"• [{n['id']}] {n['content']}" for n in notes[:10]]
        return {"reply": "Your saved notes:\n" + "\n".join(lines), "source": "local", "refresh": "notes"}

    # Clipboard
    if low in ("clipboard", "show clipboard", "what is in my clipboard", "read clipboard", "clipboard history"):
        items = storage.list_clipboard(8)
        if not items:
            cur = system_ops.get_clipboard_text()
            return {"reply": f"Current clipboard: {cur}" if cur else "Your clipboard is empty.", "source": "local"}
        lines = [f"• {i['content'][:90]}" for i in items[:5]]
        return {"reply": "Recent clipboard items:\n" + "\n".join(lines), "source": "local", "refresh": "clipboard"}

    m_copy = re.match(r"^(?:copy|clipboard set)\s+(.+)$", text, flags=re.IGNORECASE)
    if m_copy:
        ok = system_ops.set_clipboard_text(m_copy.group(1))
        return {"reply": "Copied to clipboard." if ok else "Failed to write to clipboard.", "source": "local"}

    # File & Folder operations
    m_org = re.match(r"^organize\s+(?:my\s+)?(.+?)(?:\s+folder)?$", low)
    if m_org:
        folder_name = m_org.group(1).strip()
        preview = system_ops.preview_organize_folder(folder_name)
        if not preview.get("ok"):
            return {"reply": preview.get("message", "Could not inspect folder."), "source": "local"}
        if preview["total"] == 0:
            return {"reply": f"There are no loose files to organize in {folder_name}.", "source": "local"}
        summary_lines = [f"{cat}: {len(files)} file(s)" for cat, files in preview["plan"].items()]
        summary = f"Organize {preview['total']} files in {folder_name} ({', '.join(summary_lines)})"
        confirm = _queue_confirmation("organize_folder", summary, {"folder": folder_name})
        return {
            "reply": f"I scanned {folder_name}. Ready to move {preview['total']} files:\n• " + "\n• ".join(summary_lines),
            "source": "local",
            "confirmation": confirm,
        }

    m_create_dir = re.match(r"^(?:create|make|new)\s+folder\s+(.+?)(?:\s+(?:on|in)\s+(desktop|documents|downloads|pictures))?$", text, flags=re.IGNORECASE)
    if m_create_dir:
        fname = m_create_dir.group(1).strip()
        loc = m_create_dir.group(2) or "desktop"
        return {"reply": system_ops.create_folder(fname, loc), "source": "local"}

    m_list = re.match(r"^(?:list|show files in|what's in|whats in)\s+(?:my\s+)?(.+?)(?:\s+folder)?$", low)
    if m_list:
        target = m_list.group(1).strip()
        if target in system_ops.FOLDER_ALIASES or "\\" in target or "/" in target:
            res = system_ops.list_folder(target)
            if not res.get("ok"):
                return {"reply": res["message"], "source": "local"}
            items = res["items"]
            if not items:
                return {"reply": f"{res['folder']} is empty.", "source": "local"}
            lines = [f"{'📁' if i['is_dir'] else '📄'} {i['name']}" for i in items[:18]]
            return {"reply": f"Contents of {res['folder']}:\n" + "\n".join(lines), "source": "local"}

    m_find = re.match(r"^(?:find|locate)\s+(?:file|folder|files)?\s*(.+)$", low)
    if m_find:
        q = m_find.group(1).strip()
        hits = system_ops.find_files(q)
        if not hits:
            return {"reply": f"I couldn't find any files matching '{q}' in Desktop, Documents, or Downloads.", "source": "local"}
        return {"reply": f"Found {len(hits)} match(es):\n• " + "\n• ".join(hits[:12]), "source": "local"}

    # Web search & YouTube playback
    m_yt = re.match(r"^(?:search youtube for|youtube search|youtube)\s+(.+)$", text, flags=re.IGNORECASE)
    if m_yt:
        return {"reply": system_ops.web_search(m_yt.group(1), "youtube"), "source": "local"}

    m_wiki = re.match(r"^(?:wikipedia|wiki)\s+(.+)$", text, flags=re.IGNORECASE)
    if m_wiki:
        return {"reply": system_ops.web_search(m_wiki.group(1), "wikipedia"), "source": "local"}

    m_search = re.match(r"^(?:search|google|search google for|look up)\s+(.+)$", text, flags=re.IGNORECASE)
    if m_search:
        return {"reply": system_ops.web_search(m_search.group(1), "google"), "source": "local"}

    # Open folder / website / app
    m_open = re.match(r"^(?:open|launch|start|run app)\s+(.+)$", text, flags=re.IGNORECASE)
    if m_open:
        target = m_open.group(1).strip()
        if target.lower() in system_ops.FOLDER_ALIASES:
            return {"reply": system_ops.open_folder(target), "source": "local"}
        if target.lower() in system_ops.KNOWN_SITES or target.lower().startswith(("http://", "https://")):
            return {"reply": system_ops.open_website(target), "source": "local"}
        return {"reply": system_ops.open_app(target), "source": "local"}

    # Explicit PowerShell command
    m_ps = re.match(r"^(?:run|powershell|ps|cmd|exec|execute)\s+(.+)$", text, flags=re.IGNORECASE)
    if m_ps:
        ps_cmd = m_ps.group(1).strip()
        risk = system_ops.classify_ps_command(ps_cmd)
        if risk == "confirm" or not cfg.get("auto_confirm_safe_ps", True):
            confirm = _queue_confirmation("powershell", f"Run PowerShell: {ps_cmd}", {"command": ps_cmd})
            return {
                "reply": f"This command requires your approval before running:\n`{ps_cmd}`",
                "source": "local",
                "confirmation": confirm,
            }
        res = system_ops.run_powershell(ps_cmd)
        return {"reply": f"PowerShell output:\n{res['output']}", "source": "local"}

    return None


# --- Gemini API (Optional) ---
GEMINI_TOOLS = [
    {
        "functionDeclarations": [
            {
                "name": "open_app",
                "description": "Open a desktop application on Windows by name (e.g., notepad, calculator, chrome, vscode, explorer, settings).",
                "parameters": {"type": "OBJECT", "properties": {"name": {"type": "STRING"}}, "required": ["name"]},
            },
            {
                "name": "open_website",
                "description": "Open a website URL or well-known site name in the browser.",
                "parameters": {"type": "OBJECT", "properties": {"target": {"type": "STRING"}}, "required": ["target"]},
            },
            {
                "name": "play_spotify",
                "description": "Open Spotify for a song, playlist, artist, or 'liked songs'. ALWAYS use this when the user mentions Spotify.",
                "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}}, "required": ["query"]},
            },
            {
                "name": "play_youtube",
                "description": "Search YouTube for a song/music/video, resolve the top playable video ID, and immediately open its direct watch URL with autoplay so the music actually starts playing. ALWAYS use this when the user asks to play a song, play music, or put on a track.",
                "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}}, "required": ["query"]},
            },
            {
                "name": "web_search",
                "description": "Search the web on google, youtube, wikipedia, or github.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"query": {"type": "STRING"}, "engine": {"type": "STRING"}},
                    "required": ["query"],
                },
            },
            {
                "name": "control_volume",
                "description": "Control laptop volume: up, down, mute, unmute, or set (0-100).",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"action": {"type": "STRING"}, "value": {"type": "INTEGER"}},
                    "required": ["action"],
                },
            },
            {
                "name": "set_brightness",
                "description": "Set screen brightness between 5 and 100.",
                "parameters": {"type": "OBJECT", "properties": {"level": {"type": "INTEGER"}}, "required": ["level"]},
            },
            {
                "name": "take_screenshot",
                "description": "Capture a screenshot of the laptop screen.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "look_at_screen",
                "description": "Capture a screenshot and analyze what is currently visible on the user's laptop screen with AI vision.",
                "parameters": {"type": "OBJECT", "properties": {"question": {"type": "STRING"}}},
            },
            {
                "name": "run_routine",
                "description": "Run a multi-step routine: good_morning, work_mode, focus_mode, chill_mode, or night_mode.",
                "parameters": {"type": "OBJECT", "properties": {"routine_id": {"type": "STRING"}}, "required": ["routine_id"]},
            },
            {
                "name": "get_system_status",
                "description": "Get CPU, RAM, disk, battery, uptime, and IP telemetry.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "get_weather",
                "description": "Get current weather for a city (or local area if empty).",
                "parameters": {"type": "OBJECT", "properties": {"city": {"type": "STRING"}}},
            },
            {
                "name": "add_note",
                "description": "Save a persistent note for the user.",
                "parameters": {"type": "OBJECT", "properties": {"content": {"type": "STRING"}}, "required": ["content"]},
            },
            {
                "name": "add_reminder",
                "description": "Set a reminder or timer relative to now in seconds.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"message": {"type": "STRING"}, "seconds_from_now": {"type": "INTEGER"}},
                    "required": ["message", "seconds_from_now"],
                },
            },
            {
                "name": "find_files",
                "description": "Search Desktop, Documents, and Downloads for files matching a query.",
                "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}}, "required": ["query"]},
            },
            {
                "name": "open_folder",
                "description": "Open a folder on Windows (e.g., desktop, documents, downloads, pictures, or absolute path).",
                "parameters": {"type": "OBJECT", "properties": {"name": {"type": "STRING"}}, "required": ["name"]},
            },
            {
                "name": "create_folder",
                "description": "Create a new folder on desktop, documents, downloads, or pictures.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"name": {"type": "STRING"}, "location": {"type": "STRING"}},
                    "required": ["name"],
                },
            },
            {
                "name": "list_folder",
                "description": "List files and subfolders in a folder (desktop, documents, downloads, etc.).",
                "parameters": {"type": "OBJECT", "properties": {"name": {"type": "STRING"}}},
            },
            {
                "name": "lock_screen",
                "description": "Lock the Windows laptop screen.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "media_key",
                "description": "Control media playback: play_pause, next, previous, or stop.",
                "parameters": {"type": "OBJECT", "properties": {"action": {"type": "STRING"}}, "required": ["action"]},
            },
            {
                "name": "list_notes",
                "description": "List all saved notes.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "list_reminders",
                "description": "List active reminders and timers.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "get_network_info",
                "description": "Get Wi-Fi SSID, signal strength, hostname, and local IP address.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "run_powershell",
                "description": "Propose or run a safe read-only PowerShell command. Destructive commands always require user confirmation.",
                "parameters": {"type": "OBJECT", "properties": {"command": {"type": "STRING"}}, "required": ["command"]},
            },
        ]
    }
]


def _execute_tool(name: str, args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Run a Gemini-requested tool. Returns (tool_result, pending_confirmation)."""
    if name == "open_app":
        return {"result": system_ops.open_app(str(args.get("name", "")))}, None
    if name == "open_website":
        return {"result": system_ops.open_website(str(args.get("target", "")))}, None
    if name == "play_spotify":
        return system_ops.play_spotify(str(args.get("query", ""))), None
    if name == "play_youtube":
        return system_ops.play_youtube(str(args.get("query", "")), open_browser=False), None
    if name == "web_search":
        return {"result": system_ops.web_search(str(args.get("query", "")), str(args.get("engine", "google")))}, None
    if name == "control_volume":
        val = args.get("value")
        return {"result": system_ops.control_volume(str(args.get("action", "up")), int(val) if val is not None else None)}, None
    if name == "set_brightness":
        return {"result": system_ops.set_brightness(int(args.get("level", 70)))}, None
    if name == "take_screenshot":
        return system_ops.take_screenshot(), None
    if name == "look_at_screen":
        cfg = config.load_config()
        q = str(args.get("question", "What is currently on my screen?"))
        res = analyze_screen_with_gemini(q, cfg)
        return {"analysis": res.get("reply", ""), "attachment": res.get("attachment")}, None
    if name == "run_routine":
        cfg = config.load_config()
        return routines.run_routine(str(args.get("routine_id", "")), user_name=cfg.get("user_name", "Sir")), None
    if name == "get_system_status":
        return system_ops.get_system_status(force=True), None
    if name == "get_weather":
        return {"result": system_ops.get_weather(str(args.get("city", "")))}, None
    if name == "add_note":
        return storage.add_note(str(args.get("content", ""))), None
    if name == "add_reminder":
        secs = max(1, int(args.get("seconds_from_now", 60)))
        r = storage.add_reminder(str(args.get("message", "Reminder")), time.time() + secs)
        return {"result": f"Reminder set for {_format_duration(secs)} from now.", "reminder": r}, None
    if name == "find_files":
        hits = system_ops.find_files(str(args.get("query", "")))
        return {"matches": hits}, None
    if name == "open_folder":
        return {"result": system_ops.open_folder(str(args.get("name", "desktop")))}, None
    if name == "create_folder":
        return {"result": system_ops.create_folder(str(args.get("name", "")), str(args.get("location", "desktop")))}, None
    if name == "list_folder":
        return system_ops.list_folder(str(args.get("name", "desktop"))), None
    if name == "lock_screen":
        return {"result": system_ops.lock_screen()}, None
    if name == "media_key":
        return {"result": system_ops.media_key(str(args.get("action", "play_pause")))}, None
    if name == "list_notes":
        return {"notes": storage.list_notes()}, None
    if name == "list_reminders":
        return {"reminders": storage.list_reminders()}, None
    if name == "get_network_info":
        return system_ops.get_network_info(), None
    if name == "run_powershell":
        cmd = str(args.get("command", "")).strip()
        if system_ops.classify_ps_command(cmd) == "confirm":
            confirm = _queue_confirmation("powershell", f"Run PowerShell: {cmd}", {"command": cmd})
            return {"status": "awaiting_user_confirmation", "command": cmd}, confirm
        return system_ops.run_powershell(cmd), None
    return {"error": f"Unknown tool: {name}"}, None


def analyze_screen_with_gemini(question: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """Capture a screenshot of the laptop and analyze it with Gemini 2.5 Flash Vision."""
    shot = system_ops.take_screenshot()
    if not shot.get("ok"):
        return {"reply": shot.get("message", "Failed to capture screenshot."), "source": "local"}

    attachment = {
        "type": "image",
        "url": shot.get("url"),
        "filename": shot.get("filename"),
    }

    api_key = cfg.get("gemini_api_key", "").strip()
    if not api_key:
        return {
            "reply": (
                f"{shot['message']} Add your Gemini API key in Settings so I can visually analyze "
                "and explain what's on your screen."
            ),
            "source": "local",
            "attachment": attachment,
        }

    shot_path = system_ops.PICTURES_DIR / shot["filename"]
    try:
        img_b64 = base64.b64encode(shot_path.read_bytes()).decode("ascii")
    except Exception as exc:
        return {"reply": f"Screenshot captured, but could not read image: {exc}", "source": "error", "attachment": attachment}

    model = cfg.get("gemini_model", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    prompt = (
        f"You are {cfg.get('assistant_name', 'Jarvis')}, looking at {cfg.get('user_name', 'Sir')}'s Windows laptop screen. "
        f"User question: \"{question}\". "
        "Give a clear, concise, voice-friendly answer describing what matters (e.g., summarize the page, explain errors, "
        "or suggest the next action)."
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/png", "data": img_b64}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.35, "maxOutputTokens": 550},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
        text = "\n".join(p.get("text", "") for p in parts if "text" in p).strip() or "I captured the screen but couldn't summarize it."
        return {"reply": text, "source": "vision", "attachment": attachment}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            msg = json.loads(err_body).get("error", {}).get("message", err_body[:200])
        except Exception:
            msg = err_body[:200]
        return {"reply": f"Gemini Vision error ({exc.code}): {msg}", "source": "error", "attachment": attachment}
    except Exception as exc:
        return {"reply": f"Could not analyze screen: {exc}", "source": "error", "attachment": attachment}


def _ask_gemini(user_text: str, cfg: dict[str, Any]) -> dict[str, Any]:
    api_key = cfg.get("gemini_api_key", "").strip()
    model = cfg.get("gemini_model", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    recent = storage.list_history(12)
    contents: list[dict[str, Any]] = []
    for h in recent[:-1]:
        role = "user" if h["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": h["text"]}]})
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    system_prompt = (
        f"You are {cfg.get('assistant_name', 'Jarvis')}, a sharp, loyal, concise desktop AI assistant "
        f"running locally on {cfg.get('user_name', 'Sir')}'s Windows laptop. "
        "Keep answers concise and voice-friendly. Use the provided tools when the user wants actions performed on the laptop."
    )

    body = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "tools": GEMINI_TOOLS,
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 700},
    }

    def _call(payload: dict[str, Any]) -> dict[str, Any]:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        data = _call(body)
        candidates = data.get("candidates") or []
        if not candidates:
            return {"reply": "Gemini didn't return a response.", "source": "gemini"}
        parts = candidates[0].get("content", {}).get("parts", [])
        fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        pending_confirmation = None
        attachment = None
        media = None

        if fn_calls:
            fn_responses = []
            for fc in fn_calls:
                fname = fc.get("name", "")
                fargs = fc.get("args", {}) or {}
                tool_res, conf = _execute_tool(fname, fargs)
                if conf:
                    pending_confirmation = conf
                if fname in ("play_youtube", "play_spotify") and isinstance(tool_res, dict) and tool_res.get("url"):
                    media = tool_res
                if fname in ("take_screenshot", "look_at_screen") and isinstance(tool_res, dict):
                    if tool_res.get("ok") and tool_res.get("url"):
                        attachment = {
                            "type": "image",
                            "url": tool_res.get("url"),
                            "filename": tool_res.get("filename"),
                        }
                    elif isinstance(tool_res.get("attachment"), dict):
                        attachment = tool_res["attachment"]
                fn_responses.append({"functionResponse": {"name": fname, "response": tool_res}})

            contents.append(candidates[0]["content"])
            contents.append({"role": "user", "parts": fn_responses})
            follow_body = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {"temperature": 0.5, "maxOutputTokens": 600},
            }
            data2 = _call(follow_body)
            parts2 = (data2.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            reply_text = "\n".join(p.get("text", "") for p in parts2 if "text" in p).strip()
        else:
            reply_text = "\n".join(p.get("text", "") for p in parts if "text" in p).strip()

        if not reply_text:
            reply_text = "Done."
        out: dict[str, Any] = {"reply": reply_text, "source": "gemini"}
        if pending_confirmation:
            out["confirmation"] = pending_confirmation
        if attachment:
            out["attachment"] = attachment
        if media:
            out["media"] = media
        return out
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            msg = json.loads(err_body).get("error", {}).get("message", err_body[:200])
        except Exception:
            msg = err_body[:200]
        return {"reply": f"Gemini API error ({exc.code}): {msg}", "source": "error"}
    except Exception as exc:
        return {"reply": f"Could not reach Gemini API: {exc}", "source": "error"}


def handle_command(raw_text: str) -> dict[str, Any]:
    cfg = config.load_config()
    text = raw_text.strip()
    if not text:
        return {"reply": "I'm listening. Give me a command.", "source": "local"}

    storage.add_history("user", text, "user")
    cleaned = _strip_wake_word(text, cfg.get("wake_word", "hey jarvis"))

    # 1. Try fast local command engine first
    local_res = _try_local_command(cleaned, cfg)
    if local_res is not None:
        storage.add_history("assistant", local_res["reply"], local_res.get("source", "local"))
        return local_res

    # 2. If Gemini API key is configured, use Gemini with tool calling
    if cfg.get("gemini_api_key", "").strip():
        gem_res = _ask_gemini(cleaned, cfg)
        storage.add_history("assistant", gem_res["reply"], gem_res.get("source", "gemini"))
        return gem_res

    # 3. Friendly fallback guiding the user
    fallback = (
        f"I didn't match '{cleaned}' to a built-in command yet. "
        "Try saying \"help\" to see all offline commands, prefix with \"run \" for PowerShell, "
        "or add a free Gemini API key in Settings to unlock full AI conversation and natural-language commands."
    )
    storage.add_history("assistant", fallback, "local")
    return {"reply": fallback, "source": "local"}
