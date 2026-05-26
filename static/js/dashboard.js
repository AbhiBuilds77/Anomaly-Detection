"use strict";

const socket = io({ transports: ["polling", "websocket"] });

const alertBanner    = document.getElementById("alert-banner");
const bannerText     = document.getElementById("banner-text");
const recBadge       = document.getElementById("rec-badge");
const tickerList     = document.getElementById("ticker-list");
const headerModePill = document.getElementById("header-mode-pill");

const elFps       = document.getElementById("fps-val");
const elUptime    = document.getElementById("uptime-val");
const elFrames    = document.getElementById("frames-val");
const elBigFps    = document.getElementById("big-fps");
const elBigFrames = document.getElementById("big-frames");
const elBigTotal  = document.getElementById("big-total");
const elBigUptime = document.getElementById("big-uptime");

const elWCount = document.getElementById("weapon-count");
const elFCount = document.getElementById("fire-count");
const elRCount = document.getElementById("robbery-count");
const elMCount = document.getElementById("mask-count");

const pills = {
  weapon:  { pill: document.getElementById("weapon-pill"),  sub: document.getElementById("weapon-sub"),  row: document.getElementById("row-weapon")  },
  fire:    { pill: document.getElementById("fire-pill"),    sub: document.getElementById("fire-sub"),    row: document.getElementById("row-fire")    },
  robbery: { pill: document.getElementById("robbery-pill"), sub: document.getElementById("robbery-sub"), row: document.getElementById("row-robbery") },
  mask:    { pill: document.getElementById("mask-pill"),    sub: document.getElementById("mask-sub"),    row: document.getElementById("row-mask")    },
};

let counts      = { weapon: 0, fire: 0, robbery: 0, mask: 0 };
let uptimeStart = null;
let chartData   = { labels: [], weapon: [], fire: [], robbery: [], mask: [] };
let alertChart  = null;
let currentMode = "all";
let modeChanging = false;

const MODE_CONFIG = {
  all:     { hint: "All detectors active simultaneously",         headerClass: "",             active: ["weapon","fire","robbery","mask"] },
  weapon:  { hint: "WEAPON ONLY — other detectors disabled",      headerClass: "mode-weapon",  active: ["weapon"] },
  fire:    { hint: "FIRE ONLY — other detectors disabled",        headerClass: "mode-fire",    active: ["fire"] },
  anomaly: { hint: "ANOMALY ONLY — other detectors disabled",     headerClass: "mode-anomaly", active: ["robbery"] },
  mask:    { hint: "MASK CHECK ONLY — other detectors disabled",  headerClass: "mode-mask",    active: ["mask"] },
};

socket.on("connect", () => {
  document.querySelectorAll(".dot").forEach(d => d.classList.remove("offline"));
});
socket.on("disconnect", () => {
  document.querySelectorAll(".dot").forEach(d => d.classList.add("offline"));
});
socket.on("status", (data) => {
  if (data.mode) applyModeUI(data.mode, false);
});
socket.on("mode_changed", (data) => {
  if (data.mode && data.mode !== currentMode) applyModeUI(data.mode, false);
});

let lastBannerTime = 0;

socket.on("alert", (data) => {
  const ts = data.ts || new Date().toLocaleTimeString();
  if (data.mode) applyModeUI(data.mode, false);

  setPill("weapon",  data.weapon,  "⚠ THREAT DETECTED");
  setPill("fire",    data.fire,    "🔥 DETECTED");
  setPill("robbery", data.robbery, "🚨 SUSPICIOUS");
  setPill("mask",    data.mask,    "😷 MASK WORN — SUSPICIOUS");

  const triggered = [];
  if (data.weapon)  triggered.push("⚠ WEAPON");
  if (data.fire)    triggered.push("🔥 FIRE");
  if (data.robbery) triggered.push("🚨 ANOMALY");
  if (data.mask)    triggered.push("😷 MASK WORN");

  const now = Date.now();
  if (triggered.length && now - lastBannerTime > 30000) {
    lastBannerTime = now;
    bannerText.textContent = triggered.join("  |  ") + "   " + ts;
    alertBanner.classList.add("visible");
    beep();
    setTimeout(() => alertBanner.classList.remove("visible"), 5000);
    triggered.forEach(t => {
      const key = t.includes("WEAPON") ? "weapon"
                : t.includes("FIRE")   ? "fire"
                : t.includes("MASK")   ? "mask"
                : "robbery";
      addTicker(key, ts);
    });
  }

  if (data.counts) { counts = data.counts; renderCounts(); }
});

socket.on("status_update", (data) => {
  setPill("weapon",  false);
  setPill("fire",    false);
  setPill("robbery", false);
  setPill("mask",    false);

  if (data.fps    !== undefined) { setEl(elFps, data.fps); setEl(elBigFps, data.fps); setEl(document.getElementById("fps-val2"), data.fps); }
  if (data.frames !== undefined) { const s = data.frames.toLocaleString(); setEl(elFrames, s); setEl(elBigFrames, s); }
  if (data.counts) { counts = data.counts; renderCounts(); }
  if (data.mode)   applyModeUI(data.mode, false);
});

function applyModeUI(mode, animate = true) {
  if (mode === currentMode && !animate) return;
  currentMode = mode;
  const cfg = MODE_CONFIG[mode] || MODE_CONFIG.all;

  document.querySelectorAll(".mode-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.mode === mode);
  });

  const hint = document.getElementById("mode-hint");
  if (hint) hint.textContent = cfg.hint;

  if (headerModePill) {
    headerModePill.textContent = mode.toUpperCase();
    headerModePill.className   = "header-mode-pill " + cfg.headerClass;
  }

  Object.entries(pills).forEach(([key, { row }]) => {
    if (!row) return;
    row.classList.toggle("dimmed", !cfg.active.includes(key));
  });
}

async function setMode(mode) {
  if (modeChanging || mode === currentMode) return;
  modeChanging = true;
  applyModeUI(mode, true);
  try {
    const res = await fetch("/api/mode", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });
    if (!res.ok) {
      const sr = await fetch("/api/mode");
      const sd = await sr.json();
      applyModeUI(sd.mode, false);
    }
  } catch(e) {
    console.error("Mode API error:", e);
  } finally {
    modeChanging = false;
  }
}

document.querySelectorAll(".mode-btn").forEach(btn => {
  btn.addEventListener("click", () => setMode(btn.dataset.mode));
});

function setPill(type, detected, alertText) {
  const { pill, sub } = pills[type];
  if (!pill) return;
  if (detected) {
    pill.textContent = "ALERT";
    pill.className   = "status-pill alert";
    if (sub) sub.textContent = alertText || "Detected";
  } else {
    pill.textContent = "CLEAR";
    pill.className   = "status-pill clear";
    if (sub) sub.textContent = type === "mask" ? "No mask detected" : "No threat";
  }
}

function renderCounts() {
  setEl(elWCount, counts.weapon  || 0);
  setEl(elFCount, counts.fire    || 0);
  setEl(elRCount, counts.robbery || 0);
  setEl(elMCount, counts.mask    || 0);
  const total = (counts.weapon||0)+(counts.fire||0)+(counts.robbery||0)+(counts.mask||0);
  setEl(elBigTotal, total);
}

function setEl(el, val) { if (el) el.textContent = val; }

function addTicker(type, ts) {
  const labels = { weapon: "⚠ WEAPON DETECTED", fire: "🔥 FIRE / SMOKE",
                   robbery: "🚨 SUSPICIOUS ACTIVITY", mask: "😷 MASK WORN — SUSPICIOUS" };
  const placeholder = tickerList.querySelector("[data-placeholder]");
  if (placeholder) placeholder.remove();
  const item = document.createElement("div");
  item.className = `ticker-item ${type}`;
  item.innerHTML = `<span class="ticker-time">${ts}</span><span class="ticker-text">${labels[type]}</span>`;
  tickerList.prepend(item);
  while (tickerList.children.length > 40) tickerList.removeChild(tickerList.lastChild);
}

const beepCooldown = {};

function beep() {
  const now = Date.now();
  if (beepCooldown.last && now - beepCooldown.last < 30000) return;
  beepCooldown.last = now;
  try {
    const ctx  = new (window.AudioContext || window.webkitAudioContext)();
    const osc  = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain); gain.connect(ctx.destination);
    osc.frequency.value = 900; osc.type = "square";
    gain.gain.setValueAtTime(0.07, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.3);
    osc.start(); osc.stop(ctx.currentTime + 0.3);
  } catch(e) {}
}

async function pollStatus() {
  try {
    const res  = await fetch("/api/status");
    if (!res.ok) return;
    const data = await res.json();

    setEl(elFps,    data.fps);
    setEl(elFrames, (data.frames_total || 0).toLocaleString());
    setEl(elBigFps,    data.fps);
    setEl(elBigFrames, (data.frames_total || 0).toLocaleString());
    setEl(document.getElementById("fps-val2"), data.fps);

    if (data.uptime_start && !uptimeStart) uptimeStart = new Date(data.uptime_start);
    if (uptimeStart) {
      const secs = Math.floor((Date.now() - uptimeStart) / 1000);
      const h = String(Math.floor(secs/3600)).padStart(2,"0");
      const m = String(Math.floor((secs%3600)/60)).padStart(2,"0");
      const s = String(secs%60).padStart(2,"0");
      const upStr = `${h}:${m}:${s}`;
      setEl(elUptime, upStr); setEl(elBigUptime, upStr);
    }

    if (data.alerts_today) { counts = data.alerts_today; renderCounts(); }
    if (data.mode) applyModeUI(data.mode, false);

    const label = new Date().toLocaleTimeString([], {hour:"2-digit",minute:"2-digit",second:"2-digit"});
    chartData.labels.push(label);
    chartData.weapon.push(counts.weapon   || 0);
    chartData.fire.push(  counts.fire     || 0);
    chartData.robbery.push(counts.robbery || 0);
    chartData.mask.push(  counts.mask     || 0);
    if (chartData.labels.length > 40) {
      ["labels","weapon","fire","robbery","mask"].forEach(k => chartData[k].shift());
    }
    if (alertChart) refreshChart();
  } catch(e) {}
}

function initChart() {
  const canvas = document.getElementById("alert-chart");
  if (!canvas || typeof Chart === "undefined") return;
  if (alertChart) { refreshChart(); return; }
  Chart.defaults.color = "#4a6880";
  alertChart = new Chart(canvas.getContext("2d"), {
    type: "line",
    data: {
      labels: [...chartData.labels],
      datasets: [
        { label: "Weapon",  data: [...chartData.weapon],  borderColor: "#ff2244", backgroundColor: "rgba(255,34,68,.12)",  tension: 0.4, fill: true, pointRadius: 3 },
        { label: "Fire",    data: [...chartData.fire],    borderColor: "#ff8800", backgroundColor: "rgba(255,136,0,.12)",  tension: 0.4, fill: true, pointRadius: 3 },
        { label: "Anomaly", data: [...chartData.robbery], borderColor: "#ffee00", backgroundColor: "rgba(255,238,0,.08)",  tension: 0.4, fill: true, pointRadius: 3 },
        { label: "No Mask", data: [...chartData.mask],    borderColor: "#00cc66", backgroundColor: "rgba(0,204,102,.08)",  tension: 0.4, fill: true, pointRadius: 3 },
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: true, animation: false,
      scales: {
        x: { ticks: { maxTicksLimit: 8, font: { family:"Share Tech Mono", size:10 } }, grid: { color:"rgba(15,48,80,.6)" } },
        y: { beginAtZero: true, ticks: { stepSize:1, font:{family:"Share Tech Mono",size:10} }, grid: { color:"rgba(15,48,80,.6)" } }
      },
      plugins: { legend: { labels: { color: "#c8e0f0", font: { family:"Share Tech Mono", size:11 } } } }
    }
  });
}

function refreshChart() {
  if (!alertChart) return;
  alertChart.data.labels           = [...chartData.labels];
  alertChart.data.datasets[0].data = [...chartData.weapon];
  alertChart.data.datasets[1].data = [...chartData.fire];
  alertChart.data.datasets[2].data = [...chartData.robbery];
  alertChart.data.datasets[3].data = [...chartData.mask];
  alertChart.update("none");
}

async function loadAlertLog() {
  const tbody = document.getElementById("log-tbody");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--dim);padding:20px">Loading…</td></tr>`;
  try {
    const data = await (await fetch("/api/alerts")).json();
    tbody.innerHTML = "";
    if (!data.length) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--dim);padding:30px">No alerts yet</td></tr>`;
      return;
    }
    data.forEach(entry => {
      const tr   = document.createElement("tr");
      const ts   = new Date(entry.timestamp).toLocaleString();
      const type = entry.type || "unknown";
      let imgCell = "—";
      if (entry.image) {
        const fname = entry.image.replace(/\\/g, "/").split("/").pop();
        imgCell = `<a href="/api/alerts/snapshot/${fname}" target="_blank" style="color:var(--accent);text-decoration:none">📷 View</a>`;
      }
      const d = entry.details || {};
      let reason = "";
      if (d.crowd_flag)  reason += "crowd ";
      if (d.motion_flag) reason += "motion ";
      if (d.heuristic)   reason += "heuristic ";
      if (d.count > 0)   reason += `${d.count} det.`;
      if (!reason)       reason = "triggered";
      tr.innerHTML = `
        <td style="color:var(--dim);font-size:.8rem">${ts}</td>
        <td><span class="type-badge ${type}">${type.toUpperCase()}</span></td>
        <td style="font-size:.82rem">${reason.trim()}</td>
        <td>${imgCell}</td>`;
      tbody.appendChild(tr);
    });
  } catch(e) {
    tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--red);padding:20px">Error: ${e.message}</td></tr>`;
  }
}

document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach(c => c.classList.remove("active"));
    btn.classList.add("active");
    const target = document.getElementById(btn.dataset.tab);
    if (target) target.classList.add("active");
    if (btn.dataset.tab === "log-tab")    loadAlertLog();
    if (btn.dataset.tab === "stats-tab")  initChart();
    if (btn.dataset.tab === "config-tab") loadSettings();
  });
});

const startBtn = document.getElementById("start-rec");
const stopBtn  = document.getElementById("stop-rec");
startBtn?.addEventListener("click", async () => {
  const data = await (await fetch("/api/recording/start", { method: "POST" })).json();
  if (data.recording) { recBadge?.classList.add("visible"); startBtn.disabled = true; stopBtn.disabled = false; }
});
stopBtn?.addEventListener("click", async () => {
  const data = await (await fetch("/api/recording/stop", { method: "POST" })).json();
  if (!data.recording) { recBadge?.classList.remove("visible"); startBtn.disabled = false; stopBtn.disabled = true; }
});

document.getElementById("snap-btn")?.addEventListener("click", async () => {
  const data = await (await fetch("/api/snapshot", { method: "POST" })).json();
  if (data.path) showToast("📷 Snapshot saved!");
});

function showToast(msg) {
  const t = document.createElement("div");
  t.style.cssText = "position:fixed;bottom:24px;right:24px;background:#0d1e30;border:1px solid #00ff88;color:#00ff88;padding:10px 18px;border-radius:6px;font-family:'Share Tech Mono',monospace;font-size:.78rem;z-index:9999;";
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 3000);
}

document.getElementById("reset-counts-btn")?.addEventListener("click", async () => {
  await fetch("/api/reset_counts", { method: "POST" });
  counts = { weapon: 0, fire: 0, robbery: 0, mask: 0 };
  renderCounts();
  showToast("✓ Counts reset");
});

document.querySelectorAll("input[type=range]").forEach(slider => {
  const valEl = document.getElementById(slider.id + "-val");
  const update = () => { if (valEl) valEl.textContent = parseFloat(slider.value).toFixed(2); };
  update();
  slider.addEventListener("input", update);
});

document.getElementById("save-settings")?.addEventListener("click", async () => {
  const payload = {
    weapon_conf:     parseFloat(document.getElementById("weapon-conf-slider")?.value  || 0.50),
    fire_conf:       parseFloat(document.getElementById("fire-conf-slider")?.value    || 0.40),
    robbery_conf:    parseFloat(document.getElementById("robbery-conf-slider")?.value || 0.50),
    mask_conf:       parseFloat(document.getElementById("mask-conf-slider")?.value    || 0.45),
    weapon_enabled:  document.getElementById("weapon-toggle")?.checked  ?? true,
    fire_enabled:    document.getElementById("fire-toggle")?.checked    ?? true,
    anomaly_enabled: document.getElementById("anomaly-toggle")?.checked ?? true,
    mask_enabled:    document.getElementById("mask-toggle")?.checked    ?? true,
    sms_enabled:     document.getElementById("sms-toggle")?.checked     ?? false,
    auto_record:     document.getElementById("record-toggle")?.checked  ?? true,
    alert_cooldown:  parseInt(document.getElementById("cooldown-slider")?.value || 30),
  };
  await fetch("/api/settings", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const msg = document.getElementById("save-msg");
  if (msg) { msg.classList.add("visible"); setTimeout(() => msg.classList.remove("visible"), 2500); }
});

async function loadSettings() {
  try {
    const data = await (await fetch("/api/settings")).json();
    const set    = (id, val) => { const el = document.getElementById(id); if (el) el.value = val; };
    const setChk = (id, val) => { const el = document.getElementById(id); if (el) el.checked = val; };
    const setVal = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = parseFloat(val).toFixed(2); };

    if (data.weapon_conf    !== undefined) { set("weapon-conf-slider",  data.weapon_conf);  setVal("weapon-conf-slider-val",  data.weapon_conf); }
    if (data.fire_conf      !== undefined) { set("fire-conf-slider",    data.fire_conf);    setVal("fire-conf-slider-val",    data.fire_conf); }
    if (data.robbery_conf   !== undefined) { set("robbery-conf-slider", data.robbery_conf); setVal("robbery-conf-slider-val", data.robbery_conf); }
    if (data.mask_conf      !== undefined) { set("mask-conf-slider",    data.mask_conf);    setVal("mask-conf-slider-val",    data.mask_conf); }
    if (data.alert_cooldown !== undefined) {
      set("cooldown-slider", data.alert_cooldown);
      const el = document.getElementById("cooldown-slider-val");
      if (el) el.textContent = data.alert_cooldown;
    }
    if (data.weapon_enabled  !== undefined) setChk("weapon-toggle",  data.weapon_enabled);
    if (data.fire_enabled    !== undefined) setChk("fire-toggle",     data.fire_enabled);
    if (data.anomaly_enabled !== undefined) setChk("anomaly-toggle",  data.anomaly_enabled);
    if (data.mask_enabled    !== undefined) setChk("mask-toggle",     data.mask_enabled);
    if (data.sms_enabled     !== undefined) setChk("sms-toggle",      data.sms_enabled);
    if (data.auto_record     !== undefined) setChk("record-toggle",   data.auto_record);
    if (data.detection_mode  !== undefined) applyModeUI(data.detection_mode, false);
  } catch(e) {}
}

setInterval(pollStatus, 2000);
pollStatus();

(async () => {
  try {
    const data = await (await fetch("/api/mode")).json();
    if (data.mode) applyModeUI(data.mode, false);
  } catch(e) {}
})();
