# J.A.R.V.I.S. — Personal Windows Desktop Assistant

A local, voice-and-text AI assistant that runs directly on your Windows laptop with **zero extra pip packages required**.

## Features
- **Voice + Text HUD**: Sleek dark arc-reactor desktop UI using Chrome/Edge Web Speech API for voice input, optional **"Hey Jarvis"** wake-word listening, and spoken replies.
- **Hybrid AI Brain**:
  - **Local Command Engine** (works offline immediately with no API key)
  - **Optional Gemini AI** (paste your Gemini API key in **Settings** to unlock open-ended conversation and Gemini function calling over your laptop tools)
- **System Controls**: Volume (`volume 50`, `volume up/down`, `mute`), brightness slider & command, media keys (`play/pause`, `next track`), lock screen, sleep (with approval), screenshots, battery, CPU/RAM/disk telemetry, Wi-Fi & IP info.
- **Apps, Websites & Search**: Launch Windows apps (including Start Menu shortcut lookup), open sites, search Google/YouTube/Wikipedia.
- **Files & Folders**: List, locate, open, create folders, and **organize Downloads** (with preview & approval before moving files).
- **Productivity**: Persistent SQLite **notes**, background **reminders & timers** with live toast + spoken alerts, and automatic **clipboard history**.
- **Safety-Gated PowerShell**: Read-only commands can auto-run; destructive or mutating commands always pause for your **Approve / Cancel** click in the HUD.

## How to Run
1. Double-click **`start_jarvis.bat`**
   - Or run manually: `py -3 server.py` and open `http://127.0.0.1:8765` in Edge or Chrome.
2. Click the **Arc Reactor Core** (or mic icon) to speak a command, or type below.
3. Optional: Click the **gear icon** (Settings) to add your Gemini API key, customize your name, voice, speed, pitch, or wake word.

## Build a Standalone Windows `.exe`
Run **`build_exe.bat`** (uses PyInstaller) to generate `dist\Jarvis.exe` — excludes your personal `data/` folder so every user starts fresh and adds their own Gemini API key in Settings.
> Note: On Windows 11 with Smart App Control / Application Control enabled, unsigned `.exe` files may be blocked until signed with a code-signing certificate. Running via `start_jarvis.bat` works without signing.

## Example Commands
- `open chrome` / `open notepad` / `open youtube`
- `search python tutorials` / `youtube lofi beats`
- `volume 40` / `volume up` / `mute` / `brightness 75`
- `take screenshot` / `system status` / `battery` / `lock screen`
- `list downloads` / `find resume` / `create folder Projects` / `organize downloads`
- `remind me in 5 minutes to drink water` / `set timer for 2 minutes`
- `note finish the report tonight` / `show notes` / `clipboard`
- `weather` / `weather in Bengaluru` / `calculate 45 * 19`
- `run Get-Process | Sort-Object CPU -Descending | Select-Object -First 5`

## Project Structure
- `server.py` — Local HTTP server & REST API (`127.0.0.1:8765`)
- `jarvis_core/brain.py` — Hybrid local + Gemini function-calling command engine
- `jarvis_core/system_ops.py` — Windows controls, telemetry, app launcher, files, weather
- `jarvis_core/storage.py` — SQLite storage (notes, reminders, history, clipboard)
- `jarvis_core/watchers.py` — Background reminder & clipboard watcher threads
- `jarvis_core/config.py` — Local settings & masked API key management
- `web/` — HUD frontend (`index.html`, `styles.css`, `app.js`)
- `start_jarvis.bat` — One-click Windows launcher
