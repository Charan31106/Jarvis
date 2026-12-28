# J.A.R.V.I.S. — Personal Windows Desktop AI Assistant

A sleek, local-first, voice-and-text AI desktop assistant for Windows with **zero extra pip installs required**. Powered by Python's standard library, Windows native APIs, and optional **Google Gemini 2.5 Flash** for high-accuracy voice transcription, AI vision, and natural-language tool calling.

---

## Key Features

- **Animated Arc Reactor HUD**
  - Real-time canvas waveform ring reacting to `IDLE`, `LISTEN`, `THINK`, and `SPEAK` states.
  - Live **CPU & RAM sparkline trend charts**, disk, battery, uptime, hostname, and local IP telemetry.
  - Subtle built-in **Web Audio UI sound effects** (toggleable `SFX: On/Off`).
- **Studio-Grade Voice Input & Spoken Replies**
  - Click-to-record with a live mic level meter (`MediaRecorder` → **Gemini 2.5 Flash** audio transcription, with Windows offline fallback).
  - Supports **English (India / US / UK)**, customizable voice, speed, pitch, and optional **Hey Jarvis** wake-word toggle.
- **AI Screen Vision**
  - Ask *"what's on my screen?"*, *"explain this error"*, or click **`Analyze Screen`**.
  - Captures a screenshot, renders it inline in chat, and analyzes it with **Gemini 2.5 Flash Vision**.
- **Smart Routines / Multi-Step Workflows**
  - One-click buttons or voice triggers: **`Good Morning`**, **`Work Mode`**, **`Focus Mode`** (mutes + 25-min Pomodoro timer), **`Chill Mode`**, and **`Night Mode`**.
- **Command Palette & Keyboard Shortcuts**
  - **`Ctrl+K`** — Instant searchable Command Palette (`↑↓` navigate, `Enter` run, `Esc` close).
  - **`Ctrl+Space`** — Toggle voice recording from anywhere inside the HUD.
  - **`+ New Chat`** button (or say *"new chat"*) to clear history and start fresh.
- **Direct Media Control**
  - **Spotify Desktop App**: Launches directly via `spotify:` URI (never opens a browser tab) and auto-clicks the Top Result **Play** button via Windows UI Automation.
  - **YouTube**: Resolves the top playable video and opens it directly in Google Chrome with autoplay.
  - Hardware media keys (`pause`, `next track`, `previous track`).
- **Full Windows System & File Control**
  - Volume (`volume 50`, `volume up/down`, `mute`), brightness slider & command, screenshots, lock screen, sleep (with approval), Wi-Fi & IP info.
  - App & Start Menu launcher, website launcher, Google/YouTube/Wikipedia search.
  - File search, directory listing, folder creation, and **Organize Downloads** (preview + approval before moving files).
- **Productivity & Automation**
  - Persistent SQLite **Notes**, background **Reminders & Timers** (toast + spoken alert), and automatic **Clipboard History**.
  - **Safety-Gated PowerShell**: Safe read-only commands auto-run; destructive or mutating commands pause for your **Approve / Cancel** click.

---

## Quick Start (Windows)

### Prerequisites
- **Windows 10 / 11**
- **Python 3.10+** (standard library only — no `pip install` needed)
- **Microsoft Edge** or **Google Chrome**

### Run
1. Clone or download this repository:
   ```powershell
   git clone https://github.com/Charan31106/Jarvis.git
   cd Jarvis
   ```
2. Double-click **`start_jarvis.bat`**
   - Or start manually: `py -3 server.py` and open `http://127.0.0.1:8765`.
3. Click the **Settings (gear icon)** to customize your name, voice, wake word, and optionally paste your own **Gemini API key** (from Google AI Studio) to enable AI chat, Gemini voice transcription, and AI screen vision.

### Optional: Build a Standalone `.exe`
Run **`build_exe.bat`** (requires PyInstaller) to generate `dist\Jarvis.exe`. Personal `data/` files are never bundled into the executable.
> Note: On Windows 11 with Smart App Control / Application Control enabled, unsigned `.exe` binaries may be blocked until signed with a code-signing certificate. Running via `start_jarvis.bat` works without signing.

---

## Example Commands

| Category | Examples |
|---|---|
| **AI Vision** | `what's on my screen?`, `explain this error` |
| **Routines** | `good morning routine`, `work mode`, `focus mode`, `chill mode`, `night mode` |
| **Music** | `play "liked songs" on spotify`, `play believer on spotify`, `play kannada song`, `pause`, `next track` |
| **Apps & Web** | `open chrome`, `open notepad`, `open youtube`, `search python tutorials` |
| **System** | `volume 40`, `mute`, `brightness 75`, `take screenshot`, `system status`, `battery`, `lock screen` |
| **Files** | `list downloads`, `find resume`, `create folder Projects`, `organize downloads` |
| **Productivity** | `remind me in 5 minutes to drink water`, `note buy groceries`, `show notes`, `clipboard` |
| **Tools** | `weather`, `weather in Bengaluru`, `calculate 45 * 19`, `run Get-Date` |
| **Chat** | `new chat`, `help` |

---

## Privacy & Security

- Runs locally on `127.0.0.1:8765` — never exposed to the public internet.
- Your `data/` directory (`config.json` with your API key and `jarvis.db`) is excluded via `.gitignore` and never committed to GitHub.
- Arbitrary/destructive PowerShell commands, sleep, and folder organization always require explicit in-UI **Approve / Cancel** confirmation.

---

## Project Structure

```text
Jarvis/
├── server.py               # Local HTTP server & REST API (127.0.0.1:8765)
├── start_jarvis.bat        # One-click Windows launcher (opens HUD in app mode)
├── build_exe.bat           # Optional PyInstaller build script
├── jarvis_core/
│   ├── brain.py            # Hybrid local engine + Gemini tool calling + AI Vision
│   ├── routines.py         # Multi-step smart routines (Morning/Work/Focus/Chill/Night)
│   ├── system_ops.py       # Windows controls, Spotify UIA autoplay, YouTube, files, weather
│   ├── voice.py            # Audio transcription (MediaRecorder/Gemini + Windows fallback)
│   ├── storage.py          # SQLite persistence (notes, reminders, history, clipboard)
│   ├── watchers.py         # Background reminder & clipboard watcher threads
│   └── config.py           # Local settings & PyInstaller-safe resource paths
└── web/
    ├── index.html          # Arc Reactor HUD layout, modals, Command Palette
    ├── styles.css          # Dark glassmorphic HUD styling
    └── app.js              # Voice recorder, waveform ring, sparklines, SFX, UI logic
```
