(() => {
  const state = {
    config: {
      assistant_name: "Jarvis",
      user_name: "Sir",
      gemini_configured: false,
      voice_enabled: true,
      voice_engine: "auto",
      voice_lang: "en-IN",
      voice_name: "",
      voice_rate: 1.0,
      voice_pitch: 1.0,
      wake_word: "hey jarvis",
    },
    wakeMode: false,
    listening: false,
    winListening: false,
    recActive: false,
    recMode: "",
    recTimer: null,
    recStartMs: 0,
    mediaRecorder: null,
    mediaStream: null,
    audioChunks: [],
    audioCtx: null,
    meterRaf: null,
    browserVoiceBroken: false,
    recognition: null,
    voices: [],
    sfxEnabled: true,
    liveEnergy: 0,
    cpuHistory: [],
    ramHistory: [],
    paletteIndex: 0,
    paletteFiltered: [],
    playerWin: null,
    currentMedia: null,
  };

  const PALETTE_ITEMS = [
    { label: "Analyze My Screen (AI Vision)", tag: "vision", cmd: "what's on my screen?" },
    { label: "Good Morning Routine", tag: "routine", routine: "good_morning" },
    { label: "Work Mode (Brightness 85%, VS Code, GitHub)", tag: "routine", routine: "work_mode" },
    { label: "Focus Mode (Mute + 25m Pomodoro)", tag: "routine", routine: "focus_mode" },
    { label: "Chill Mode (Brightness 55%, YouTube)", tag: "routine", routine: "chill_mode" },
    { label: "Night Mode (Brightness 20%, Reminders)", tag: "routine", routine: "night_mode" },
    { label: "Take Screenshot", tag: "system", cmd: "take screenshot" },
    { label: "System Diagnostics", tag: "system", cmd: "system status" },
    { label: "Check Battery", tag: "system", cmd: "battery" },
    { label: "Check Weather", tag: "info", cmd: "weather" },
    { label: "Check Wi-Fi & IP", tag: "network", cmd: "wifi" },
    { label: "Volume Up", tag: "audio", cmd: "volume up" },
    { label: "Volume Down", tag: "audio", cmd: "volume down" },
    { label: "Mute / Unmute", tag: "audio", cmd: "mute" },
    { label: "Lock Laptop Screen", tag: "system", cmd: "lock screen" },
    { label: "Organize Downloads Folder", tag: "files", cmd: "organize downloads" },
    { label: "Open VS Code", tag: "app", cmd: "open vscode" },
    { label: "Open Chrome", tag: "app", cmd: "open chrome" },
    { label: "Open Notepad", tag: "app", cmd: "open notepad" },
    { label: "Open Calculator", tag: "app", cmd: "open calculator" },
    { label: "Open File Explorer / Downloads", tag: "files", cmd: "open downloads" },
    { label: "Open YouTube", tag: "web", cmd: "open youtube" },
    { label: "Open GitHub", tag: "web", cmd: "open github" },
    { label: "Show My Notes", tag: "notes", cmd: "show notes" },
    { label: "Show Active Reminders", tag: "timer", cmd: "show reminders" },
    { label: "Tell Me a Joke", tag: "fun", cmd: "tell me a joke" },
    { label: "New Chat / Clear Conversation", tag: "chat", cmd: "new chat" },
    { label: "Show All Commands (Help)", tag: "help", cmd: "help" },
  ];

  // --- Subtle Sci-Fi UI Sound Effects (Web Audio API, zero external files) ---
  function playSfx(kind = "ok") {
    if (!state.sfxEnabled) return;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    try {
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      const now = ctx.currentTime;

      if (kind === "mic_on") {
        osc.type = "sine";
        osc.frequency.setValueAtTime(520, now);
        osc.frequency.exponentialRampToValueAtTime(880, now + 0.09);
        gain.gain.setValueAtTime(0.06, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.14);
        osc.start(now);
        osc.stop(now + 0.15);
      } else if (kind === "mic_off") {
        osc.type = "sine";
        osc.frequency.setValueAtTime(760, now);
        osc.frequency.exponentialRampToValueAtTime(420, now + 0.09);
        gain.gain.setValueAtTime(0.05, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.13);
        osc.start(now);
        osc.stop(now + 0.14);
      } else if (kind === "alert") {
        osc.type = "triangle";
        osc.frequency.setValueAtTime(880, now);
        osc.frequency.setValueAtTime(1174, now + 0.1);
        gain.gain.setValueAtTime(0.08, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.35);
        osc.start(now);
        osc.stop(now + 0.36);
      } else {
        osc.type = "sine";
        osc.frequency.setValueAtTime(660, now);
        osc.frequency.exponentialRampToValueAtTime(990, now + 0.07);
        gain.gain.setValueAtTime(0.035, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.11);
        osc.start(now);
        osc.stop(now + 0.12);
      }
      setTimeout(() => { try { ctx.close(); } catch {} }, 500);
    } catch {}
  }

  // --- Animated Arc Reactor Waveform Canvas ---
  function startWaveformLoop() {
    const canvas = $("waveformCanvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const cx = canvas.width / 2;
    const cy = canvas.height / 2;
    let phase = 0;

    function frame() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      const mode = document.body.dataset.state || "idle";
      phase += mode === "thinking" ? 0.14 : (mode === "listening" || mode === "speaking" ? 0.09 : 0.03);

      const baseR = 76;
      const bars = 48;
      let color = "rgba(56, 189, 248, 0.55)";
      let amp = 4;

      if (mode === "listening") {
        color = "rgba(34, 197, 94, 0.85)";
        amp = 6 + state.liveEnergy * 24;
      } else if (mode === "thinking") {
        color = "rgba(245, 158, 11, 0.82)";
        amp = 11;
      } else if (mode === "speaking") {
        color = "rgba(125, 211, 252, 0.9)";
        amp = 10 + Math.abs(Math.sin(phase * 2.2)) * 10;
      }

      ctx.strokeStyle = color;
      ctx.lineWidth = 2.2;
      ctx.lineCap = "round";

      for (let i = 0; i < bars; i++) {
        const angle = (i / bars) * Math.PI * 2;
        const wave = Math.sin(angle * 5 + phase) * 0.5 + Math.cos(angle * 3 - phase * 1.4) * 0.5;
        const h = Math.max(2, Math.abs(wave) * amp + 2);
        const x1 = cx + Math.cos(angle) * baseR;
        const y1 = cy + Math.sin(angle) * baseR;
        const x2 = cx + Math.cos(angle) * (baseR + h);
        const y2 = cy + Math.sin(angle) * (baseR + h);
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  // --- Sparkline Trend Graphs ---
  function drawSparkline(canvasId, values, strokeColor) {
    const canvas = $(canvasId);
    if (!canvas || values.length < 2) return;
    const ctx = canvas.getContext("2d");
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    ctx.beginPath();
    values.forEach((v, idx) => {
      const x = (idx / (Math.max(1, values.length - 1))) * w;
      const y = h - (Math.max(0, Math.min(100, v)) / 100) * (h - 4) - 2;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = strokeColor;
    ctx.lineWidth = 1.8;
    ctx.stroke();

    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, strokeColor.replace("1)", "0.28)"));
    grad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = grad;
    ctx.fill();
  }

  // --- Smart Routine Runner ---
  async function runRoutine(routineId, label) {
    setCoreState("thinking", "RUN");
    $("liveTranscript").textContent = `Running ${label || routineId}...`;
    appendMessage("user", `Run ${label || routineId.replace("_", " ")}`);
    try {
      const res = await api("/api/routines/run", {
        method: "POST",
        body: JSON.stringify({ id: routineId }),
      });
      appendMessage("assistant", res.reply, { source: "routine" });
      playSfx("ok");
      if (res.refresh === "reminders") loadReminders();
      speak(res.reply);
      $("liveTranscript").textContent = "Routine complete";
    } catch (err) {
      setCoreState("idle", "IDLE");
      showToast("Routine Error", err.message);
    }
  }

  // --- Command Palette (Ctrl+K) ---
  function renderPalette(query = "") {
    const q = query.trim().toLowerCase();
    state.paletteFiltered = PALETTE_ITEMS.filter(
      (item) => !q || item.label.toLowerCase().includes(q) || item.tag.toLowerCase().includes(q)
    );
    state.paletteIndex = 0;
    const list = $("paletteList");
    list.innerHTML = "";
    if (!state.paletteFiltered.length) {
      list.innerHTML = `<div class="empty-state">Press Enter to send "${escapeHtml(query)}" directly to Jarvis.</div>`;
      return;
    }
    state.paletteFiltered.forEach((item, idx) => {
      const el = document.createElement("div");
      el.className = `palette-item${idx === state.paletteIndex ? " selected" : ""}`;
      el.innerHTML = `<span>${escapeHtml(item.label)}</span><span class="palette-tag">${escapeHtml(item.tag)}</span>`;
      el.addEventListener("click", () => executePaletteItem(item));
      list.appendChild(el);
    });
  }

  function openPalette() {
    $("paletteModal").classList.remove("hidden");
    $("paletteInput").value = "";
    renderPalette("");
    setTimeout(() => $("paletteInput").focus(), 20);
  }

  function closePalette() {
    $("paletteModal").classList.add("hidden");
  }

  function executePaletteItem(item) {
    closePalette();
    if (!item) return;
    if (item.routine) runRoutine(item.routine, item.label);
    else if (item.cmd) sendCommand(item.cmd);
  }

  const $ = (id) => document.getElementById(id);

  function setCoreState(mode, label) {
    document.body.dataset.state = mode;
    const text = label || mode.toUpperCase();
    $("coreStateLabel").textContent = text;
  }

  function showToast(title, message) {
    const el = document.createElement("div");
    el.className = "toast";
    el.innerHTML = `<strong>${escapeHtml(title)}</strong><div>${escapeHtml(message)}</div>`;
    $("toastStack").appendChild(el);
    setTimeout(() => el.remove(), 5500);
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function api(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  // --- Clock ---
  function updateClock() {
    const now = new Date();
    $("liveClock").textContent = now.toLocaleTimeString([], { hour12: true });
    $("liveDate").textContent = now.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });
  }

  // --- Chat rendering ---
  function appendMessage(role, text, extra = {}) {
    const stream = $("chatStream");
    const box = document.createElement("div");
    box.className = `msg ${role}`;

    const metaLabel = role === "user" ? state.config.user_name || "You" : `${state.config.assistant_name || "Jarvis"}${extra.source ? " · " + extra.source : ""}`;
    let html = `<div class="msg-meta">${escapeHtml(metaLabel)}</div><div>${escapeHtml(text)}</div>`;

    if (extra.attachment && extra.attachment.type === "image" && extra.attachment.url) {
      html += `<img class="msg-img" src="${escapeHtml(extra.attachment.url)}" alt="Screenshot" />`;
    }
    box.innerHTML = html;

    if (extra.confirmation) {
      const c = extra.confirmation;
      const card = document.createElement("div");
      card.className = "confirm-card";
      card.innerHTML = `
        <div><strong>Approval Required:</strong> ${escapeHtml(c.summary)}</div>
        <div class="confirm-actions">
          <button class="btn-approve">Approve</button>
          <button class="btn-deny">Cancel</button>
        </div>
      `;
      const approveBtn = card.querySelector(".btn-approve");
      const denyBtn = card.querySelector(".btn-deny");
      const handle = async (approved) => {
        approveBtn.disabled = true;
        denyBtn.disabled = true;
        try {
          const res = await api("/api/confirm", {
            method: "POST",
            body: JSON.stringify({ id: c.id, approved }),
          });
          card.remove();
          appendMessage("assistant", res.reply, { source: res.source });
          speak(res.reply);
          refreshAllLists();
        } catch (err) {
          showToast("Error", err.message);
        }
      };
      approveBtn.addEventListener("click", () => handle(true));
      denyBtn.addEventListener("click", () => handle(false));
      box.appendChild(card);
    }

    stream.appendChild(box);
    stream.scrollTop = stream.scrollHeight;
  }

  // --- Single-Browser Media Handler (Spotify -> Desktop App, YouTube -> Chrome ONLY) ---
  async function playMediaInSingleTab(media) {
    if (!media) return;
    state.currentMedia = media;
    $("nowPlayingTitle").textContent = media.title || "Now Playing";
    $("nowPlayingBar").classList.remove("hidden");

    const wrap = $("npFrameWrap");
    wrap.innerHTML = "";
    wrap.classList.add("hidden");

    // Spotify desktop app is already launched by Python via spotify: URI — never open a browser tab!
    if (media.provider === "spotify_app" || !media.url) {
      $("npOpenTabBtn").classList.add("hidden");
      return;
    }

    $("npOpenTabBtn").classList.remove("hidden");

    // Open ONLY in Chrome (never in the embedded browser view — fixes double-browser bug!)
    try {
      await api("/api/media/open", {
        method: "POST",
        body: JSON.stringify({ url: media.url }),
      });
    } catch {
      showToast("Player", `Click "Open Tab ↗" to play: ${media.title || "track"}`);
    }
  }

  function closeMediaPlayer() {
    state.currentMedia = null;
    $("nowPlayingBar").classList.add("hidden");
    const wrap = $("npFrameWrap");
    wrap.innerHTML = "";
    wrap.classList.add("hidden");
  }

  // --- Send command ---
  async function sendCommand(text) {
    const clean = (text || "").trim();
    if (!clean) return;
    $("commandInput").value = "";
    appendMessage("user", clean);
    setCoreState("thinking", "THINK");
    $("liveTranscript").textContent = "Processing...";

    try {
      const res = await api("/api/command", {
        method: "POST",
        body: JSON.stringify({ text: clean }),
      });
      appendMessage("assistant", res.reply, {
        source: res.source,
        attachment: res.attachment,
        confirmation: res.confirmation,
      });
      $("liveTranscript").textContent = "Ready";
      playSfx("ok");
      if (res.media) playMediaInSingleTab(res.media);
      if (res.refresh === "history") loadHistory();
      if (res.refresh === "notes") loadNotes();
      if (res.refresh === "reminders") loadReminders();
      if (res.refresh === "clipboard") loadClipboard();
      speak(res.reply);
    } catch (err) {
      setCoreState("idle", "IDLE");
      appendMessage("assistant", `Connection error: ${err.message}`, { source: "error" });
    }
  }

  // --- Text-to-Speech ---
  function loadVoices() {
    if (!("speechSynthesis" in window)) return;
    state.voices = window.speechSynthesis.getVoices() || [];
    const sel = $("cfgVoiceName");
    if (!sel) return;
    const prev = state.config.voice_name || "";
    sel.innerHTML = `<option value="">System Default</option>`;
    for (const v of state.voices) {
      const opt = document.createElement("option");
      opt.value = v.name;
      opt.textContent = `${v.name} (${v.lang})`;
      if (v.name === prev) opt.selected = true;
      sel.appendChild(opt);
    }
  }

  function speak(rawText) {
    if (!state.config.voice_enabled || !("speechSynthesis" in window)) {
      setCoreState("idle", "IDLE");
      return;
    }
    const clean = String(rawText || "")
      .replace(/[•`*_#]/g, "")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 480);
    if (!clean) {
      setCoreState("idle", "IDLE");
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(clean);
      utter.rate = state.config.voice_rate || 1.0;
      utter.pitch = state.config.voice_pitch || 1.0;
      if (state.config.voice_name) {
        const match = state.voices.find((v) => v.name === state.config.voice_name);
        if (match) utter.voice = match;
      }
      utter.onstart = () => setCoreState("speaking", "SPEAK");
      utter.onend = () => {
        if (state.listening) setCoreState("listening", "LISTEN");
        else setCoreState("idle", "IDLE");
      };
      utter.onerror = () => setCoreState("idle", "IDLE");
      window.speechSynthesis.speak(utter);
    } catch {
      setCoreState("idle", "IDLE");
    }
  }

  // --- Speech Recognition (Dual Engine: Browser Web Speech + Windows Offline Mic) ---
  async function listenWithWindowsMic(fromFallback = false) {
    if (state.winListening) return;
    state.winListening = true;
    state.listening = true;
    $("micBtn").classList.add("active");
    setCoreState("listening", "LISTEN");
    $("liveTranscript").textContent = fromFallback
      ? "Using Windows Local Mic... Speak now!"
      : "Listening via Windows Local Mic... Speak now!";

    try {
      window.speechSynthesis && window.speechSynthesis.cancel();
      const res = await api("/api/voice/listen", {
        method: "POST",
        body: JSON.stringify({ timeout: 8 }),
      });
      if (res.ok && res.text) {
        const heard = String(res.text).trim();
        $("liveTranscript").textContent = `Heard: "${heard}"`;
        if (state.wakeMode) {
          const ww = (state.config.wake_word || "hey jarvis").toLowerCase();
          if (heard.toLowerCase().includes(ww) || heard.toLowerCase().startsWith("jarvis")) {
            await sendCommand(heard);
          } else {
            $("liveTranscript").textContent = `Heard "${heard}" (say "${ww}" to trigger)`;
          }
        } else {
          await sendCommand(heard);
        }
      } else {
        const msg = res.message || "Could not hear you. Please try again.";
        $("liveTranscript").textContent = msg;
        if (!state.wakeMode) showToast("Microphone", msg);
      }
    } catch (err) {
      $("liveTranscript").textContent = `Windows mic error: ${err.message}`;
      showToast("Microphone Error", err.message);
    } finally {
      state.winListening = false;
      state.listening = false;
      $("micBtn").classList.remove("active");
      if (state.wakeMode) {
        setTimeout(() => listenWithWindowsMic(false), 400);
      } else if (document.body.dataset.state === "listening") {
        setCoreState("idle", "IDLE");
      }
    }
  }

  function initSpeechRecognition() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) return null;
    const rec = new SpeechRec();
    rec.lang = state.config.voice_lang || "en-IN";
    rec.interimResults = true;
    rec.continuous = false;

    rec.onstart = () => {
      state.listening = true;
      $("micBtn").classList.add("active");
      setCoreState("listening", "LISTEN");
      $("liveTranscript").textContent = state.wakeMode
        ? `Listening for "${state.config.wake_word}"...`
        : "Listening... Speak now";
    };

    rec.onresult = (event) => {
      let interim = "";
      let finalText = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const chunk = event.results[i][0].transcript;
        if (event.results[i].isFinal) finalText += chunk;
        else interim += chunk;
      }
      if (interim) $("liveTranscript").textContent = `Heard: "${interim}"`;
      if (finalText.trim()) {
        const heard = finalText.trim();
        if (state.wakeMode) {
          const ww = (state.config.wake_word || "hey jarvis").toLowerCase();
          if (heard.toLowerCase().includes(ww) || heard.toLowerCase().startsWith("jarvis")) {
            sendCommand(heard);
          } else {
            $("liveTranscript").textContent = `Heard "${heard}" (say "${ww}" to trigger)`;
          }
        } else {
          sendCommand(heard);
        }
      }
    };

    rec.onerror = (ev) => {
      const code = ev.error;
      if (code === "no-speech" || code === "aborted") {
        $("liveTranscript").textContent = "No speech detected — tap the core and try again.";
        return;
      }
      if (code === "network" || code === "service-not-allowed" || code === "not-allowed" || code === "audio-capture") {
        if ((state.config.voice_engine || "auto") === "auto") {
          state.browserVoiceBroken = true;
          state.listening = false;
          $("micBtn").classList.remove("active");
          $("liveTranscript").textContent = `Browser speech unavailable (${code}) — switching to Windows Local Mic...`;
          showToast("Voice Fallback", `Switching to Windows Local Mic (${code}).`);
          setTimeout(() => listenWithWindowsMic(true), 150);
          return;
        }
      }
      $("liveTranscript").textContent = `Mic error: ${code}`;
      showToast("Microphone Error", `Browser reported: ${code}`);
    };

    rec.onend = () => {
      state.listening = false;
      $("micBtn").classList.remove("active");
      if (state.wakeMode && !state.browserVoiceBroken) {
        setTimeout(() => {
          try {
            rec.start();
          } catch {}
        }, 350);
      } else if (document.body.dataset.state === "listening") {
        setCoreState("idle", "IDLE");
      }
    };
    return rec;
  }

  // --- High-Accuracy Click-to-Record (Browser WASAPI MediaRecorder -> Gemini, with Windows fallback) ---
  function stopMeter() {
    if (state.meterRaf) {
      cancelAnimationFrame(state.meterRaf);
      state.meterRaf = null;
    }
    if (state.audioCtx) {
      try { state.audioCtx.close(); } catch {}
      state.audioCtx = null;
    }
    const meter = $("micMeter");
    const fill = $("micMeterFill");
    if (meter) meter.classList.add("hidden");
    if (fill) fill.style.width = "0%";
    state.liveEnergy = 0;
  }

  function startMeter(stream) {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      state.audioCtx = ctx;
      const data = new Uint8Array(analyser.frequencyBinCount);
      const meter = $("micMeter");
      const fill = $("micMeterFill");
      if (meter) meter.classList.remove("hidden");

      const tick = () => {
        if (!state.recActive) return;
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (let i = 0; i < data.length; i++) {
          const v = (data[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / data.length);
        state.liveEnergy = Math.min(1, rms * 3.8);
        const pct = Math.min(100, Math.round(rms * 380));
        if (fill) fill.style.width = `${pct}%`;
        state.meterRaf = requestAnimationFrame(tick);
      };
      tick();
    } catch {}
  }

  function blobToBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(String(reader.result || ""));
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  }

  async function startBrowserMediaRecorder() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
      return false;
    }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeCandidates = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
    const mimeType = mimeCandidates.find((m) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(m)) || "";
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);

    state.mediaStream = stream;
    state.mediaRecorder = recorder;
    state.audioChunks = [];
    state.recMode = "browser_media";
    state.recActive = true;
    state.listening = true;
    state.recStartMs = Date.now();

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) state.audioChunks.push(ev.data);
    };

    recorder.onstop = async () => {
      stopMeter();
      const tracks = state.mediaStream ? state.mediaStream.getTracks() : [];
      tracks.forEach((t) => t.stop());
      state.mediaStream = null;
      const actualMime = recorder.mimeType || mimeType || "audio/webm";
      const blob = new Blob(state.audioChunks, { type: actualMime });
      state.audioChunks = [];

      if (blob.size < 400) {
        setCoreState("idle", "IDLE");
        $("liveTranscript").textContent = "Recording was too short. Try speaking a bit longer.";
        return;
      }

      setCoreState("thinking", "HEAR");
      $("liveTranscript").textContent = "Transcribing your voice with Gemini...";
      try {
        const dataUrl = await blobToBase64(blob);
        const res = await api("/api/voice/transcribe", {
          method: "POST",
          body: JSON.stringify({ audio: dataUrl, mime_type: actualMime }),
        });
        if (res.ok && res.text) {
          const heard = String(res.text).trim();
          $("liveTranscript").textContent = `Heard (${res.engine || "gemini"}): "${heard}"`;
          await sendCommand(heard);
        } else {
          const msg = res.message || "Could not recognize speech. Please try again.";
          setCoreState("idle", "IDLE");
          $("liveTranscript").textContent = msg;
          showToast("Microphone", msg);
        }
      } catch (err) {
        setCoreState("idle", "IDLE");
        $("liveTranscript").textContent = `Transcription error: ${err.message}`;
        showToast("Microphone Error", err.message);
      }
    };

    recorder.start(200);
    playSfx("mic_on");
    startMeter(stream);
    $("micBtn").classList.add("active");
    setCoreState("listening", "REC");
    $("liveTranscript").textContent = "Recording 0:00 — Speak now, then click again to send";
    if (state.recTimer) clearInterval(state.recTimer);
    state.recTimer = setInterval(() => {
      const s = Math.floor((Date.now() - state.recStartMs) / 1000);
      $("liveTranscript").textContent = `Recording 0:${String(s).padStart(2, "0")} — Click core or mic to stop & send`;
      if (s >= 25) toggleStudioMic();
    }, 250);
    return true;
  }

  async function toggleStudioMic() {
    if (!state.recActive) {
      window.speechSynthesis && window.speechSynthesis.cancel();
      // 1. Prefer modern browser WASAPI MediaRecorder -> Gemini 2.5 Flash (when Gemini key is configured)
      if (state.config.gemini_configured && (state.config.voice_engine || "auto") === "auto") {
        try {
          const started = await startBrowserMediaRecorder();
          if (started) return;
        } catch (err) {
          console.warn("Browser MediaRecorder unavailable, falling back to Windows MCI:", err);
        }
      }

      // 2. Fallback: Windows winmm.dll MCI recorder
      try {
        const res = await api("/api/voice/start", { method: "POST" });
        if (!res.ok) {
          showToast("Microphone Error", res.message || "Could not start recording.");
          $("liveTranscript").textContent = res.message || "Could not start recording.";
          return;
        }
        state.recMode = "windows_mci";
        state.recActive = true;
        state.listening = true;
        state.recStartMs = Date.now();
        $("micBtn").classList.add("active");
        setCoreState("listening", "REC");
        $("liveTranscript").textContent = "Recording 0:00 (Windows Mic) — Click again to stop & send";
        if (state.recTimer) clearInterval(state.recTimer);
        state.recTimer = setInterval(() => {
          const s = Math.floor((Date.now() - state.recStartMs) / 1000);
          $("liveTranscript").textContent = `Recording 0:${String(s).padStart(2, "0")} — Click core or mic to stop & send`;
          if (s >= 25) toggleStudioMic();
        }, 250);
      } catch (err) {
        showToast("Microphone Error", err.message);
      }
      return;
    }

    // Stop active recording
    playSfx("mic_off");
    if (state.recTimer) {
      clearInterval(state.recTimer);
      state.recTimer = null;
    }
    const mode = state.recMode;
    state.recActive = false;
    state.listening = false;
    state.recMode = "";
    $("micBtn").classList.remove("active");

    if (mode === "browser_media" && state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
      try {
        state.mediaRecorder.stop();
      } catch (err) {
        stopMeter();
        setCoreState("idle", "IDLE");
      }
      return;
    }

    setCoreState("thinking", "HEAR");
    $("liveTranscript").textContent = "Transcribing your voice...";
    try {
      const res = await api("/api/voice/stop", { method: "POST" });
      if (res.ok && res.text) {
        const heard = String(res.text).trim();
        $("liveTranscript").textContent = `Heard (${res.engine || "mic"}): "${heard}"`;
        await sendCommand(heard);
      } else {
        const msg = res.message || "Could not recognize speech. Please try again.";
        setCoreState("idle", "IDLE");
        $("liveTranscript").textContent = msg;
        showToast("Microphone", msg);
      }
    } catch (err) {
      setCoreState("idle", "IDLE");
      $("liveTranscript").textContent = `Voice error: ${err.message}`;
      showToast("Microphone Error", err.message);
    }
  }

  function toggleListen() {
    const engine = state.config.voice_engine || "auto";
    // Best path: Gemini AI audio transcription directly from laptop WAV mic
    if (engine === "auto" && state.config.gemini_configured) {
      toggleStudioMic();
      return;
    }
    if (engine === "windows" || (engine === "auto" && state.browserVoiceBroken)) {
      toggleStudioMic();
      return;
    }

    if (!state.recognition) state.recognition = initSpeechRecognition();
    if (!state.recognition) {
      if (engine === "auto") {
        state.browserVoiceBroken = true;
        listenWithWindowsMic(true);
      } else {
        $("liveTranscript").textContent = "Browser Speech API unavailable here. Switch Mic Engine to Windows Local Mic in Settings.";
        showToast("Voice Unavailable", "Switch Mic Engine to Windows Local Mic in Settings.");
      }
      return;
    }

    state.recognition.lang = state.config.voice_lang || "en-IN";
    if (state.listening) {
      state.recognition.stop();
      return;
    }
    try {
      window.speechSynthesis && window.speechSynthesis.cancel();
      state.recognition.start();
    } catch {
      if (engine === "auto") listenWithWindowsMic(true);
    }
  }

  function toggleWakeWord() {
    state.wakeMode = !state.wakeMode;
    $("wakeToggleBtn").classList.toggle("active", state.wakeMode);
    $("wakeToggleLabel").textContent = state.wakeMode ? "Wake Word: On" : "Wake Word: Off";
    if (state.wakeMode && !state.listening) {
      toggleListen();
    } else if (!state.wakeMode && state.recognition && state.listening) {
      try { state.recognition.stop(); } catch {}
    }
  }

  // --- Telemetry ---
  async function loadStatus() {
    try {
      const s = await api("/api/status");
      $("cpuVal").textContent = `${s.cpu}%`;
      $("cpuBar").style.width = `${Math.min(100, s.cpu)}%`;
      $("ramVal").textContent = `${s.ram_pct}%`;
      $("ramBar").style.width = `${Math.min(100, s.ram_pct)}%`;
      $("cpuTrendVal").textContent = `${s.cpu}%`;
      $("ramTrendVal").textContent = `${s.ram_pct}%`;
      state.cpuHistory.push(Number(s.cpu || 0));
      state.ramHistory.push(Number(s.ram_pct || 0));
      if (state.cpuHistory.length > 24) state.cpuHistory.shift();
      if (state.ramHistory.length > 24) state.ramHistory.shift();
      drawSparkline("cpuSpark", state.cpuHistory, "rgba(56, 189, 248, 1)");
      drawSparkline("ramSpark", state.ramHistory, "rgba(34, 197, 94, 1)");
      $("diskVal").textContent = `${s.disk_pct}%`;
      $("diskBar").style.width = `${Math.min(100, s.disk_pct)}%`;
      if (s.battery_pct >= 0) {
        $("batVal").textContent = `${s.battery_pct}%${s.charging ? " ⚡" : ""}`;
        $("batBar").style.width = `${Math.min(100, s.battery_pct)}%`;
      } else {
        $("batVal").textContent = "AC";
        $("batBar").style.width = "100%";
      }
      $("hostVal").textContent = s.hostname || "—";
      $("ipVal").textContent = s.ip || "—";
      $("uptimeVal").textContent = `${s.uptime_hours || 0}h`;
      if (s.brightness >= 0 && document.activeElement !== $("brightnessSlider")) {
        $("brightnessSlider").value = s.brightness;
        $("brightnessLabel").textContent = `${s.brightness}%`;
      }
    } catch {}
  }

  // --- Alerts Polling ---
  async function pollAlerts() {
    try {
      const res = await api("/api/alerts");
      for (const a of res.alerts || []) {
        playSfx("alert");
        showToast(a.title, a.message);
        appendMessage("assistant", `⏰ ${a.title}: ${a.message}`, { source: "timer" });
        speak(`${a.title}. ${a.message}`);
        loadReminders();
      }
    } catch {}
  }

  // --- Lists ---
  async function loadNotes() {
    try {
      const res = await api("/api/notes");
      const wrap = $("notesList");
      if (!res.items.length) {
        wrap.innerHTML = `<div class="empty-state">No notes yet.</div>`;
        return;
      }
      wrap.innerHTML = "";
      for (const n of res.items) {
        const card = document.createElement("div");
        card.className = "item-card";
        card.innerHTML = `<div class="item-text">${escapeHtml(n.content)}</div><button class="tiny-btn">✕</button>`;
        card.querySelector("button").addEventListener("click", async () => {
          await api(`/api/notes/${n.id}`, { method: "DELETE" });
          loadNotes();
        });
        wrap.appendChild(card);
      }
    } catch {}
  }

  async function loadReminders() {
    try {
      const res = await api("/api/reminders");
      const wrap = $("remindersList");
      if (!res.items.length) {
        wrap.innerHTML = `<div class="empty-state">No active reminders.</div>`;
        return;
      }
      wrap.innerHTML = "";
      for (const r of res.items) {
        const when = new Date(r.due_at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        const card = document.createElement("div");
        card.className = "item-card";
        card.innerHTML = `
          <div class="item-text">
            <div>${escapeHtml(r.message)}</div>
            <div class="item-sub">Due ${when}</div>
          </div>
          <button class="tiny-btn">Done</button>
        `;
        card.querySelector("button").addEventListener("click", async () => {
          await api("/api/reminders/done", { method: "POST", body: JSON.stringify({ id: r.id }) });
          loadReminders();
        });
        wrap.appendChild(card);
      }
    } catch {}
  }

  async function loadClipboard() {
    try {
      const res = await api("/api/clipboard");
      const wrap = $("clipboardList");
      if (!res.items.length) {
        wrap.innerHTML = `<div class="empty-state">Clipboard history empty.</div>`;
        return;
      }
      wrap.innerHTML = "";
      for (const c of res.items) {
        const card = document.createElement("div");
        card.className = "item-card";
        card.innerHTML = `<div class="item-text">${escapeHtml(c.content.slice(0, 120))}</div><button class="tiny-btn">Copy</button>`;
        card.querySelector("button").addEventListener("click", async () => {
          await api("/api/clipboard/copy", { method: "POST", body: JSON.stringify({ text: c.content }) });
          showToast("Clipboard", "Copied back to clipboard.");
        });
        wrap.appendChild(card);
      }
    } catch {}
  }

  function refreshAllLists() {
    loadNotes();
    loadReminders();
    loadClipboard();
  }

  async function loadHistory() {
    try {
      const res = await api("/api/history");
      const stream = $("chatStream");
      stream.innerHTML = "";
      if (!res.items.length) {
        appendMessage(
          "assistant",
          `Systems online, ${state.config.user_name || "Sir"}. Say or type a command, or type "help" to see everything I can do.`,
          { source: "system" }
        );
        return;
      }
      for (const h of res.items) {
        appendMessage(h.role === "user" ? "user" : "assistant", h.text, { source: h.source });
      }
    } catch {}
  }

  // --- Config / Settings ---
  function applyConfig(cfg) {
    state.config = { ...state.config, ...cfg };
    const name = cfg.assistant_name || "Jarvis";
    $("assistantTitle").textContent = name.toUpperCase().split("").join(".").replace(/\s/g, " ") + ".";
    if (cfg.gemini_configured) {
      $("statusSubtitle").textContent = "SYSTEMS ONLINE · HYBRID + AI";
      $("geminiStatusHint").textContent = `Connected (${cfg.gemini_key_masked}) using ${cfg.gemini_model}.`;
    } else {
      $("statusSubtitle").textContent = "SYSTEMS ONLINE · LOCAL CORE";
      $("geminiStatusHint").textContent = "Not configured — add a free Gemini API key to unlock full AI chat & tool calling.";
    }
    $("ttsToggleBtn").classList.toggle("active", Boolean(cfg.voice_enabled));
    $("ttsToggleLabel").textContent = cfg.voice_enabled ? "Voice Out: On" : "Voice Out: Off";
  }

  async function loadConfig() {
    try {
      const cfg = await api("/api/config");
      applyConfig(cfg);
      loadVoices();
    } catch {}
  }

  function openSettings() {
    $("cfgAssistantName").value = state.config.assistant_name || "Jarvis";
    $("cfgUserName").value = state.config.user_name || "Sir";
    $("cfgWakeWord").value = state.config.wake_word || "hey jarvis";
    $("cfgGeminiKey").value = "";
    $("cfgGeminiModel").value = state.config.gemini_model || "gemini-2.5-flash";
    $("cfgClearKey").checked = false;
    $("cfgVoiceRate").value = state.config.voice_rate || 1.0;
    $("rateVal").textContent = Number(state.config.voice_rate || 1.0).toFixed(2);
    $("cfgVoicePitch").value = state.config.voice_pitch || 1.0;
    $("pitchVal").textContent = Number(state.config.voice_pitch || 1.0).toFixed(2);
    $("cfgVoiceEngine").value = state.config.voice_engine || "auto";
    $("cfgVoiceLang").value = state.config.voice_lang || "en-IN";
    $("cfgAutoSafePs").checked = state.config.auto_confirm_safe_ps !== false;
    $("cfgClipboardWatch").checked = state.config.clipboard_watcher !== false;
    loadVoices();
    $("settingsModal").classList.remove("hidden");
  }

  function closeSettings() {
    $("settingsModal").classList.add("hidden");
  }

  // --- Wire Events ---
  function bindEvents() {
    $("commandForm").addEventListener("submit", (e) => {
      e.preventDefault();
      sendCommand($("commandInput").value);
    });

    $("reactorBtn").addEventListener("click", toggleListen);
    $("micBtn").addEventListener("click", toggleListen);
    $("wakeToggleBtn").addEventListener("click", toggleWakeWord);

    $("ttsToggleBtn").addEventListener("click", async () => {
      const next = !state.config.voice_enabled;
      const cfg = await api("/api/config", { method: "POST", body: JSON.stringify({ voice_enabled: next }) });
      applyConfig(cfg);
      if (!next && "speechSynthesis" in window) window.speechSynthesis.cancel();
    });

    document.querySelectorAll("[data-cmd]").forEach((btn) => {
      btn.addEventListener("click", () => sendCommand(btn.dataset.cmd));
    });

    document.querySelectorAll("[data-routine]").forEach((btn) => {
      btn.addEventListener("click", () => runRoutine(btn.dataset.routine, btn.textContent.trim()));
    });

    $("paletteBtn").addEventListener("click", openPalette);
    $("sfxToggleBtn").addEventListener("click", () => {
      state.sfxEnabled = !state.sfxEnabled;
      $("sfxToggleBtn").classList.toggle("active", state.sfxEnabled);
      $("sfxToggleLabel").textContent = state.sfxEnabled ? "SFX: On" : "SFX: Off";
      if (state.sfxEnabled) playSfx("ok");
    });

    $("paletteModal").addEventListener("click", (e) => {
      if (e.target === $("paletteModal")) closePalette();
    });

    $("paletteInput").addEventListener("input", (e) => renderPalette(e.target.value));
    $("paletteInput").addEventListener("keydown", (e) => {
      const items = document.querySelectorAll(".palette-item");
      if (e.key === "ArrowDown" && items.length) {
        e.preventDefault();
        state.paletteIndex = (state.paletteIndex + 1) % items.length;
        items.forEach((el, i) => el.classList.toggle("selected", i === state.paletteIndex));
        items[state.paletteIndex].scrollIntoView({ block: "nearest" });
      } else if (e.key === "ArrowUp" && items.length) {
        e.preventDefault();
        state.paletteIndex = (state.paletteIndex - 1 + items.length) % items.length;
        items.forEach((el, i) => el.classList.toggle("selected", i === state.paletteIndex));
        items[state.paletteIndex].scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter") {
        e.preventDefault();
        if (state.paletteFiltered.length) {
          executePaletteItem(state.paletteFiltered[state.paletteIndex]);
        } else {
          const raw = $("paletteInput").value.trim();
          closePalette();
          if (raw) sendCommand(raw);
        }
      }
    });

    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if ($("paletteModal").classList.contains("hidden")) openPalette();
        else closePalette();
      } else if (e.ctrlKey && e.code === "Space") {
        e.preventDefault();
        toggleListen();
      } else if (e.key === "Escape") {
        closePalette();
        closeSettings();
      }
    });

    $("brightnessSlider").addEventListener("input", (e) => {
      $("brightnessLabel").textContent = `${e.target.value}%`;
    });
    $("brightnessSlider").addEventListener("change", async (e) => {
      try {
        const res = await api("/api/quick/brightness", {
          method: "POST",
          body: JSON.stringify({ level: Number(e.target.value) }),
        });
        showToast("Display", res.message);
      } catch {}
    });

    document.querySelectorAll(".tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
        document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
        tab.classList.add("active");
        $(`pane-${tab.dataset.tab}`).classList.add("active");
      });
    });

    $("noteForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const content = $("noteInput").value.trim();
      if (!content) return;
      await api("/api/notes", { method: "POST", body: JSON.stringify({ content }) });
      $("noteInput").value = "";
      loadNotes();
    });

    $("reminderForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const message = $("reminderMsg").value.trim();
      const mins = Math.max(1, Number($("reminderMins").value || 10));
      if (!message) return;
      const due_at = Date.now() / 1000 + mins * 60;
      await api("/api/reminders", { method: "POST", body: JSON.stringify({ message, due_at }) });
      $("reminderMsg").value = "";
      loadReminders();
      showToast("Reminder Set", `I'll remind you in ${mins} min.`);
    });

    $("clearClipboardBtn").addEventListener("click", async () => {
      await api("/api/clipboard/clear", { method: "POST" });
      loadClipboard();
    });

    async function startNewChat() {
      try {
        await api("/api/history/clear", { method: "POST" });
        await loadHistory();
        $("liveTranscript").textContent = "Fresh chat started — ready for your command.";
        playSfx("ok");
        showToast("New Chat", "Chat cleared. Starting fresh!");
        $("commandInput").focus();
      } catch (err) {
        showToast("Error", err.message);
      }
    }

    $("newChatBtn").addEventListener("click", startNewChat);
    $("clearHistoryBtn").addEventListener("click", startNewChat);

    $("npCloseBtn").addEventListener("click", closeMediaPlayer);
    $("npOpenTabBtn").addEventListener("click", () => {
      if (!state.currentMedia || !state.currentMedia.url) return;
      // Stop inline iframe so two copies don't play at once
      const wrap = $("npFrameWrap");
      wrap.innerHTML = "";
      wrap.classList.add("hidden");
      try {
        const w = window.open(state.currentMedia.url, "jarvis_player");
        if (w) {
          state.playerWin = w;
          w.focus && w.focus();
        }
      } catch {}
    });

    $("settingsBtn").addEventListener("click", openSettings);
    $("closeSettingsBtn").addEventListener("click", closeSettings);
    $("cancelSettingsBtn").addEventListener("click", closeSettings);
    $("cfgVoiceRate").addEventListener("input", (e) => ($("rateVal").textContent = Number(e.target.value).toFixed(2)));
    $("cfgVoicePitch").addEventListener("input", (e) => ($("pitchVal").textContent = Number(e.target.value).toFixed(2)));

    $("settingsForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = {
        assistant_name: $("cfgAssistantName").value.trim() || "Jarvis",
        user_name: $("cfgUserName").value.trim() || "Sir",
        wake_word: $("cfgWakeWord").value.trim() || "hey jarvis",
        gemini_api_key: $("cfgGeminiKey").value.trim(),
        clear_gemini_api_key: $("cfgClearKey").checked,
        gemini_model: $("cfgGeminiModel").value.trim() || "gemini-2.5-flash",
        voice_engine: $("cfgVoiceEngine").value,
        voice_lang: $("cfgVoiceLang").value,
        voice_name: $("cfgVoiceName").value,
        voice_rate: Number($("cfgVoiceRate").value),
        voice_pitch: Number($("cfgVoicePitch").value),
        auto_confirm_safe_ps: $("cfgAutoSafePs").checked,
        clipboard_watcher: $("cfgClipboardWatch").checked,
      };
      const cfg = await api("/api/config", { method: "POST", body: JSON.stringify(payload) });
      state.browserVoiceBroken = false;
      applyConfig(cfg);
      closeSettings();
      showToast("Settings", "Configuration saved.");
    });
  }

  // --- Boot ---
  async function boot() {
    updateClock();
    setInterval(updateClock, 1000);
    if ("speechSynthesis" in window) {
      window.speechSynthesis.onvoiceschanged = loadVoices;
      loadVoices();
    }
    bindEvents();
    startWaveformLoop();
    await loadConfig();
    await loadHistory();
    loadStatus();
    refreshAllLists();
    setInterval(loadStatus, 5000);
    setInterval(pollAlerts, 2000);
    setInterval(loadClipboard, 6000);
  }

  boot();
})();
