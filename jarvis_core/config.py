"""Configuration management for Jarvis.

Stores user preferences and optional Gemini API key locally in data/config.json.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any


def get_app_dir() -> Path:
    """Writable directory next to Jarvis.exe (when frozen) or project root (when running from source)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_resource_dir() -> Path:
    """Read-only bundled resources directory (PyInstaller _MEIPASS or project root)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


BASE_DIR = get_app_dir()
RESOURCE_DIR = get_resource_dir()
DATA_DIR = BASE_DIR / "data"
CONFIG_PATH = DATA_DIR / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "assistant_name": "Jarvis",
    "user_name": "Sir",
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash",
    "voice_enabled": True,
    "voice_engine": "auto",
    "voice_lang": "en-IN",
    "voice_name": "",
    "voice_rate": 1.0,
    "voice_pitch": 1.0,
    "wake_word": "hey jarvis",
    "auto_confirm_safe_ps": True,
    "clipboard_watcher": True,
    "server_port": 8765,
}

_lock = threading.Lock()


def ensure_data_dir() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR


def load_config() -> dict[str, Any]:
    ensure_data_dir()
    cfg = dict(DEFAULT_CONFIG)
    with _lock:
        if CONFIG_PATH.exists():
            try:
                saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    cfg.update(saved)
            except Exception:
                pass
    # Allow environment variable override if user set GEMINI_API_KEY
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key and not cfg.get("gemini_api_key"):
        cfg["gemini_api_key"] = env_key
    return cfg


def save_config(updates: dict[str, Any]) -> dict[str, Any]:
    ensure_data_dir()
    with _lock:
        current = dict(DEFAULT_CONFIG)
        if CONFIG_PATH.exists():
            try:
                saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    current.update(saved)
            except Exception:
                pass
        for key, value in updates.items():
            if key not in DEFAULT_CONFIG:
                continue
            if key == "gemini_api_key":
                # Empty string means "do not overwrite" unless explicit clear flag is sent
                if value is None:
                    continue
                if isinstance(value, str) and value.strip() == "" and not updates.get("clear_gemini_api_key"):
                    continue
                current[key] = str(value).strip()
            elif key in ("voice_enabled", "auto_confirm_safe_ps", "clipboard_watcher"):
                current[key] = bool(value)
            elif key in ("voice_rate", "voice_pitch"):
                try:
                    current[key] = max(0.5, min(2.0, float(value)))
                except (TypeError, ValueError):
                    pass
            elif key == "server_port":
                try:
                    current[key] = max(1024, min(65535, int(value)))
                except (TypeError, ValueError):
                    pass
            else:
                current[key] = str(value).strip()
        if updates.get("clear_gemini_api_key"):
            current["gemini_api_key"] = ""
        CONFIG_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return load_config()


def get_public_config() -> dict[str, Any]:
    cfg = load_config()
    key = cfg.get("gemini_api_key", "")
    masked = ""
    if key:
        masked = f"{key[:4]}...{key[-4:]}" if len(key) > 10 else "****"
    return {
        "assistant_name": cfg["assistant_name"],
        "user_name": cfg["user_name"],
        "gemini_configured": bool(key),
        "gemini_key_masked": masked,
        "gemini_model": cfg["gemini_model"],
        "voice_enabled": cfg["voice_enabled"],
        "voice_engine": cfg["voice_engine"],
        "voice_lang": cfg["voice_lang"],
        "voice_name": cfg["voice_name"],
        "voice_rate": cfg["voice_rate"],
        "voice_pitch": cfg["voice_pitch"],
        "wake_word": cfg["wake_word"],
        "auto_confirm_safe_ps": cfg["auto_confirm_safe_ps"],
        "clipboard_watcher": cfg["clipboard_watcher"],
        "server_port": cfg["server_port"],
    }
