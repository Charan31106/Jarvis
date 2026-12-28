"""Local HTTP server powering the Jarvis desktop HUD and REST API."""

from __future__ import annotations

import json
import mimetypes
import re
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from jarvis_core import brain, config, routines, storage, system_ops, voice, watchers

BASE_DIR = config.get_app_dir()
WEB_DIR = config.get_resource_dir() / "web"

SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9._-]+\.png$")


class JarvisHandler(BaseHTTPRequestHandler):
    server_version = "JarvisHUD/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean and concise
        return

    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        # Allow up to 12 MB for base64 voice audio uploads
        raw = self.rfile.read(min(length, 12 * 1024 * 1024))
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _serve_file(self, path: Path, content_type: str | None = None) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        ctype = content_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store" if ctype.startswith("text/") else "max-age=3600")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if route == "/api/health":
            self._send_json({"ok": True, "assistant": config.load_config().get("assistant_name", "Jarvis")})
            return

        if route == "/api/status":
            force = qs.get("force", ["0"])[0] == "1"
            self._send_json(system_ops.get_system_status(force=force))
            return

        if route == "/api/alerts":
            self._send_json({"alerts": watchers.pop_alerts()})
            return

        if route == "/api/config":
            self._send_json(config.get_public_config())
            return

        if route == "/api/routines":
            self._send_json({"items": routines.list_routines()})
            return

        if route == "/api/history":
            self._send_json({"items": storage.list_history(80)})
            return

        if route == "/api/notes":
            search = qs.get("q", [""])[0]
            self._send_json({"items": storage.list_notes(search)})
            return

        if route == "/api/reminders":
            self._send_json({"items": storage.list_reminders(include_done=False)})
            return

        if route == "/api/clipboard":
            self._send_json({"items": storage.list_clipboard(30)})
            return

        if route.startswith("/api/screenshot/"):
            fname = route.split("/api/screenshot/", 1)[1]
            if not SAFE_FILENAME_RE.match(fname):
                self.send_error(HTTPStatus.BAD_REQUEST, "Invalid filename")
                return
            shot_path = system_ops.PICTURES_DIR / fname
            self._serve_file(shot_path, "image/png")
            return

        # Static web files
        if route == "/" or route == "":
            self._serve_file(WEB_DIR / "index.html", "text/html; charset=utf-8")
            return

        rel = route.lstrip("/")
        candidate = (WEB_DIR / rel).resolve()
        try:
            candidate.relative_to(WEB_DIR.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return
        self._serve_file(candidate)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        body = self._read_json()

        if route == "/api/command":
            text = str(body.get("text", "")).strip()
            result = brain.handle_command(text)
            self._send_json(result)
            return

        if route == "/api/confirm":
            cid = str(body.get("id", "")).strip()
            approved = bool(body.get("approved", False))
            result = brain.execute_confirmation(cid, approved)
            self._send_json(result)
            return

        if route == "/api/config":
            config.save_config(body)
            self._send_json(config.get_public_config())
            return

        if route == "/api/notes":
            content = str(body.get("content", "")).strip()
            title = str(body.get("title", "")).strip()
            if not content:
                self._send_json({"error": "Note content is required"}, status=400)
                return
            self._send_json(storage.add_note(content, title), status=201)
            return

        if route == "/api/reminders":
            message = str(body.get("message", "")).strip()
            due_at = body.get("due_at")
            if not message or due_at is None:
                self._send_json({"error": "message and due_at are required"}, status=400)
                return
            self._send_json(storage.add_reminder(message, float(due_at)), status=201)
            return

        if route == "/api/clipboard/copy":
            text = str(body.get("text", ""))
            ok = system_ops.set_clipboard_text(text)
            self._send_json({"ok": ok})
            return

        if route == "/api/history/clear":
            storage.clear_history()
            self._send_json({"ok": True})
            return

        if route == "/api/clipboard/clear":
            storage.clear_clipboard()
            self._send_json({"ok": True})
            return

        if route == "/api/reminders/done":
            rid = int(body.get("id", 0))
            self._send_json({"ok": storage.mark_reminder_done(rid)})
            return

        if route == "/api/quick/volume":
            action = str(body.get("action", "mute"))
            val = body.get("value")
            msg = system_ops.control_volume(action, int(val) if val is not None else None)
            self._send_json({"ok": True, "message": msg})
            return

        if route == "/api/quick/brightness":
            level = int(body.get("level", 70))
            msg = system_ops.set_brightness(level)
            self._send_json({"ok": True, "message": msg})
            return

        if route == "/api/quick/screenshot":
            self._send_json(system_ops.take_screenshot())
            return

        if route == "/api/media/open":
            import shutil, subprocess, webbrowser
            url = str(body.get("url", "")).strip()
            if url.startswith(("https://www.youtube.com/", "https://music.youtube.com/")):
                chrome = shutil.which("chrome") or shutil.which("chrome.exe")
                if not chrome:
                    for candidate in (
                        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                    ):
                        if Path(candidate).exists():
                            chrome = candidate
                            break
                if chrome:
                    subprocess.Popen([chrome, url])
                else:
                    webbrowser.open(url)
                self._send_json({"ok": True})
            else:
                self._send_json({"ok": False, "error": "Unsupported media URL"}, status=400)
            return

        if route == "/api/routines/run":
            rid = str(body.get("id", "")).strip()
            cfg = config.load_config()
            self._send_json(routines.run_routine(rid, user_name=cfg.get("user_name", "Sir")))
            return

        if route == "/api/vision/analyze":
            question = str(body.get("question", "What is on my screen?")).strip()
            cfg = config.load_config()
            res = brain.analyze_screen_with_gemini(question, cfg)
            storage.add_history("assistant", res["reply"], res.get("source", "vision"))
            self._send_json(res)
            return

        if route == "/api/voice/listen":
            timeout_s = int(body.get("timeout", 8))
            self._send_json(system_ops.listen_windows_mic(timeout_s))
            return

        if route == "/api/voice/start":
            self._send_json(voice.start_recording())
            return

        if route == "/api/voice/stop":
            self._send_json(voice.stop_and_transcribe())
            return

        if route == "/api/voice/cancel":
            self._send_json(voice.cancel_recording())
            return

        if route == "/api/voice/transcribe":
            audio_b64 = str(body.get("audio", ""))
            mime = str(body.get("mime_type", "audio/webm"))
            self._send_json(voice.transcribe_audio_base64(audio_b64, mime))
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path

        if route.startswith("/api/notes/"):
            try:
                nid = int(route.rsplit("/", 1)[1])
            except ValueError:
                self._send_json({"error": "Invalid note ID"}, status=400)
                return
            self._send_json({"ok": storage.delete_note(nid)})
            return

        if route.startswith("/api/reminders/"):
            try:
                rid = int(route.rsplit("/", 1)[1])
            except ValueError:
                self._send_json({"error": "Invalid reminder ID"}, status=400)
                return
            self._send_json({"ok": storage.delete_reminder(rid)})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")


def _open_hud_window(url: str) -> None:
    """Open the HUD in Edge/Chrome app mode so Jarvis feels like a native desktop app."""
    import subprocess
    import threading
    import time
    import webbrowser

    def _launcher() -> None:
        time.sleep(0.8)
        for browser_exe in (
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ):
            if Path(browser_exe).exists():
                try:
                    subprocess.Popen([browser_exe, f"--app={url}", "--window-size=1280,820"])
                    return
                except Exception:
                    pass
        webbrowser.open(url)

    threading.Thread(target=_launcher, daemon=True, name="jarvis-hud-open").start()


def main() -> None:
    storage.init_db()
    watchers.start_watchers()
    cfg = config.load_config()
    port = int(cfg.get("server_port", 8765))
    no_browser = "--no-browser" in sys.argv
    for arg in sys.argv[1:]:
        if arg.isdigit():
            port = int(arg)

    host = "127.0.0.1"
    url = f"http://{host}:{port}"
    httpd = ThreadingHTTPServer((host, port), JarvisHandler)
    print(f"JARVIS online at {url}")

    # Auto-open the HUD window when launched as standalone Jarvis.exe (or without --no-browser)
    if getattr(sys, "frozen", False) and not no_browser:
        _open_hud_window(url)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Jarvis...")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
