"""Windows system control, app launching, file management, and telemetry for Jarvis."""

from __future__ import annotations

import ctypes
import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

USER_HOME = Path.home()
PICTURES_DIR = USER_HOME / "Pictures" / "Jarvis Screenshots"

# Common Windows apps and quick launch commands
KNOWN_APPS: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "files": "explorer.exe",
    "task manager": "taskmgr.exe",
    "taskmgr": "taskmgr.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "powershell": "powershell.exe",
    "settings": "ms-settings:",
    "windows settings": "ms-settings:",
    "control panel": "control.exe",
    "vs code": "code",
    "vscode": "code",
    "code": "code",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "firefox": "firefox",
    "snipping tool": "snippingtool.exe",
    "wordpad": "write.exe",
    "registry": "regedit.exe",
    "device manager": "devmgmt.msc",
    "sound settings": "ms-settings:sound",
    "display settings": "ms-settings:display",
    "bluetooth": "ms-settings:bluetooth",
    "wifi settings": "ms-settings:network-wifi",
    "network settings": "ms-settings:network",
    "spotify": "spotify:",
    "store": "ms-windows-store:",
    "microsoft store": "ms-windows-store:",
    "clock": "ms-clock:",
    "camera": "microsoft.windows.camera:",
    "calendar": "outlookcal:",
}

KNOWN_SITES: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "reddit": "https://www.reddit.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "linkedin": "https://www.linkedin.com",
    "whatsapp": "https://web.whatsapp.com",
    "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.in",
    "wikipedia": "https://www.wikipedia.org",
    "chatgpt": "https://chatgpt.com",
    "gemini": "https://gemini.google.com",
    "spotify web": "https://open.spotify.com",
    "stack overflow": "https://stackoverflow.com",
    "stackoverflow": "https://stackoverflow.com",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
    "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com",
}

FOLDER_ALIASES: dict[str, Path] = {
    "desktop": USER_HOME / "Desktop",
    "documents": USER_HOME / "Documents",
    "docs": USER_HOME / "Documents",
    "downloads": USER_HOME / "Downloads",
    "pictures": USER_HOME / "Pictures",
    "photos": USER_HOME / "Pictures",
    "music": USER_HOME / "Music",
    "videos": USER_HOME / "Videos",
    "home": USER_HOME,
    "screenshots": PICTURES_DIR,
}

FILE_CATEGORIES: dict[str, set[str]] = {
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico", ".heic"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".xls", ".xlsx", ".csv", ".ppt", ".pptx"},
    "Videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".flv"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"},
    "Code": {".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".json", ".java", ".c", ".cpp", ".cs", ".go", ".rs", ".sql", ".ps1", ".bat", ".sh"},
    "Installers": {".exe", ".msi", ".msix", ".apk"},
}

DANGEROUS_PS_PATTERNS = [
    r"\bremove-item\b",
    r"\brm\b",
    r"\bdel\b",
    r"\berase\b",
    r"\brmdir\b",
    r"\brd\b",
    r"\bformat-volume\b",
    r"\bformat\s+[a-z]:",
    r"\bstop-computer\b",
    r"\brestart-computer\b",
    r"\bshutdown\b",
    r"\bset-executionpolicy\b",
    r"\breg\s+(delete|add)\b",
    r"\bremove-itemproperty\b",
    r"\bclear-content\b",
    r"\bstop-process\b",
    r"\bkill\b",
    r"\btaskkill\b",
    r"\bnetsh\b",
    r"\bdiskpart\b",
    r"\bbcdedit\b",
    r"\binvoke-expression\b",
    r"\biex\b",
    r"\bmove-item\b",
    r"\brename-item\b",
    r"\bnew-service\b",
    r"\bstop-service\b",
    r"\bdisable-netadapter\b",
    r"\bclear-recyclebin\b",
    r"\bpip\s+uninstall\b",
    r"\bwinget\s+uninstall\b",
    r">>",
    r"\s>\s",
    r"\bset-content\b",
    r"\bout-file\b",
]


def _run_ps(script: str, timeout: int = 12) -> tuple[int, str, str]:
    """Run a PowerShell command non-interactively with hidden window."""
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=creationflags,
            encoding="utf-8",
            errors="replace",
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return -1, "", "Command timed out."
    except Exception as exc:
        return -1, "", str(exc)


def _send_vk(vk_code: int, presses: int = 1) -> None:
    """Send a Windows virtual key press (used for media/volume keys)."""
    KEYEVENTF_KEYUP = 0x0002
    user32 = ctypes.windll.user32
    for _ in range(max(1, presses)):
        user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.02)
        user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


# --- Telemetry ---
_telemetry_cache: dict[str, Any] = {"ts": 0.0, "data": {}}


def get_system_status(force: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force and now - _telemetry_cache["ts"] < 4.0 and _telemetry_cache["data"]:
        return _telemetry_cache["data"]

    ps_script = r"""
$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
if ($null -eq $cpu) { $cpu = 0 }
$os = Get-CimInstance Win32_OperatingSystem
$ramTotal = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$ramUsed = [math]::Round(($os.TotalVisibleMemorySize - $os.FreePhysicalMemory) / 1MB, 1)
$ramPct = if ($ramTotal -gt 0) { [math]::Round(($ramUsed / $ramTotal) * 100, 1) } else { 0 }
$disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'"
$diskTotal = if ($disk) { [math]::Round($disk.Size / 1GB, 1) } else { 0 }
$diskFree = if ($disk) { [math]::Round($disk.FreeSpace / 1GB, 1) } else { 0 }
$diskPct = if ($diskTotal -gt 0) { [math]::Round((($diskTotal - $diskFree) / $diskTotal) * 100, 1) } else { 0 }
$bat = Get-CimInstance Win32_Battery | Select-Object -First 1
$batPct = if ($bat) { $bat.EstimatedChargeRemaining } else { -1 }
$batStatus = if ($bat) { $bat.BatteryStatus } else { 0 }
$uptime = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1)
$bright = (Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction SilentlyContinue | Select-Object -First 1).CurrentBrightness
if ($null -eq $bright) { $bright = -1 }
@{
  cpu = [math]::Round($cpu, 1)
  ram_used_gb = $ramUsed
  ram_total_gb = $ramTotal
  ram_pct = $ramPct
  disk_free_gb = $diskFree
  disk_total_gb = $diskTotal
  disk_pct = $diskPct
  battery_pct = $batPct
  charging = ($batStatus -eq 2 -or $batStatus -eq 6 -or $batStatus -eq 7 -or $batStatus -eq 8 -or $batStatus -eq 9)
  uptime_hours = $uptime
  brightness = $bright
  hostname = $env:COMPUTERNAME
  username = $env:USERNAME
  os = $os.Caption
} | ConvertTo-Json -Compress
"""
    code, out, _ = _run_ps(ps_script, timeout=10)
    data: dict[str, Any] = {
        "cpu": 0,
        "ram_used_gb": 0,
        "ram_total_gb": 0,
        "ram_pct": 0,
        "disk_free_gb": 0,
        "disk_total_gb": 0,
        "disk_pct": 0,
        "battery_pct": -1,
        "charging": False,
        "uptime_hours": 0,
        "brightness": -1,
        "hostname": socket.gethostname(),
        "username": os.environ.get("USERNAME", ""),
        "os": "Windows",
        "ip": get_local_ip(),
        "timestamp": now,
    }
    if code == 0 and out:
        try:
            parsed = json.loads(out)
            if isinstance(parsed, dict):
                data.update(parsed)
        except Exception:
            pass
    _telemetry_cache["ts"] = now
    _telemetry_cache["data"] = data
    return data


def get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def get_network_info() -> dict[str, Any]:
    code, out, _ = _run_ps("netsh wlan show interfaces | Select-String 'SSID|Signal|State'")
    wifi_lines = [line.strip() for line in out.splitlines() if line.strip()] if code == 0 else []
    ssid = ""
    signal = ""
    for line in wifi_lines:
        if line.startswith("SSID") and "BSSID" not in line and ":" in line:
            ssid = line.split(":", 1)[1].strip()
        elif line.startswith("Signal") and ":" in line:
            signal = line.split(":", 1)[1].strip()
    return {
        "ip": get_local_ip(),
        "hostname": socket.gethostname(),
        "wifi_ssid": ssid or "Not connected / Ethernet",
        "wifi_signal": signal or "N/A",
    }


# --- Volume & Brightness ---
def control_volume(action: str, value: int | None = None) -> str:
    """Control system volume: up, down, mute, unmute, set."""
    VK_VOLUME_MUTE = 0xAD
    VK_VOLUME_DOWN = 0xAE
    VK_VOLUME_UP = 0xAF

    action = action.lower().strip()
    if action in ("mute", "toggle_mute", "unmute"):
        _send_vk(VK_VOLUME_MUTE, 1)
        return "Toggled system mute."
    if action == "up":
        steps = max(1, min(25, (value or 10) // 2))
        _send_vk(VK_VOLUME_UP, steps)
        return f"Increased volume by roughly {steps * 2}%."
    if action == "down":
        steps = max(1, min(25, (value or 10) // 2))
        _send_vk(VK_VOLUME_DOWN, steps)
        return f"Decreased volume by roughly {steps * 2}%."
    if action == "set" and value is not None:
        target = max(0, min(100, int(value)))
        # Reliable zero-dependency approach: drive down to 0, then step up (2% per key press)
        _send_vk(VK_VOLUME_DOWN, 50)
        steps_up = round(target / 2)
        if steps_up > 0:
            _send_vk(VK_VOLUME_UP, steps_up)
        return f"Set system volume to approximately {target}%."
    return "Please specify volume up, down, mute, or a percentage."


def set_brightness(level: int) -> str:
    target = max(5, min(100, int(level)))
    ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {target})"
    code, _, err = _run_ps(ps, timeout=6)
    if code == 0:
        _telemetry_cache["ts"] = 0.0
        return f"Screen brightness set to {target}%."
    return f"Could not adjust brightness on this display ({err or 'unsupported monitor'})."


def media_key(action: str) -> str:
    keys = {
        "play": 0xB3,
        "pause": 0xB3,
        "play_pause": 0xB3,
        "next": 0xB0,
        "previous": 0xB1,
        "prev": 0xB1,
        "stop": 0xB2,
    }
    vk = keys.get(action.lower().strip())
    if not vk:
        return f"Unknown media action: {action}"
    _send_vk(vk, 1)
    return f"Sent media command: {action.replace('_', ' ')}."


# --- Power & Screen ---
def lock_screen() -> str:
    ctypes.windll.user32.LockWorkStation()
    return "Workstation locked."


def sleep_computer() -> str:
    code, _, err = _run_ps(
        "Add-Type -AssemblyName System.Windows.Forms; "
        "[System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)"
    )
    if code == 0:
        return "Putting the laptop to sleep now."
    return f"Could not sleep computer: {err}"


def take_screenshot() -> dict[str, Any]:
    PICTURES_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"jarvis_shot_{ts}.png"
    out_path = PICTURES_DIR / filename
    escaped = str(out_path).replace("'", "''")
    ps = rf"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$bmp.Save('{escaped}', [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose()
$bmp.Dispose()
Write-Output '{escaped}'
"""
    code, out, err = _run_ps(ps, timeout=10)
    if code == 0 and out_path.exists():
        return {
            "ok": True,
            "filename": filename,
            "path": str(out_path),
            "url": f"/api/screenshot/{filename}",
            "message": f"Screenshot captured and saved as {filename}.",
        }
    return {"ok": False, "message": f"Failed to capture screenshot: {err or out}"}


# --- Apps & Websites ---
def _find_start_menu_shortcut(query: str) -> Path | None:
    q = query.lower().strip()
    roots = [
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
        Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
    ]
    matches: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for lnk in root.rglob("*.lnk"):
            stem = lnk.stem.lower()
            if stem == q:
                return lnk
            if q in stem:
                matches.append(lnk)
    return sorted(matches, key=lambda p: len(p.stem))[0] if matches else None


def open_app(name: str) -> str:
    clean = name.lower().strip()
    if not clean:
        return "Please tell me which app to open."

    # Check known websites first if user typed a site name
    if clean in KNOWN_SITES:
        webbrowser.open(KNOWN_SITES[clean])
        return f"Opening {name} in your browser."

    target = KNOWN_APPS.get(clean)
    if target:
        try:
            os.startfile(target)  # type: ignore[attr-defined]
            return f"Opening {name}."
        except Exception:
            try:
                subprocess.Popen(target, shell=True)
                return f"Launching {name}."
            except Exception as exc:
                return f"Could not open {name}: {exc}"

    # Try Start Menu shortcut
    shortcut = _find_start_menu_shortcut(clean)
    if shortcut:
        try:
            os.startfile(str(shortcut))  # type: ignore[attr-defined]
            return f"Opening {shortcut.stem}."
        except Exception as exc:
            return f"Found {shortcut.stem}, but failed to launch it: {exc}"

    # Try PATH executable
    exe = shutil.which(clean) or shutil.which(f"{clean}.exe")
    if exe:
        try:
            subprocess.Popen([exe])
            return f"Opening {clean}."
        except Exception as exc:
            return f"Could not launch {clean}: {exc}"

    # Check if it's a URL or domain
    if re.match(r"^[a-zA-Z0-9-]+\.[a-zA-Z]{2,}(/.*)?$", clean):
        url = clean if clean.startswith("http") else f"https://{clean}"
        webbrowser.open(url)
        return f"Opening {url}."

    return f"I couldn't find an app named '{name}' on your laptop."


def open_website(target: str) -> str:
    raw = target.strip()
    low = raw.lower()
    if low in KNOWN_SITES:
        webbrowser.open(KNOWN_SITES[low])
        return f"Opening {raw}."
    if low.startswith(("http://", "https://")):
        webbrowser.open(raw)
        return f"Opening {raw}."
    if "." in raw and " " not in raw:
        url = f"https://{raw}"
        webbrowser.open(url)
        return f"Opening {url}."
    # Otherwise search Google
    return web_search(raw, "google")


def _autoplay_spotify_async(delay_s: float = 2.6, is_search: bool = False) -> None:
    """Bring Spotify desktop app to front and click the Play button for the requested song.

    For search queries, uses Windows UI Automation to invoke the Top Result Play button
    (and NEVER blindly sends VK_MEDIA_PLAY_PAUSE, which would resume an unrelated old track!).
    """
    import threading

    def _worker() -> None:
        time.sleep(delay_s)
        if not is_search:
            # Liked Songs / bare Spotify: focus window and send Media Play/Pause
            _run_ps(
                "$ws = New-Object -ComObject WScript.Shell; "
                "$p = Get-Process -Name Spotify -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1; "
                "if ($p) { $ws.AppActivate($p.Id) | Out-Null }",
                timeout=5,
            )
            time.sleep(0.3)
            _send_vk(0xB3, 1)
            return

        # Search page: poll until the Top Result Play button appears, then physically click it
        ps_uia = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd); [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y); [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, int e);' -Name Win32Spot -Namespace JarvisSpot

$proc = Get-Process -Name Spotify -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $proc) { exit 0 }

$ws = New-Object -ComObject WScript.Shell
$ws.AppActivate($proc.Id) | Out-Null
[JarvisSpot.Win32Spot]::SetForegroundWindow($proc.MainWindowHandle) | Out-Null

$root = [System.Windows.Automation.AutomationElement]::FromHandle($proc.MainWindowHandle)
$cond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Button
)

$target = $null
for ($attempt = 0; $attempt -lt 8; $attempt++) {
    $winRect = $root.Current.BoundingRectangle
    $buttons = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)

    # 1. Prefer the exact Top Result green Play button (Name == "Play", top band, not bottom transport bar)
    foreach ($b in $buttons) {
        $name = $b.Current.Name
        $r = $b.Current.BoundingRectangle
        if ($r.Width -lt 40 -or $r.Height -lt 40) { continue }
        if ($r.Top -lt ($winRect.Top + 110) -or $r.Top -gt ($winRect.Top + 360)) { continue }
        if ($r.Top -gt ($winRect.Bottom - 160)) { continue }
        if ($r.Left -lt ($winRect.Left + 140) -or $r.Left -gt ($winRect.Right - 100)) { continue }
        if ($name -eq 'Play') {
            $target = $b
            break
        }
    }

    # 2. Fallback: first "Play <title>" button inside the search results list
    if (-not $target) {
        foreach ($b in $buttons) {
            $name = $b.Current.Name
            $r = $b.Current.BoundingRectangle
            if ($r.Width -lt 30 -or $r.Height -lt 30) { continue }
            if ($r.Top -lt ($winRect.Top + 120) -or $r.Top -gt ($winRect.Top + 520)) { continue }
            if ($r.Top -gt ($winRect.Bottom - 160)) { continue }
            if ($r.Left -lt ($winRect.Left + 130) -or $r.Left -gt ($winRect.Right - 100)) { continue }
            if ($name -match '^Play\s+.+') {
                $target = $b
                break
            }
        }
    }

    if ($target) { break }
    Start-Sleep -Milliseconds 600
}

if ($target) {
    $ws.AppActivate($proc.Id) | Out-Null
    [JarvisSpot.Win32Spot]::SetForegroundWindow($proc.MainWindowHandle) | Out-Null
    Start-Sleep -Milliseconds 150
    $r = $target.Current.BoundingRectangle
    $x = [int]($r.Left + $r.Width / 2)
    $y = [int]($r.Top + $r.Height / 2)
    [JarvisSpot.Win32Spot]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds 80
    [JarvisSpot.Win32Spot]::mouse_event(0x0002, 0, 0, 0, 0)
    Start-Sleep -Milliseconds 40
    [JarvisSpot.Win32Spot]::mouse_event(0x0004, 0, 0, 0, 0)
}
"""
        _run_ps(ps_uia, timeout=14)

    threading.Thread(target=_worker, daemon=True, name="jarvis-spotify-play").start()


def play_spotify(query: str = "", open_browser: bool = True) -> dict[str, Any]:
    """Launch the native Windows Spotify Desktop App directly via spotify: URI and auto-play.

    Never opens a browser tab.
    """
    clean = (query or "").strip().strip('"').strip("'").strip()
    low = clean.lower()
    is_search = False

    if low in ("liked songs", "my liked songs", "liked", "favourites", "favorites", "my favorites"):
        uri = "spotify:collection:tracks"
        title = "Spotify App · Liked Songs"
        msg = "Opening your Liked Songs in the Spotify app and starting playback."
    elif not low or low in ("music", "song", "a song", "any song", "songs", "spotify"):
        uri = "spotify:"
        title = "Spotify App"
        msg = "Opening the Spotify app and starting playback."
    else:
        is_search = True
        uri = f"spotify:search:{urllib.parse.quote(clean)}"
        title = f"Spotify App · {clean}"
        msg = f"Opening \"{clean}\" in the Spotify app and starting playback."

    launched = False
    try:
        os.startfile(uri)  # type: ignore[attr-defined]
        launched = True
    except Exception:
        try:
            os.startfile("spotify:")  # type: ignore[attr-defined]
            launched = True
        except Exception as exc:
            msg = f"Couldn't launch the Spotify desktop app: {exc}"

    if launched:
        _autoplay_spotify_async(delay_s=2.6, is_search=is_search)

    return {
        "ok": launched,
        "provider": "spotify_app",
        "title": title,
        "uri": uri,
        "message": msg,
    }


def play_youtube(query: str = "", open_browser: bool = False) -> dict[str, Any]:
    """Find the top playable YouTube video for a query.

    When open_browser=False (default for HUD requests), returns the watch URL so the
    frontend can reuse a SINGLE named tab/player instead of opening new tabs each time.
    """
    clean = (query or "").strip()
    if not clean or clean.lower() in ("any song", "a song", "song", "music", "some music", "anything"):
        clean = "trending hit songs official music video"
    search_url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(clean)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        req = urllib.request.Request(search_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        matches = re.findall(
            r'"videoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})".*?"title":\{"runs":\[\{"text":"([^"]+)"',
            html,
        )
        video_id = ""
        title = clean
        if matches:
            video_id, title = matches[0]
            title = title.replace(r"\u0026", "&").replace(r"\/", "/").replace(r"\"", '"')
        else:
            vids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
            if vids:
                video_id = vids[0]

        if video_id:
            watch_url = f"https://www.youtube.com/watch?v={video_id}&autoplay=1"
            if open_browser:
                webbrowser.open(watch_url)
            return {
                "ok": True,
                "video_id": video_id,
                "title": title,
                "url": watch_url,
                "embed_url": f"https://www.youtube.com/embed/{video_id}?autoplay=1&rel=0",
                "message": f"Playing \"{title}\" now.",
            }
    except Exception:
        pass

    if open_browser:
        webbrowser.open(search_url)
    return {
        "ok": False,
        "url": search_url,
        "message": f"Couldn't resolve a direct track for '{clean}'. Opening YouTube search.",
    }


def web_search(query: str, engine: str = "google") -> str:
    q = urllib.parse.quote_plus(query.strip())
    eng = engine.lower()
    if eng == "youtube":
        url = f"https://www.youtube.com/results?search_query={q}"
        label = "YouTube"
    elif eng == "wikipedia":
        url = f"https://en.wikipedia.org/wiki/Special:Search?search={q}"
        label = "Wikipedia"
    elif eng == "github":
        url = f"https://github.com/search?q={q}"
        label = "GitHub"
    else:
        url = f"https://www.google.com/search?q={q}"
        label = "Google"
    webbrowser.open(url)
    return f"Searching {label} for '{query.strip()}'."


# --- Files & Folders ---
def resolve_folder(name: str) -> Path:
    clean = name.strip().strip('"').strip("'")
    low = clean.lower()
    if low in FOLDER_ALIASES:
        return FOLDER_ALIASES[low]
    p = Path(clean).expanduser()
    if p.is_absolute():
        return p
    # Check relative to home
    candidate = USER_HOME / clean
    if candidate.exists():
        return candidate
    return FOLDER_ALIASES["desktop"] / clean


def open_folder(name: str) -> str:
    folder = resolve_folder(name)
    if folder.exists():
        os.startfile(str(folder))  # type: ignore[attr-defined]
        return f"Opened {folder}."
    return f"Folder not found: {folder}"


def create_folder(name: str, location: str = "desktop") -> str:
    parent = resolve_folder(location)
    target = Path(name) if Path(name).is_absolute() else parent / name.strip()
    try:
        target.mkdir(parents=True, exist_ok=True)
        return f"Created folder at {target}."
    except Exception as exc:
        return f"Could not create folder: {exc}"


def list_folder(name: str = "desktop", limit: int = 30) -> dict[str, Any]:
    folder = resolve_folder(name)
    if not folder.exists() or not folder.is_dir():
        return {"ok": False, "message": f"Folder not found: {folder}", "items": []}
    items = []
    try:
        entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        for entry in entries[:limit]:
            items.append(
                {
                    "name": entry.name,
                    "is_dir": entry.is_dir(),
                    "size_kb": round(entry.stat().st_size / 1024, 1) if entry.is_file() else None,
                    "path": str(entry),
                }
            )
    except Exception as exc:
        return {"ok": False, "message": f"Could not list {folder}: {exc}", "items": []}
    return {"ok": True, "folder": str(folder), "count": len(items), "items": items}


def find_files(query: str, roots: list[str] | None = None, limit: int = 15) -> list[str]:
    q = query.lower().strip()
    if not q:
        return []
    search_roots = [resolve_folder(r) for r in (roots or ["desktop", "documents", "downloads"])]
    found: list[str] = []
    for root in search_roots:
        if not root.exists():
            continue
        try:
            for path in root.rglob("*"):
                if q in path.name.lower():
                    found.append(str(path))
                    if len(found) >= limit:
                        return found
        except Exception:
            continue
    return found


def preview_organize_folder(name: str = "downloads") -> dict[str, Any]:
    folder = resolve_folder(name)
    if not folder.exists() or not folder.is_dir():
        return {"ok": False, "message": f"Folder not found: {folder}", "plan": {}}
    plan: dict[str, list[str]] = {}
    for entry in folder.iterdir():
        if not entry.is_file():
            continue
        ext = entry.suffix.lower()
        category = "Others"
        for cat, exts in FILE_CATEGORIES.items():
            if ext in exts:
                category = cat
                break
        plan.setdefault(category, []).append(entry.name)
    total = sum(len(v) for v in plan.values())
    return {"ok": True, "folder": str(folder), "total": total, "plan": plan}


def execute_organize_folder(name: str = "downloads") -> str:
    folder = resolve_folder(name)
    if not folder.exists() or not folder.is_dir():
        return f"Folder not found: {folder}"
    moved = 0
    for entry in list(folder.iterdir()):
        if not entry.is_file():
            continue
        ext = entry.suffix.lower()
        category = "Others"
        for cat, exts in FILE_CATEGORIES.items():
            if ext in exts:
                category = cat
                break
        dest_dir = folder / category
        dest_dir.mkdir(exist_ok=True)
        dest = dest_dir / entry.name
        if dest.exists():
            stem, suf = entry.stem, entry.suffix
            counter = 1
            while dest.exists():
                dest = dest_dir / f"{stem}_{counter}{suf}"
                counter += 1
        try:
            shutil.move(str(entry), str(dest))
            moved += 1
        except Exception:
            continue
    return f"Organized {moved} files in {folder.name} into category folders."


# --- Clipboard ---
def get_clipboard_text() -> str:
    code, out, _ = _run_ps("Get-Clipboard -Raw -ErrorAction SilentlyContinue", timeout=4)
    return out if code == 0 else ""


def set_clipboard_text(text: str) -> bool:
    escaped = text.replace("'", "''")
    code, _, _ = _run_ps(f"Set-Clipboard -Value '{escaped}'", timeout=4)
    return code == 0


# --- PowerShell with Safety Gate ---
def classify_ps_command(cmd: str) -> str:
    """Return 'confirm' for potentially destructive/mutating commands, else 'safe'."""
    low = cmd.lower()
    for pattern in DANGEROUS_PS_PATTERNS:
        if re.search(pattern, low):
            return "confirm"
    return "safe"


def run_powershell(cmd: str) -> dict[str, Any]:
    code, out, err = _run_ps(cmd, timeout=18)
    output = out or err or "(Command completed with no output.)"
    if len(output) > 4000:
        output = output[:4000] + "\n... (output truncated)"
    return {"ok": code == 0, "exit_code": code, "output": output}


# --- Local Windows Speech Recognition (offline fallback) ---
def listen_windows_mic(timeout_seconds: int = 8) -> dict[str, Any]:
    """Capture one spoken phrase using Windows built-in System.Speech engine.

    Works offline in every browser (including embedded webviews where Web Speech API
    is unavailable or blocked).
    """
    secs = max(3, min(20, int(timeout_seconds)))
    ps_script = rf"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
try {{
    $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $engine.SetInputToDefaultAudioDevice()
    $engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds({secs})
    $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(1100)
    $engine.EndSilenceTimeoutAmbiguous = [TimeSpan]::FromMilliseconds(1400)
    $result = $engine.Recognize([TimeSpan]::FromSeconds({secs + 4}))
    if ($null -ne $result -and $result.Text) {{
        @{{
            ok = $true
            text = $result.Text
            confidence = [math]::Round($result.Confidence, 2)
        }} | ConvertTo-Json -Compress
    }} else {{
        @{{
            ok = $false
            error = 'no-speech'
            message = 'No speech detected. Speak closer to the microphone and try again.'
        }} | ConvertTo-Json -Compress
    }}
}} catch {{
    @{{
        ok = $false
        error = 'mic-error'
        message = $_.Exception.Message
    }} | ConvertTo-Json -Compress
}} finally {{
    $engine.Dispose()
}}
"""
    code, out, err = _run_ps(ps_script, timeout=secs + 10)
    if out:
        try:
            parsed = json.loads(out.splitlines()[-1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {
        "ok": False,
        "error": "engine-error",
        "message": err or out or "Windows speech recognition failed.",
    }


# --- Weather (no API key required) ---
def get_weather(city: str = "") -> str:
    target = urllib.parse.quote(city.strip()) if city.strip() else ""
    url = f"https://wttr.in/{target}?format=j1"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "JarvisDesktop/1.0"})
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data["current_condition"][0]
        area = data.get("nearest_area", [{}])[0]
        area_name = (area.get("areaName") or [{}])[0].get("value", city or "your area")
        temp_c = cur.get("temp_C", "?")
        feels_c = cur.get("FeelsLikeC", "?")
        desc = (cur.get("weatherDesc") or [{}])[0].get("value", "Unknown")
        humidity = cur.get("humidity", "?")
        wind = cur.get("windspeedKmph", "?")
        return (
            f"Weather in {area_name}: {desc}, {temp_c}°C "
            f"(feels like {feels_c}°C), humidity {humidity}%, wind {wind} km/h."
        )
    except Exception:
        return "I couldn't fetch the weather right now. Please check your internet connection."
