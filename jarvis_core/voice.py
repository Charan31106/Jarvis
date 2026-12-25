"""High-accuracy voice recording and transcription for Jarvis.

Supports TWO capture paths:
1. Browser MediaRecorder upload (modern WASAPI via Chrome/Edge/WebView) -> Gemini 2.5 Flash
   audio transcription (recommended; bypasses legacy MCI quirks on Realtek SST laptops).
2. Windows built-in winmm.dll (MCI) fallback recorder for environments without getUserMedia.
"""

from __future__ import annotations

import base64
import ctypes
import json
import struct
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

from . import config, system_ops

ALIAS = "jarvis_mic_rec"
TMP_WAV = config.DATA_DIR / "_voice_capture.wav"

_lock = threading.Lock()
_is_recording = False
_started_at = 0.0
_stop_event = threading.Event()
_done_event = threading.Event()
_cancel_flag = False
_rec_result: dict[str, Any] = {}
_rec_thread: threading.Thread | None = None
_winmm = ctypes.windll.winmm


def _mci(cmd: str) -> tuple[int, str]:
    buf = ctypes.create_unicode_buffer(256)
    rc = _winmm.mciSendStringW(cmd, buf, 255, 0)
    if rc != 0:
        err_buf = ctypes.create_unicode_buffer(256)
        _winmm.mciGetErrorStringW(rc, err_buf, 255)
        return rc, err_buf.value
    return 0, buf.value


def _recorder_worker() -> None:
    """Runs all MCI calls on ONE dedicated thread (MCI aliases are thread-local)."""
    global _is_recording, _rec_result
    _mci(f"close {ALIAS}")
    if TMP_WAV.exists():
        try:
            TMP_WAV.unlink()
        except Exception:
            pass

    rc, err = _mci(f"open new type waveaudio alias {ALIAS}")
    if rc != 0:
        _rec_result = {"ok": False, "error": "open-failed", "message": f"Could not open microphone: {err}"}
        _is_recording = False
        _done_event.set()
        return

    rc_fmt, _ = _mci(
        f"set {ALIAS} time format ms bitspersample 16 channels 1 "
        "samplespersec 16000 alignment 2 bytespersec 32000"
    )
    if rc_fmt != 0:
        _mci(f"set {ALIAS} time format ms")

    rc_rec, err_rec = _mci(f"record {ALIAS}")
    if rc_rec != 0:
        _mci(f"close {ALIAS}")
        _rec_result = {"ok": False, "error": "rec-failed", "message": f"Microphone failed to start: {err_rec}"}
        _is_recording = False
        _done_event.set()
        return

    _is_recording = True
    _rec_result = {"ok": True, "recording": True}
    _done_event.set()

    # Wait until stop or cancel (max 30s safety cap)
    _stop_event.wait(timeout=30.0)

    _mci(f"stop {ALIAS}")
    if _cancel_flag:
        _mci(f"close {ALIAS}")
        if TMP_WAV.exists():
            try:
                TMP_WAV.unlink()
            except Exception:
                pass
        _is_recording = False
        _rec_result = {"ok": True, "cancelled": True}
        return

    rc_save, err_save = _mci(f'save {ALIAS} "{TMP_WAV}"')
    _mci(f"close {ALIAS}")
    _is_recording = False
    if rc_save != 0 or not TMP_WAV.exists():
        _rec_result = {"ok": False, "error": "save-failed", "message": f"Failed to save audio: {err_save}"}
    else:
        _rec_result = {"ok": True, "saved": True}


def is_recording() -> bool:
    with _lock:
        return _is_recording


def start_recording() -> dict[str, Any]:
    global _started_at, _cancel_flag, _rec_thread, _rec_result
    config.ensure_data_dir()
    with _lock:
        if _is_recording:
            return {"ok": True, "recording": True}
        _stop_event.clear()
        _done_event.clear()
        _cancel_flag = False
        _rec_result = {}
        _started_at = time.time()
        _rec_thread = threading.Thread(target=_recorder_worker, daemon=True, name="jarvis-mic-mci")
        _rec_thread.start()

    if not _done_event.wait(timeout=4.0):
        return {"ok": False, "message": "Timed out opening the microphone."}
    return dict(_rec_result)


def cancel_recording() -> dict[str, Any]:
    global _cancel_flag
    with _lock:
        if not _is_recording and (_rec_thread is None or not _rec_thread.is_alive()):
            return {"ok": True, "recording": False}
        _cancel_flag = True
        _stop_event.set()
        t = _rec_thread
    if t:
        t.join(timeout=4.0)
    return {"ok": True, "recording": False}


def _analyze_wav(path: Path) -> tuple[float, int]:
    """Return (duration_seconds, peak_amplitude_0_to_32767)."""
    with wave.open(str(path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate() or 16000
        sw = wf.getsampwidth()
        raw = wf.readframes(frames)
        duration = frames / float(rate)
        peak = 0
        if sw == 2 and len(raw) >= 2:
            count = len(raw) // 2
            samples = struct.unpack(f"<{count}h", raw[: count * 2])
            peak = max(abs(s) for s in samples) if samples else 0
        elif sw == 1 and raw:
            peak = max(abs(b - 128) for b in raw) * 256
        return duration, peak


def _normalize_mime(mime_type: str) -> str:
    clean = (mime_type or "audio/webm").split(";", 1)[0].strip().lower()
    allowed = {
        "audio/webm": "audio/webm",
        "audio/ogg": "audio/ogg",
        "audio/mp4": "audio/mp4",
        "audio/mpeg": "audio/mp3",
        "audio/mp3": "audio/mp3",
        "audio/wav": "audio/wav",
        "audio/x-wav": "audio/wav",
        "audio/wave": "audio/wav",
        "audio/aac": "audio/aac",
        "audio/flac": "audio/flac",
    }
    return allowed.get(clean, "audio/webm")


def _transcribe_with_gemini(audio_bytes: bytes, cfg: dict[str, Any], mime_type: str = "audio/wav") -> dict[str, Any]:
    api_key = cfg.get("gemini_api_key", "").strip()
    model = cfg.get("gemini_model", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    lang = cfg.get("voice_lang", "en-IN").strip() or "en-IN"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    clean_mime = _normalize_mime(mime_type)
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            f"Transcribe the exact spoken words from this audio (likely {lang} or English). "
                            "Return ONLY the clean transcription text with no quotes, labels, or extra commentary. "
                            "If there is no intelligible speech, return exactly: EMPTY"
                        )
                    },
                    {
                        "inline_data": {
                            "mime_type": clean_mime,
                            "data": b64_audio,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 240},
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
        text = " ".join(p.get("text", "") for p in parts if "text" in p).strip()
        if not text or text.upper() == "EMPTY":
            return {
                "ok": False,
                "error": "no-speech",
                "message": "I couldn't hear any clear words. Speak closer to the microphone and try again.",
            }
        return {"ok": True, "text": text, "engine": "gemini"}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            msg = json.loads(err_body).get("error", {}).get("message", err_body[:200])
        except Exception:
            msg = err_body[:200]
        return {"ok": False, "error": "gemini-error", "message": f"Gemini transcription error: {msg}"}
    except Exception as exc:
        return {"ok": False, "error": "gemini-error", "message": f"Gemini transcription failed: {exc}"}


def transcribe_audio_base64(audio_b64: str, mime_type: str = "audio/webm") -> dict[str, Any]:
    """Transcribe browser-captured audio (MediaRecorder base64) using Gemini 2.5 Flash."""
    if not audio_b64:
        return {"ok": False, "error": "empty", "message": "No audio received from browser."}
    if "," in audio_b64 and audio_b64.startswith("data:"):
        header, audio_b64 = audio_b64.split(",", 1)
        if not mime_type and ";" in header:
            mime_type = header[5:].split(";", 1)[0]
    try:
        audio_bytes = base64.b64decode(audio_b64)
    except Exception:
        return {"ok": False, "error": "bad-audio", "message": "Invalid audio encoding."}

    if len(audio_bytes) < 500:
        return {
            "ok": False,
            "error": "too-short",
            "message": "Recording was too short. Click once to start, speak your command, then click again to stop.",
        }

    cfg = config.load_config()
    if not cfg.get("gemini_api_key", "").strip():
        return {
            "ok": False,
            "error": "no-gemini-key",
            "message": "Add your Gemini API key in Settings to transcribe browser audio.",
        }
    return _transcribe_with_gemini(audio_bytes, cfg, mime_type=mime_type)


def _transcribe_wav_windows(path: Path) -> dict[str, Any]:
    escaped = str(path).replace("'", "''")
    ps = rf"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
try {{
    $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $engine.SetInputToWaveFile('{escaped}')
    $chunks = @()
    while ($true) {{
        $r = $engine.Recognize()
        if ($null -eq $r) {{ break }}
        if ($r.Text) {{ $chunks += $r.Text }}
    }}
    $text = ($chunks -join ' ').Trim()
    if ($text) {{
        @{{ ok = $true; text = $text; engine = 'windows' }} | ConvertTo-Json -Compress
    }} else {{
        @{{ ok = $false; error = 'no-speech'; message = 'No speech recognized from audio. Try speaking closer to the mic.' }} | ConvertTo-Json -Compress
    }}
}} catch {{
    @{{ ok = $false; error = 'win-error'; message = $_.Exception.Message }} | ConvertTo-Json -Compress
}} finally {{
    $engine.Dispose()
}}
"""
    code, out, err = system_ops._run_ps(ps, timeout=15)
    if out:
        try:
            return json.loads(out.splitlines()[-1])
        except Exception:
            pass
    return {"ok": False, "error": "win-error", "message": err or out or "Windows speech recognition failed."}


def stop_and_transcribe() -> dict[str, Any]:
    with _lock:
        if not _is_recording and (_rec_thread is None or not _rec_thread.is_alive()):
            return {"ok": False, "error": "not-recording", "message": "Microphone is not currently recording."}
        t = _rec_thread
        _stop_event.set()

    if t:
        t.join(timeout=5.0)

    if not _rec_result.get("ok") or not TMP_WAV.exists():
        return {
            "ok": False,
            "error": _rec_result.get("error", "save-failed"),
            "message": _rec_result.get("message", "Failed to save recorded audio."),
        }

    try:
        duration, peak = _analyze_wav(TMP_WAV)
        wav_bytes = TMP_WAV.read_bytes()
    finally:
        try:
            TMP_WAV.unlink()
        except Exception:
            pass

    if duration < 0.25 or len(wav_bytes) < 1200:
        return {
            "ok": False,
            "error": "too-short",
            "message": "Recording was too short. Click once to start, speak your command, then click again to stop.",
        }

    if peak < 10:
        return {
            "ok": False,
            "error": "silent-mic",
            "peak": peak,
            "duration": round(duration, 1),
            "message": (
                f"Your laptop microphone recorded silence ({round(duration, 1)}s, peak {peak}/32767). "
                "Check that your mic isn't muted (keyboard mic-mute key or Windows Sound → Input)."
            ),
        }

    cfg = config.load_config()
    if cfg.get("gemini_api_key", "").strip():
        res = _transcribe_with_gemini(wav_bytes, cfg, mime_type="audio/wav")
        res["duration"] = round(duration, 1)
        res["peak"] = peak
        return res

    TMP_WAV.write_bytes(wav_bytes)
    try:
        res = _transcribe_wav_windows(TMP_WAV)
        res["duration"] = round(duration, 1)
        res["peak"] = peak
        return res
    finally:
        try:
            TMP_WAV.unlink()
        except Exception:
            pass
