/**
 * BTDS Dashboard — Frontend Controller
 * Handles all API communication, UI state, and real-time polling.
 */

const API = "http://localhost:5000/api";

// ── Polling interval ──────────────────────────────────────────────────────────
const POLL_MS = 1500;
let _pollTimer = null;

// ═══════════════════════════════  API LAYER  ══════════════════════════════════

const Http = {
  async post(url, body = {}) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return r.json();
  },
  async get(url) {
    const r = await fetch(url);
    return r.json();
  },
};

// ═══════════════════════════════  LOGGER  ════════════════════════════════════

const Log = {
  _list: [],
  _el() { return document.getElementById("activity-log"); },

  add(msg, level = "info") {
    const now = new Date().toLocaleTimeString("en-GB", { hour12: false });
    this._list.unshift({ time: now, msg, level });
    if (this._list.length > 120) this._list.pop();
    this._render();
  },
  clear() {
    this._list = [];
    this._render();
  },
  _render() {
    const el = this._el();
    if (!el) return;
    el.innerHTML = this._list.map(e =>
      `<li class="log--${e.level}">
         <span class="log-time">${e.time}</span>
         <span class="log-msg">${e.msg}</span>
       </li>`
    ).join("");
  },
};

// ═══════════════════════════════  TOAST  ═════════════════════════════════════

const Toast = {
  _timer: null,
  show(msg, type = "info", ms = 3500) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.className = `toast toast--${type}`;
    el.classList.remove("hidden");
    clearTimeout(this._timer);
    this._timer = setTimeout(() => el.classList.add("hidden"), ms);
  },
};

// ═══════════════════════════════  UI  ════════════════════════════════════════

const UI = {
  // ── Status ──────────────────────────────────────────────────────────────────
  setRunning(running, demoMode = false) {
    const badge = document.getElementById("sys-badge");
    const demoBadge = document.getElementById("demo-badge");
    const startBtn = document.getElementById("btn-start");
    const stopBtn = document.getElementById("btn-stop");

    if (running) {
      badge.textContent = "● ONLINE";
      badge.className = "badge badge--online";
      startBtn.classList.add("hidden");
      stopBtn.classList.remove("hidden");
      demoBadge.classList.toggle("hidden", !demoMode);
    } else {
      badge.textContent = "● OFFLINE";
      badge.className = "badge badge--offline";
      startBtn.classList.remove("hidden");
      stopBtn.classList.add("hidden");
      demoBadge.classList.add("hidden");
    }
  },

  // ── Metrics ──────────────────────────────────────────────────────────────────
  updateMetrics(data) {
    const set = (id, val) => {
      const el = document.getElementById(id);
      if (el && el.textContent !== String(val)) el.textContent = val;
    };
    set("m-persons",    data.persons_count ?? 0);
    set("m-threats",    data.threats_count ?? 0);
    set("m-intrusions", data.intrusions_count ?? 0);
    set("m-alerts",     data.alert_count ?? 0);
    set("si-fps",       data.fps != null ? `${data.fps} fps` : "—");
    set("si-status",    data.is_running ? "RUNNING" : "OFFLINE");
    set("si-mode",      data.demo_mode ? "DEMO" : (data.is_running ? "LIVE" : "—"));
    set("si-frames",    data.frame_count ?? "—");
    set("si-uptime",    data.uptime_seconds != null ? `${fmtUptime(data.uptime_seconds)}` : "—");

    const fps = data.fps != null ? `${data.fps} FPS` : "-- FPS";
    const fpsEl = document.getElementById("fps-display");
    if (fpsEl) fpsEl.textContent = fps;
  },

  // ── Alert table ──────────────────────────────────────────────────────────────
  updateAlerts(alerts) {
    const tbody = document.getElementById("alert-body");
    if (!tbody) return;
    if (!alerts || alerts.length === 0) {
      tbody.innerHTML = `<tr class="empty-row"><td colspan="4">No alerts yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = alerts.slice(0, 40).map(a => `
      <tr>
        <td class="mono" style="font-size:12px">${a.timestamp ?? "—"}</td>
        <td>${a.type ?? "—"}</td>
        <td>${a.person_id ?? "—"}</td>
        <td><span class="sev sev--${a.severity ?? 'MEDIUM'}">${a.severity ?? "—"}</span></td>
      </tr>
    `).join("");
  },

  // ── Email modal ───────────────────────────────────────────────────────────────
  openEmailModal() {
    Http.get(`${API}/email/config`).then(d => {
      setVal("inp-sender",     d.sender_email ?? "");
      setVal("inp-recipients", (d.recipient_emails ?? []).filter(Boolean).join(", "));
      setVal("inp-threshold",  d.risk_threshold ?? 0.6);
      setVal("inp-cooldown",   d.cooldown_minutes ?? 5);
    }).catch(() => {});
    document.getElementById("email-modal").classList.remove("hidden");
  },
  closeEmailModal() {
    document.getElementById("email-modal").classList.add("hidden");
  },
};

// ═══════════════════════════════  APP  ═══════════════════════════════════════

const App = {
  async start() {
    Log.add("Starting system…", "info");
    try {
      const d = await Http.post(`${API}/system/start`);
      if (d.success) {
        UI.setRunning(true, d.demo_mode);
        Toast.show(d.message, "ok");
        Log.add(d.message, "ok");
        this._startPolling();
      } else {
        Toast.show(d.message || "Failed to start.", "error");
        Log.add(d.message || "Start failed.", "error");
      }
    } catch (e) {
      Toast.show("Cannot reach backend — is app.py running?", "error");
      Log.add("Connection error.", "error");
    }
  },

  async stop() {
    Log.add("Stopping system…", "info");
    try {
      const d = await Http.post(`${API}/system/stop`);
      if (d.success) {
        UI.setRunning(false);
        UI.updateMetrics({ is_running: false });
        Toast.show("System stopped.", "info");
        Log.add("System stopped.", "warn");
        this._stopPolling();
      } else {
        Toast.show(d.message || "Failed to stop.", "error");
      }
    } catch (e) {
      Toast.show("Connection error.", "error");
    }
  },

  async clearAlerts() {
    await Http.post(`${API}/detection/alerts/clear`);
    UI.updateAlerts([]);
    Log.add("Alert history cleared.", "info");
  },

  async saveEmailConfig() {
    const recipients = getVal("inp-recipients")
      .split(",").map(s => s.trim()).filter(Boolean);
    const payload = {
      sender_email:     getVal("inp-sender"),
      sender_password:  getVal("inp-password"),
      recipient_emails: recipients,
      risk_threshold:   parseFloat(getVal("inp-threshold")) || 0.6,
      cooldown_minutes: parseInt(getVal("inp-cooldown"))    || 5,
    };
    try {
      const d = await Http.post(`${API}/email/config`, payload);
      if (d.success) {
        Toast.show("Email config saved.", "ok");
        Log.add("Email config updated.", "ok");
        UI.closeEmailModal();
      } else {
        Toast.show(d.message || "Save failed.", "error");
      }
    } catch (e) {
      Toast.show("Connection error.", "error");
    }
  },

  async testEmail() {
    Toast.show("Sending test email…", "info");
    try {
      const d = await Http.post(`${API}/email/test`);
      Toast.show(d.message, d.success ? "ok" : "error");
      Log.add(`Test email: ${d.message}`, d.success ? "ok" : "error");
    } catch (e) {
      Toast.show("Connection error.", "error");
    }
  },

  // ── Polling ───────────────────────────────────────────────────────────────────
  _startPolling() {
    this._poll();
    _pollTimer = setInterval(() => this._poll(), POLL_MS);
  },
  _stopPolling() {
    clearInterval(_pollTimer);
    _pollTimer = null;
  },
  async _poll() {
    try {
      const [metrics, alerts] = await Promise.all([
        Http.get(`${API}/detection/metrics`),
        Http.get(`${API}/detection/alerts?limit=50`),
      ]);
      UI.updateMetrics(metrics);
      UI.updateAlerts(alerts);
      UI.setRunning(metrics.is_running, metrics.demo_mode);

      // Warn in log on new critical alert
      if (Array.isArray(alerts) && alerts[0]) {
        const a = alerts[0];
        if (a.severity === "CRITICAL") {
          Log.add(`⚠ CRITICAL — ${a.type} (Person ${a.person_id})`, "error");
        }
      }
    } catch (_) { /* network hiccup — skip */ }
  },

  // ── Boot-time check ───────────────────────────────────────────────────────────
  async init() {
    Log.add("Dashboard loaded. Checking backend…", "info");
    // Start video stream immediately
    startVideoStream();
    try {
      const d = await Http.get(`${API}/system/status`);
      if (d.is_running) {
        UI.setRunning(true, d.demo_mode);
        Log.add("Backend already running — reconnected.", "ok");
        this._startPolling();
      } else {
        Log.add("Backend ready. Press ▶ Start System.", "info");
      }
    } catch (_) {
      Log.add("Backend not reachable — ensure app.py is running.", "warn");
    }
  },
};

// ═══════════════════════════════  HELPERS  ═══════════════════════════════════

function getVal(id)       { return (document.getElementById(id)?.value ?? "").trim(); }
function setVal(id, val)  { const el = document.getElementById(id); if (el) el.value = val; }

function fmtUptime(s) {
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = Math.floor(s % 60);
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${sec}s`;
  return `${sec}s`;
}

// ── Video stream manager (continuous frame fetching to canvas) ──────────────
const videoCanvas = document.getElementById("video-feed");
let streamActive = false;

async function setupVideoCanvas() {
  if (!videoCanvas || !videoCanvas.getContext) return;
  
  // Set canvas resolution (can be different from display size)
  const setCanvasDimensions = () => {
    const rect = videoCanvas.getBoundingClientRect();
    // Use natural video dimensions
    videoCanvas.width = 960;
    videoCanvas.height = 540;
  };
  
  setCanvasDimensions();
  window.addEventListener("resize", setCanvasDimensions);
  
  const ctx = videoCanvas.getContext("2d");
  const fetchFrames = async () => {
    while (streamActive) {
      try {
        const response = await fetch("/api/video-frame-b64");
        if (!response.ok) {
          await new Promise(r => setTimeout(r, 100));
          continue;
        }
        
        const data = await response.json();
        if (data.frame) {
          const img = new Image();
          img.onload = () => {
            // Draw image to fill canvas
            ctx.drawImage(img, 0, 0, videoCanvas.width, videoCanvas.height);
          };
          img.onerror = () => {
            // On fetch error, show offline screen
            ctx.fillStyle = "#121618";
            ctx.fillRect(0, 0, videoCanvas.width, videoCanvas.height);
            ctx.fillStyle = "#888";
            ctx.font = "24px 'Share Tech Mono'";
            ctx.textAlign = "center";
            ctx.fillText("Stream unavailable", videoCanvas.width / 2, videoCanvas.height / 2 - 20);
          };
          img.src = data.frame;
        }
      } catch (e) {
        // Network error - show offline temporarily
        ctx.fillStyle = "#121618";
        ctx.fillRect(0, 0, videoCanvas.width, videoCanvas.height);
      }
      // Aim for ~30 FPS fetch rate
      await new Promise(r => setTimeout(r, 33));
    }
  };
  
  if (!streamActive) {
    streamActive = true;
    fetchFrames();
  }
}

function startVideoStream() {
  if (!streamActive) {
    setupVideoCanvas();
  }
}

function stopVideoStream() {
  streamActive = false;
}

// ── Boot ─────────────────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => App.init());
