// Cosmix Frontend — zero-build responsive Studio SPA:
// - Interactive dual-thumb trim slider (Video/Audio/GIF) + Frame scrub slider
// - Multi-clip trim queue with parallel processing, inline playback & selective merge
// - Parallel /api/parse + /api/inspect for faster loading
// - Share Cosmix modal (Copy Link + Native Share + Social Media)

const $ = (id) => document.getElementById(id);

const state = {
  media: null,
  parsed: null,
  mode: "video",
  pollTimer: null,
  parseTimer: null,
  activeJobId: null,
  lastJobPayload: null,
  view: "landing",
  clips: [],       // { id, jobId, index, mode, startStr, endStr, status, stageLabel, percent, result, error, selected }
  playingClipId: null,
  dragClipId: null,
  clipSeq: 0,
  clipPoller: null,
  ytPlayer: null,
  ytTicker: null,
  ytReady: false,
  ytApiPromise: null,
};

// ---------------------------------------------------------------------------
// Platform Brand SVG Logos
// ---------------------------------------------------------------------------

const PLATFORM_LOGOS = {
  "YouTube": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="4.5" width="21" height="15" rx="4.5" fill="#FF0000"/><polygon points="10,8.8 16,12 10,15.2" fill="#FFFFFF"/></svg>`,
  "YouTube Music": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10.5" fill="#FF0000"/><circle cx="12" cy="12" r="6" fill="none" stroke="#FFFFFF" stroke-width="1.6"/><polygon points="10.3,9 15.2,12 10.3,15" fill="#FFFFFF"/></svg>`,
  "Instagram": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="igGrad" x1="0" y1="1" x2="1" y2="0"><stop offset="0%" stop-color="#FEDA75"/><stop offset="35%" stop-color="#FA7E1E"/><stop offset="65%" stop-color="#D62976"/><stop offset="100%" stop-color="#4F5BD5"/></linearGradient></defs><rect x="2" y="2" width="20" height="20" rx="6" fill="url(#igGrad)"/><circle cx="12" cy="12" r="4.4" fill="none" stroke="#FFFFFF" stroke-width="2"/><circle cx="17.2" cy="6.8" r="1.2" fill="#FFFFFF"/></svg>`,
  "X (Twitter)": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="1.5" width="21" height="21" rx="5" fill="#111827"/><path d="M17.2 6h2.2l-4.8 5.5 5.6 6.5h-4.4l-3.4-4.1L8.5 18H6.3l5.1-5.8L6 6h4.5l3.1 3.7L17.2 6Zm-.8 10.7h1.2L9.8 7.2H8.5l7.9 9.5Z" fill="#FFFFFF"/></svg>`,
  "TikTok": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="1.5" width="21" height="21" rx="5" fill="#0F172A"/><path d="M14.3 5.2v8.4a2.7 2.7 0 1 1-1.9-2.6V8.6a5.1 5.1 0 1 0 4.3 5v-4a6 6 0 0 0 2.7.7V8.1a3.4 3.4 0 0 1-2.7-2.9h-2.4Z" fill="#25F4EE"/><path d="M13.6 5.9v8.4a2.7 2.7 0 1 1-1.9-2.6V9.3a5.1 5.1 0 1 0 4.3 5v-4a6 6 0 0 0 2.7.7V8.8a3.4 3.4 0 0 1-2.7-2.9h-2.4Z" fill="#FFFFFF" opacity="0.9"/></svg>`,
  "Reddit": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10.5" fill="#FF4500"/><circle cx="12" cy="13.2" r="5.2" fill="#FFFFFF"/><circle cx="10.1" cy="12.7" r="1" fill="#FF4500"/><circle cx="13.9" cy="12.7" r="1" fill="#FF4500"/><path d="M9.8 15.1c1.2.9 3.2.9 4.4 0" fill="none" stroke="#FF4500" stroke-width="1.3" stroke-linecap="round"/><path d="M12 8l1.2-2.6 2.8.7" fill="none" stroke="#FFFFFF" stroke-width="1.4" stroke-linecap="round"/><circle cx="16.4" cy="6.2" r="1.2" fill="#FFFFFF"/></svg>`,
  "Facebook": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10.5" fill="#1877F2"/><path d="M13.5 19v-6.2h2.1l.3-2.4h-2.4V8.8c0-.7.2-1.2 1.2-1.2h1.3V5.4c-.2 0-1-.1-1.9-.1-1.9 0-3.2 1.2-3.2 3.3v1.8H8.8v2.4h2.1V19h2.6Z" fill="#FFFFFF"/></svg>`,
  "Vimeo": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="1.5" width="21" height="21" rx="5" fill="#1AB7EA"/><path d="M18.6 8.3c-.1 1.7-1.3 4-3.6 7-2.4 3.1-4.5 4.7-6.2 4.7-1.1 0-2-1-2.7-3L4.7 11.4c-.5-2-1.1-3-1.8-3-.1 0-.6.3-1.4.8L.7 8.1c.9-.8 1.8-1.6 2.7-2.4 1.2-1 2.1-1.6 2.7-1.6 1.4-.1 2.3.8 2.6 2.8.3 2.2.6 3.5.7 4 .4 1.8.9 2.7 1.4 2.7.4 0 1-.6 1.8-1.9.8-1.3 1.3-2.2 1.3-2.9.1-1.1-.3-1.6-1.3-1.6-.5 0-.9.1-1.4.3.9-3 2.7-4.5 5.3-4.4 1.9.1 2.8 1.3 2.7 3.7Z" transform="translate(2.5 2) scale(0.8)" fill="#FFFFFF"/></svg>`,
  "Twitch": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M4.2 2 2.5 5.6V19h4.6v3l3.1-3h3.2l6.1-6.1V2H4.2Zm13.4 9.9-2.7 2.7h-3.8l-2.4 2.4v-2.4H5.4V4h12.2v7.9Z" fill="#9146FF"/><rect x="13.2" y="6.8" width="1.8" height="4.8" fill="#FFFFFF"/><rect x="9.3" y="6.8" width="1.8" height="4.8" fill="#FFFFFF"/></svg>`,
  "SoundCloud": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="1.5" width="21" height="21" rx="5" fill="#FF5500"/><path d="M6 15.5v-3.2M8 15.5v-4.5M10 15.5v-4.2M12 15.5v-6" stroke="#FFFFFF" stroke-width="1.4" stroke-linecap="round"/><path d="M13.5 15.5h4.3a2.2 2.2 0 0 0 .2-4.4 3.4 3.4 0 0 0-4.5-2.6v7Z" fill="#FFFFFF"/></svg>`,
  "Pinterest": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10.5" fill="#E60023"/><path d="M12.2 6.2c-3.4 0-5.1 2.4-5.1 4.5 0 1.2.5 2.3 1.5 2.7.2.1.3 0 .3-.2l.3-1.1c0-.1 0-.2-.1-.3-.3-.3-.5-.8-.5-1.4 0-1.8 1.3-3.4 3.5-3.4 1.9 0 3 1.2 3 2.8 0 2.1-.9 3.8-2.3 3.8-.8 0-1.3-.6-1.1-1.4.2-.9.6-1.9.6-2.5 0-.6-.3-1.1-.9-1.1-.8 0-1.4.8-1.4 1.8 0 .7.2 1.1.2 1.1l-.9 3.8c-.2 1-.1 2.3 0 2.6 0 .1.1.1.2 0 .1-.1 1-1.3 1.3-2.5l.5-1.9c.3.5 1 .9 1.8.9 2.4 0 4-2.2 4-5.1 0-2.2-1.9-4.3-4.9-4.3Z" fill="#FFFFFF"/></svg>`,
  "Dailymotion": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="1.5" width="21" height="21" rx="5" fill="#0066DC"/><text x="12" y="16.5" text-anchor="middle" font-family="Inter,sans-serif" font-weight="800" font-size="13" fill="#FFFFFF">d</text></svg>`,
  "Bilibili": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="6" width="19" height="13.5" rx="3.5" fill="#00A1D6"/><path d="M8 3.5l2.5 2.5M16 3.5l-2.5 2.5" stroke="#00A1D6" stroke-width="1.8" stroke-linecap="round"/><circle cx="8.8" cy="12.5" r="1.4" fill="#FFFFFF"/><circle cx="15.2" cy="12.5" r="1.4" fill="#FFFFFF"/></svg>`,
  "Snapchat": `<svg class="platform-svg" viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#FFFC00"/><path d="M12 5.4c2.4 0 3.7 1.9 3.7 4.2 0 .5 0 .9-.1 1.3.4.1.9.1 1.2.4.2.2.1.6-.2.8-.4.2-.9.3-1.1.7.3.8 1.1 1.7 2.2 2 .3.1.4.4.2.7-.3.4-1.2.6-1.9.7-.1.1-.2.5-.4.6-.3.2-.8 0-1.4 0-.7 0-1.2.6-2.2.6s-1.5-.6-2.2-.6c-.6 0-1.1.2-1.4 0-.2-.1-.3-.5-.4-.6-.7-.1-1.6-.3-1.9-.7-.2-.3-.1-.6.2-.7 1.1-.3 1.9-1.2 2.2-2-.2-.4-.7-.5-1.1-.7-.3-.2-.4-.6-.2-.8.3-.3.8-.3 1.2-.4-.1-.4-.1-.8-.1-1.3 0-2.3 1.3-4.2 3.7-4.2Z" fill="#FFFFFF" stroke="#111111" stroke-width="1.15"/></svg>`,
  "Web": `<svg class="platform-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19M12 2.5a14 14 0 0 1 0 19M12 2.5a14 14 0 0 0 0 19"/></svg>`,
};

function getPlatformSvg(platform) {
  return PLATFORM_LOGOS[platform] || PLATFORM_LOGOS.Web;
}

function makePlatformBadge(platform, contentType = "", variant = "accent") {
  const span = document.createElement("span");
  span.className = `badge badge-${variant}`;
  span.insertAdjacentHTML("beforeend", getPlatformSvg(platform));
  const label = document.createElement("span");
  label.textContent = contentType ? `${platform} · ${contentType}` : platform;
  span.appendChild(label);
  return span;
}

function populateSupportedStrip() {
  const wrap = $("supported-icons");
  if (!wrap) return;
  const featured = ["YouTube", "Instagram", "X (Twitter)", "TikTok", "Reddit", "Snapchat", "Vimeo", "Twitch", "SoundCloud"];
  clearEl(wrap);
  for (const name of featured) {
    const pill = document.createElement("span");
    pill.className = "platform-pill";
    pill.insertAdjacentHTML("beforeend", getPlatformSvg(name));
    const txt = document.createElement("span");
    txt.textContent = name === "X (Twitter)" ? "X" : name;
    pill.appendChild(txt);
    wrap.appendChild(pill);
  }
  const more = document.createElement("span");
  more.className = "platform-pill";
  more.textContent = "+1,750 sites";
  wrap.appendChild(more);
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function syncDeviceAttr() {
  document.documentElement.dataset.device = window.matchMedia("(max-width: 640px)").matches ? "mobile" : "desktop";
}

function setSceneState(next) {
  window.CosmixScene?.setState?.(next);
}

function formatTime(sec) {
  if (sec === null || sec === undefined || Number.isNaN(Number(sec))) return "—";
  const total = Math.max(0, Math.round(Number(sec)));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function parseTimeInput(raw) {
  const text = String(raw ?? "").trim();
  if (!text) return null;
  const parts = text.split(":");
  if (parts.length > 3) return NaN;
  const nums = parts.map((p) => Number(p));
  if (nums.some((n) => !Number.isFinite(n) || n < 0)) return NaN;
  if (nums.length === 1) return nums[0];
  if (nums.length === 2) return nums[0] * 60 + nums[1];
  return nums[0] * 3600 + nums[1] * 60 + nums[2];
}

function formatSpeed(bytesPerSec) {
  if (!bytesPerSec || bytesPerSec <= 0) return "";
  const mb = bytesPerSec / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(1)} MB/s`;
  return `${Math.round(bytesPerSec / 1024)} KB/s`;
}

function formatEta(seconds) {
  if (seconds === null || seconds === undefined || seconds < 0) return "";
  if (seconds < 60) return `ETA ${seconds}s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `ETA ${m}m ${String(s).padStart(2, "0")}s`;
}

function makeBadge(text, variant = "neutral", mono = false) {
  const span = document.createElement("span");
  span.className = `badge badge-${variant}${mono ? " mono" : ""}`;
  span.textContent = text;
  return span;
}

function clearEl(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
}

async function apiPost(path, body) {
  const resp = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const err = new Error(data.error || `Request failed (${resp.status}).`);
    err.code = data.code || "UNKNOWN";
    err.retryable = Boolean(data.retryable);
    throw err;
  }
  return data;
}

function stopPolling() {
  if (state.pollTimer !== null) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

function stopClipPolling() {
  if (state.clipPoller !== null) {
    clearInterval(state.clipPoller);
    state.clipPoller = null;
  }
}

// ---------------------------------------------------------------------------
// View Switching & Reset
// ---------------------------------------------------------------------------

function showLandingView({ focusInput = true, preserveInput = false, fromPopstate = false } = {}) {
  stopPolling();
  stopClipPolling();
  closeClipStage();
  destroyYtPreview();
  state.view = "landing";
  state.media = null;
  state.activeJobId = null;
  state.lastJobPayload = null;
  state.clips = [];

  $("workspace-view").classList.add("hidden");
  $("landing-view").classList.remove("hidden");
  $("ws-loading").classList.add("hidden");
  $("workspace-grid").classList.add("hidden");
  $("clips-card").classList.add("hidden");
  $("job-card").classList.add("hidden");

  if (!preserveInput) {
    $("url-input").value = "";
    $("ws-url-input").value = "";
    $("clear-input-btn").classList.add("hidden");
    state.parsed = null;
    clearEl($("parse-badges"));
    clearEl($("ws-parse-badges"));
    $("parse-error").classList.add("hidden");
    $("ws-parse-error").classList.add("hidden");
  }

  // Keep browser history synchronized so Back always returns cleanly to Home
  if (!fromPopstate && window.history.state?.view === "workspace") {
    window.history.replaceState({ view: "landing" }, "", window.location.pathname);
  }

  setSceneState("idle");
  window.scrollTo({ top: 0, behavior: "smooth" });
  if (focusInput) $("url-input").focus({ preventScroll: true });
}

function showWorkspaceLoading() {
  stopPolling();
  stopClipPolling();
  closeClipStage();
  destroyYtPreview();
  const enteringFromLanding = state.view !== "workspace";
  state.view = "workspace";
  state.media = null;
  state.activeJobId = null;
  state.lastJobPayload = null;
  state.clips = [];

  // Push history state when entering workspace so browser/mobile Back returns to Home
  if (enteringFromLanding) {
    window.history.pushState({ view: "workspace" }, "", "#workspace");
  }

  $("landing-view").classList.add("hidden");
  $("workspace-view").classList.remove("hidden");
  $("ws-loading").classList.remove("hidden");
  $("workspace-grid").classList.add("hidden");
  $("clips-card").classList.add("hidden");
  $("job-card").classList.add("hidden");
  $("ws-parse-error").classList.add("hidden");
  window.scrollTo({ top: 0, behavior: "instant" });
  setSceneState("inspecting");
}

// ---------------------------------------------------------------------------
// 3-Way Theme (System / Light / Dark) & Health & Share Modal
// ---------------------------------------------------------------------------

function resolveTheme(choice) {
  if (choice === "light" || choice === "dark") return choice;
  return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches ? "dark" : "light";
}

function applyTheme(choice) {
  const effective = resolveTheme(choice);
  document.documentElement.dataset.theme = effective;
  document.documentElement.dataset.themeChoice = choice;
  window.CosmixScene?.setTheme?.(effective);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", effective === "dark" ? "#07080d" : "#f9f6f2");
  document.querySelectorAll(".theme-opt").forEach((btn) => {
    const active = btn.dataset.themeChoice === choice;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
}

function initTheme() {
  const saved = localStorage.getItem("cosmix_theme");
  const initial = saved === "light" || saved === "dark" || saved === "system" ? saved : "system";
  applyTheme(initial);

  document.querySelectorAll(".theme-opt").forEach((btn) => {
    btn.addEventListener("click", () => {
      const choice = btn.dataset.themeChoice;
      localStorage.setItem("cosmix_theme", choice);
      applyTheme(choice);
    });
  });

  const mql = window.matchMedia?.("(prefers-color-scheme: dark)");
  mql?.addEventListener?.("change", () => {
    if ((localStorage.getItem("cosmix_theme") || "system") === "system") {
      applyTheme("system");
    }
  });
}

async function checkHealth() {
  const dot = $("health-dot");
  const text = $("health-text");
  const pill = $("health-pill");
  try {
    const resp = await fetch("/api/health");
    if (!resp.ok) throw new Error("health failed");
    const data = await resp.json();
    if (data.ok) {
      dot.className = "health-dot ok";
      text.textContent = data.active_jobs > 0 ? `${data.active_jobs} active` : "Engine ready";
      const cookiesLabel = data.cookies_configured ? "Cookies: OK" : "Cookies: off";
      pill.title = `yt-dlp ${data.yt_dlp_version || "?"} · FFmpeg ${data.ffmpeg_available ? "OK" : "missing"} · Deno ${data.deno_available ? "OK" : "missing"} · ${cookiesLabel}`;
    } else {
      dot.className = "health-dot warn";
      text.textContent = "Degraded";
      pill.title = "Check FFmpeg / yt-dlp installation.";
    }
  } catch {
    dot.className = "health-dot err";
    text.textContent = "Offline";
    pill.title = "Cannot reach Cosmix backend.";
  }
}

function initShareModal() {
  const shareUrl = () => window.location.origin;
  const shareText = "Check out Cosmix — download, trim, merge clips, extract audio, make GIFs & grab subtitles from any public link!";
  const modal = $("share-modal");

  const targets = [
    {
      name: "WhatsApp",
      href: () => `https://wa.me/?text=${encodeURIComponent(`${shareText} ${shareUrl()}`)}`,
      svg: `<svg viewBox="0 0 24 24" fill="#25D366"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5.1-1.3A10 10 0 1 0 12 2Zm5.6 14.1c-.2.7-1.4 1.3-2 1.3-.5 0-1.1.2-3.6-.9-3-1.2-4.9-4.2-5-4.4-.2-.2-1.2-1.6-1.2-3.1s.8-2.2 1-2.5c.3-.3.6-.3.8-.3h.6c.2 0 .4 0 .6.5.2.6.8 2 .9 2.1.1.2.1.4 0 .6-.2.2-.2.4-.4.6-.2.2-.4.4-.5.6-.2.2-.4.4-.2.7.2.4 1 1.6 2.1 2.5 1.4 1.2 2.6 1.6 3 1.8.3.1.6.1.8-.1.2-.2.9-1 1.1-1.4.2-.3.5-.3.8-.2.3.1 2 .9 2.3 1.1.3.2.6.3.6.4.1.2.1.9-.2 1.6Z"/></svg>`,
    },
    {
      name: "X (Twitter)",
      href: () => `https://twitter.com/intent/tweet?text=${encodeURIComponent(shareText)}&url=${encodeURIComponent(shareUrl())}`,
      svg: `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M18.2 3h3l-6.6 7.5L22.3 21h-6l-4.7-6.2L6.2 21h-3l7-8L2.7 3h6.2l4.2 5.6L18.2 3Zm-1 16.2h1.7L7.9 4.7H6.1l11.1 14.5Z"/></svg>`,
    },
    {
      name: "Telegram",
      href: () => `https://t.me/share/url?url=${encodeURIComponent(shareUrl())}&text=${encodeURIComponent(shareText)}`,
      svg: `<svg viewBox="0 0 24 24" fill="#26A5E4"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Zm4.9 6.8-1.7 8c-.1.6-.5.7-.9.4l-2.6-1.9-1.2 1.2c-.1.1-.3.3-.5.3l.2-2.7 4.9-4.4c.2-.2 0-.3-.3-.1l-6 3.8-2.6-.8c-.6-.2-.6-.6.1-.8l10.2-3.9c.5-.2.9.1.7.8Z"/></svg>`,
    },
    {
      name: "Reddit",
      href: () => `https://www.reddit.com/submit?url=${encodeURIComponent(shareUrl())}&title=${encodeURIComponent("Cosmix — Universal Media Studio")}`,
      svg: `<svg viewBox="0 0 24 24" fill="#FF4500"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="13.2" r="5" fill="#fff"/><circle cx="10.2" cy="12.7" r="1" fill="#FF4500"/><circle cx="13.8" cy="12.7" r="1" fill="#FF4500"/><path d="M9.8 15c1.2.9 3.2.9 4.4 0" fill="none" stroke="#FF4500" stroke-width="1.3" stroke-linecap="round"/></svg>`,
    },
    {
      name: "LinkedIn",
      href: () => `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(shareUrl())}`,
      svg: `<svg viewBox="0 0 24 24" fill="#0A66C2"><rect x="2" y="2" width="20" height="20" rx="4"/><path d="M8 10v7M8 7v.5M12 17v-4c0-1.7 1.1-3 2.5-3s2.5 1.3 2.5 3v4" stroke="#fff" stroke-width="1.9" stroke-linecap="round"/></svg>`,
    },
    {
      name: "Email",
      href: () => `mailto:?subject=${encodeURIComponent("Cosmix — Universal Media Studio")}&body=${encodeURIComponent(`${shareText}\n\n${shareUrl()}`)}`,
      svg: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><polyline points="3 7 12 13 21 7"/></svg>`,
    },
  ];

  const grid = $("share-grid");
  clearEl(grid);
  for (const t of targets) {
    const a = document.createElement("a");
    a.className = "share-tile";
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.dataset.shareName = t.name;
    a.insertAdjacentHTML("beforeend", t.svg);
    const s = document.createElement("span");
    s.textContent = t.name;
    a.appendChild(s);
    grid.appendChild(a);
  }

  function openShare() {
    $("share-url-input").value = shareUrl();
    grid.querySelectorAll("a.share-tile").forEach((a, i) => { a.href = targets[i].href(); });
    $("native-share-btn").classList.toggle("hidden", typeof navigator.share !== "function");
    modal.classList.remove("hidden");
  }
  function closeShare() {
    modal.classList.add("hidden");
  }

  $("share-btn").addEventListener("click", openShare);
  $("share-close-btn").addEventListener("click", closeShare);
  modal.addEventListener("click", (ev) => {
    if (ev.target === modal) closeShare();
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !modal.classList.contains("hidden")) closeShare();
  });

  $("share-copy-btn").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(shareUrl());
    } catch {
      $("share-url-input").select();
      document.execCommand("copy");
    }
    const btn = $("share-copy-btn");
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = "Copy link"; }, 1800);
  });

  $("native-share-btn").addEventListener("click", async () => {
    try {
      await navigator.share({ title: "Cosmix — Universal Media Studio", text: shareText, url: shareUrl() });
    } catch { /* cancelled */ }
  });
}

// ---------------------------------------------------------------------------
// Stage 1: Smart Paste / Instant Parse
// ---------------------------------------------------------------------------

function renderParseBadges(parsed, targetId = "parse-badges", errorId = "parse-error") {
  const container = $(targetId);
  clearEl(container);
  $(errorId).classList.add("hidden");
  if (!parsed) return;

  container.appendChild(makePlatformBadge(parsed.platform, parsed.content_type, "accent"));
  if (parsed.start_time !== null && parsed.start_time !== undefined) {
    container.appendChild(makeBadge(`Starts at ${formatTime(parsed.start_time)}`, "neutral", true));
  }
  if (parsed.has_playlist) {
    container.appendChild(makeBadge("Playlist · single video", "warning"));
  }
}

async function runParse(raw, badgesId = "parse-badges", errorId = "parse-error") {
  const trimmed = raw.trim();
  $("clear-input-btn").classList.toggle("hidden", !trimmed);
  if (!trimmed) {
    state.parsed = null;
    renderParseBadges(null, badgesId, errorId);
    return null;
  }
  try {
    const parsed = await apiPost("/api/parse", { url: trimmed });
    state.parsed = parsed;
    renderParseBadges(parsed, badgesId, errorId);
    return parsed;
  } catch (err) {
    state.parsed = null;
    clearEl($(badgesId));
    const el = $(errorId);
    el.textContent = err.message;
    el.classList.remove("hidden");
    return null;
  }
}

// ---------------------------------------------------------------------------
// Optional Zero-Bandwidth YouTube IFrame Preview Picker
// ---------------------------------------------------------------------------

function isYoutubeEmbeddable(media) {
  return Boolean(
    media
    && (media.platform === "YouTube" || media.platform === "YouTube Music")
    && /^[A-Za-z0-9_-]{11}$/.test(media.id || "")
  );
}

function loadYtIframeApi() {
  if (window.YT?.Player) return Promise.resolve(window.YT);
  if (state.ytApiPromise) return state.ytApiPromise;
  state.ytApiPromise = new Promise((resolve, reject) => {
    const prev = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      if (typeof prev === "function") prev();
      resolve(window.YT);
    };
    const tag = document.createElement("script");
    tag.src = "https://www.youtube.com/iframe_api";
    tag.async = true;
    tag.onerror = () => {
      state.ytApiPromise = null;
      reject(new Error("YouTube player API could not load."));
    };
    document.head.appendChild(tag);
  });
  return state.ytApiPromise;
}

function destroyYtPreview() {
  if (state.ytTicker !== null) {
    clearInterval(state.ytTicker);
    state.ytTicker = null;
  }
  if (state.ytPlayer?.destroy) {
    try { state.ytPlayer.destroy(); } catch { /* ignore */ }
  }
  state.ytPlayer = null;
  state.ytReady = false;
  const mount = $("yt-player-mount");
  if (mount) {
    const parent = mount.parentNode;
    if (parent) {
      const fresh = document.createElement("div");
      fresh.id = "yt-player-mount";
      clearEl(parent);
      parent.appendChild(fresh);
    }
  }
  $("yt-player-panel")?.classList.add("hidden");
  $("yt-embed-note")?.classList.add("hidden");
  const lbl = $("yt-preview-toggle-label");
  if (lbl) lbl.textContent = "Preview video to pick timestamps";
}

function syncYtPreviewVisibility() {
  const showBox = isYoutubeEmbeddable(state.media) && (state.mode === "video" || state.mode === "audio" || state.mode === "gif" || state.mode === "frame");
  $("yt-preview-box").classList.toggle("hidden", !showBox);
  const isFrame = state.mode === "frame";
  $("yt-set-start").classList.toggle("hidden", isFrame);
  $("yt-set-end").classList.toggle("hidden", isFrame);
  $("yt-jump-start").classList.toggle("hidden", isFrame);
  $("yt-set-frame").classList.toggle("hidden", !isFrame);
}

function seekYtPreview(seconds) {
  if (state.ytReady && state.ytPlayer?.seekTo && Number.isFinite(seconds)) {
    try { state.ytPlayer.seekTo(Math.max(0, seconds), true); } catch { /* ignore */ }
  }
}

async function toggleYtPreview() {
  const panel = $("yt-player-panel");
  const lbl = $("yt-preview-toggle-label");
  if (!panel.classList.contains("hidden")) {
    panel.classList.add("hidden");
    lbl.textContent = "Preview video to pick timestamps";
    if (state.ytPlayer?.pauseVideo) {
      try { state.ytPlayer.pauseVideo(); } catch { /* ignore */ }
    }
    return;
  }
  if (!isYoutubeEmbeddable(state.media)) return;
  panel.classList.remove("hidden");
  lbl.textContent = "Hide video preview";
  $("yt-embed-note").classList.add("hidden");

  if (state.ytPlayer) return;
  try {
    const YT = await loadYtIframeApi();
    state.ytPlayer = new YT.Player("yt-player-mount", {
      videoId: state.media.id,
      playerVars: { rel: 0, modestbranding: 1, playsinline: 1 },
      events: {
        onReady: () => {
          state.ytReady = true;
          if (state.ytTicker !== null) clearInterval(state.ytTicker);
          state.ytTicker = setInterval(() => {
            if (!state.ytReady || !state.ytPlayer?.getCurrentTime) return;
            try {
              const t = state.ytPlayer.getCurrentTime() || 0;
              $("yt-current-time").textContent = formatTime(t);
            } catch { /* ignore */ }
          }, 250);
        },
        onError: () => {
          $("yt-embed-note").classList.remove("hidden");
        },
      },
    });
  } catch {
    $("yt-embed-note").classList.remove("hidden");
  }
}

function markYtTime(target) {
  if (!state.ytReady || !state.ytPlayer?.getCurrentTime) return;
  const now = Math.max(0, state.ytPlayer.getCurrentTime() || 0);
  const formatted = formatTime(now);
  if (target === "frame") {
    $("frame-timestamp").value = formatted;
    syncSliderVisuals();
    return;
  }
  if (state.mode === "video" || state.mode === "audio") {
    $("trim-enabled").checked = true;
    syncTrimmerVisibility();
  } else if (state.mode === "gif") {
    $("gif-full-mode").checked = false;
    syncTrimmerVisibility();
  }
  if (target === "start") {
    $("trim-start").value = formatted;
    const endVal = parseTimeInput($("trim-end").value);
    if (!Number.isFinite(endVal) || endVal <= now) {
      const dur = state.media?.duration || now + 10;
      $("trim-end").value = formatTime(Math.min(dur, now + 8));
    }
  } else if (target === "end") {
    $("trim-end").value = formatted;
  }
  validateTrim();
}

// ---------------------------------------------------------------------------
// Interactive Dual-Thumb Range Slider & Frame Slider
// ---------------------------------------------------------------------------

function configureSliders(duration) {
  const hasDur = Number.isFinite(duration) && duration > 0;
  $("dual-slider-wrap").classList.toggle("hidden", !hasDur);
  $("frame-slider-wrap").classList.toggle("hidden", !hasDur);
  if (!hasDur) return;

  const step = duration > 1200 ? 1 : 0.5;
  const sSlider = $("trim-slider-start");
  const eSlider = $("trim-slider-end");
  const fSlider = $("frame-slider");

  for (const el of [sSlider, eSlider, fSlider]) {
    el.min = "0";
    el.max = String(Math.max(1, duration));
    el.step = String(step);
  }
  $("slider-max-label").textContent = formatTime(duration);
  syncSliderVisuals();
}

function syncSliderVisuals() {
  const dur = state.media?.duration;
  if (!Number.isFinite(dur) || dur <= 0) return;

  const sVal = parseTimeInput($("trim-start").value);
  const eVal = parseTimeInput($("trim-end").value);
  const s = Number.isFinite(sVal) ? Math.max(0, Math.min(dur, sVal)) : 0;
  const e = Number.isFinite(eVal) ? Math.max(0, Math.min(dur, eVal)) : dur;

  $("trim-slider-start").value = String(s);
  $("trim-slider-end").value = String(e);

  const leftPct = (Math.min(s, e) / dur) * 100;
  const widthPct = (Math.abs(e - s) / dur) * 100;
  const fill = $("range-fill");
  fill.style.left = `${leftPct}%`;
  fill.style.width = `${Math.max(1, widthPct)}%`;

  $("slider-range-label").textContent = `${formatTime(s)} → ${formatTime(e)}`;
  const len = Math.max(0, e - s);
  const pill = $("slider-dur-pill");
  pill.textContent = `${len % 1 === 0 ? len.toFixed(0) : len.toFixed(1)}s selected`;
  if (state.mode === "gif" && len > 20) {
    pill.className = "badge badge-danger mono";
  } else {
    pill.className = "badge badge-accent mono";
  }

  const fVal = parseTimeInput($("frame-timestamp").value);
  const f = Number.isFinite(fVal) ? Math.max(0, Math.min(dur, fVal)) : 0;
  $("frame-slider").value = String(f);
  $("frame-slider-readout").textContent = formatTime(f);
}

// ---------------------------------------------------------------------------
// Stage 2: Inspect Media & Populate Workspace
// ---------------------------------------------------------------------------

function setInspectLoading(loading) {
  for (const id of ["inspect-btn", "ws-go-btn"]) {
    const btn = $(id);
    if (!btn) continue;
    btn.disabled = loading;
    btn.querySelector(".btn-label").textContent = loading ? "Loading" : (id === "inspect-btn" ? "Download" : "Load");
    btn.querySelector(".spinner").classList.toggle("hidden", !loading);
  }
}

function populateQualities(media) {
  const vidSel = $("video-quality");
  const frameSel = $("frame-quality");
  clearEl(vidSel);
  clearEl(frameSel);

  const qualities = media.qualities || [];
  if (qualities.length === 0) {
    const opt = document.createElement("option");
    opt.value = "720";
    opt.textContent = media.is_gif ? "GIF source (use GIF tab)" : "No video streams (use Audio tab)";
    vidSel.appendChild(opt);
    const fopt = document.createElement("option");
    fopt.value = "720";
    fopt.textContent = "Best available";
    frameSel.appendChild(fopt);
    return;
  }

  for (const q of qualities) {
    const opt = document.createElement("option");
    opt.value = String(q.height);
    const sizePart = q.estimated_size_mb ? ` · ~${q.estimated_size_mb} MB` : "";
    const codecPart = q.has_h264 ? " · H.264" : "";
    opt.textContent = `${q.label}${sizePart}${codecPart}`;
    if (q.height === 1080) opt.selected = true;
    vidSel.appendChild(opt);

    const fopt = document.createElement("option");
    fopt.value = String(q.height);
    fopt.textContent = q.label;
    if (q.height === 1080) fopt.selected = true;
    frameSel.appendChild(fopt);
  }
}

function populateSubtitles(media) {
  const manual = media.subtitles || [];
  const auto = media.auto_subtitles || [];
  const hasAny = manual.length > 0 || auto.length > 0;
  const tab = $("tab-subtitles");
  const sel = $("sub-lang");
  clearEl(sel);

  tab.disabled = !hasAny;
  $("subtitles-fields").classList.toggle("hidden", !hasAny);
  $("subtitles-empty").classList.toggle("hidden", hasAny);

  if (!hasAny) {
    if (state.mode === "subtitles") switchMode("video");
    return;
  }

  if (manual.length > 0) {
    const grp = document.createElement("optgroup");
    grp.label = "Manual subtitles";
    for (const lang of manual) {
      const opt = document.createElement("option");
      opt.value = lang;
      opt.textContent = lang;
      grp.appendChild(opt);
    }
    sel.appendChild(grp);
  }

  if (auto.length > 0) {
    const grp = document.createElement("optgroup");
    grp.label = "Auto-generated";
    for (const lang of auto) {
      const opt = document.createElement("option");
      opt.value = lang;
      opt.textContent = `${lang} (auto)`;
      grp.appendChild(opt);
    }
    sel.appendChild(grp);
  }

  const preferred = [...sel.options].find((o) => o.value === "en" || o.value.startsWith("en-"));
  if (preferred) preferred.selected = true;
}

function populateChapters(media) {
  const box = $("chapters-box");
  const list = $("chapters-list");
  clearEl(list);
  const chapters = media.chapters || [];
  if (chapters.length === 0) {
    box.classList.add("hidden");
    return;
  }

  box.classList.remove("hidden");
  for (const ch of chapters) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chapter-chip";
    const timeSpan = document.createElement("span");
    timeSpan.className = "mono";
    timeSpan.textContent = formatTime(ch.start_time);
    const titleSpan = document.createElement("span");
    titleSpan.className = "chapter-title";
    titleSpan.textContent = ch.title;
    btn.appendChild(timeSpan);
    btn.appendChild(titleSpan);
    btn.addEventListener("click", () => applyChapter(ch));
    list.appendChild(btn);
  }
}

function applyChapter(ch) {
  const startStr = formatTime(ch.start_time);
  const endVal = state.mode === "gif" ? Math.min(ch.end_time, ch.start_time + 20) : ch.end_time;
  const endStr = formatTime(endVal);

  if (state.mode === "frame") {
    $("frame-timestamp").value = startStr;
    syncSliderVisuals();
    return;
  }
  if (state.mode === "video" || state.mode === "audio") {
    $("trim-enabled").checked = true;
    syncTrimmerVisibility();
  }
  $("trim-start").value = startStr;
  $("trim-end").value = endStr;
  validateTrim();
}

function renderMedia(media) {
  state.media = media;

  $("ws-url-input").value = "";
  $("url-input").value = "";
  $("clear-input-btn").classList.add("hidden");
  clearEl($("ws-parse-badges"));
  $("ws-parse-error").classList.add("hidden");

  const thumb = $("preview-thumb");
  if (media.thumbnail) {
    thumb.src = media.thumbnail;
    thumb.alt = media.title || "Media thumbnail";
    $("save-thumb-btn").classList.remove("hidden");
  } else {
    thumb.removeAttribute("src");
    $("save-thumb-btn").classList.add("hidden");
  }

  const pills = $("meta-pills");
  clearEl(pills);
  pills.appendChild(makePlatformBadge(media.platform, media.content_type, "accent"));
  if (media.is_live) pills.appendChild(makeBadge("LIVE", "danger"));

  $("preview-title").textContent = media.title || "Untitled Media";
  $("preview-uploader").textContent = media.uploader || "Unknown";
  $("preview-duration").textContent = media.duration ? formatTime(media.duration) : "Live / Unknown";

  $("live-banner").classList.toggle("hidden", !media.is_live);
  $("playlist-banner").classList.toggle("hidden", !media.has_playlist);
  $("audio-estimate").textContent = media.estimated_audio_size_mb ? `~${media.estimated_audio_size_mb} MB` : "Auto";

  // Default GIF full mode ON automatically for GIF links or unknown/short silent GIFs
  const autoFullGif = Boolean(media.is_gif || (!media.duration && (media.qualities || []).length === 0));
  $("gif-full-mode").checked = autoFullGif;

  populateQualities(media);
  populateSubtitles(media);
  populateChapters(media);
  syncCustomSelects();

  const defaultStart = media.start_time ? formatTime(media.start_time) : "00:00";
  const defaultEndSec = Math.min(media.duration || 10, (media.start_time || 0) + Math.min(10, Math.max(5, (media.duration || 10) * 0.25)));
  $("trim-start").value = defaultStart;
  $("trim-end").value = formatTime(defaultEndSec);
  $("frame-timestamp").value = defaultStart;
  $("trim-enabled").checked = Boolean(media.start_time && media.start_time > 0);
  configureSliders(media.duration);

  $("ws-loading").classList.add("hidden");
  $("workspace-grid").classList.remove("hidden");
  $("job-card").classList.add("hidden");
  renderClipsList();

  if (media.is_gif) {
    switchMode("gif");
  } else if ((media.qualities || []).length === 0) {
    switchMode("audio");
  } else {
    // Always default newly pasted video links back to Video (never stick on GIF/Audio from previous link)
    switchMode("video");
  }

  $("run-btn").disabled = Boolean(media.is_live);
  syncTrimmerVisibility();
  validateTrim();
}

async function inspectUrl(raw) {
  const trimmed = (raw || "").trim();
  if (!trimmed) {
    const el = $(state.view === "workspace" ? "ws-parse-error" : "parse-error");
    el.textContent = "Please paste a video link first.";
    el.classList.remove("hidden");
    return;
  }

  showWorkspaceLoading();
  setInspectLoading(true);

  // Run parse & inspect in parallel to eliminate sequential latency
  const parsePromise = runParse(trimmed, "ws-parse-badges", "ws-parse-error");
  try {
    const media = await apiPost("/api/inspect", { url: trimmed });
    await parsePromise;
    renderMedia(media);
    setSceneState("idle");
  } catch (err) {
    await parsePromise;
    const cachedParsed = state.parsed;
    showLandingView({ focusInput: false, preserveInput: true });
    $("url-input").value = trimmed;
    $("clear-input-btn").classList.remove("hidden");
    renderParseBadges(cachedParsed, "parse-badges", "parse-error");
    const el = $("parse-error");
    el.textContent = err.message;
    el.classList.remove("hidden");
    setSceneState("error");
    setTimeout(() => setSceneState("idle"), 1800);
  } finally {
    setInspectLoading(false);
  }
}

// ---------------------------------------------------------------------------
// Tabs & Trimmer Validation
// ---------------------------------------------------------------------------

const RUN_LABELS = {
  video: "Download Video",
  audio: "Extract Audio",
  gif: "Create GIF",
  frame: "Grab Frame (PNG)",
  subtitles: "Download Subtitles",
};

function switchMode(nextMode) {
  state.mode = nextMode;
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    const active = btn.dataset.mode === nextMode;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("hidden", panel.dataset.panel !== nextMode);
  });
  updateActionButtons();
  syncTrimmerVisibility();
  validateTrim();
}

function updateActionButtons() {
  const trimActive = (state.mode === "video" || state.mode === "audio") && $("trim-enabled").checked;
  const fullGif = state.mode === "gif" && $("gif-full-mode").checked;
  $("add-clip-btn").classList.toggle("hidden", !trimActive);
  $("run-btn-label").textContent = fullGif
    ? "Download GIF"
    : trimActive
      ? (state.mode === "video" ? "Download Clip" : "Extract Clip")
      : (RUN_LABELS[state.mode] || "Start");
}

function syncTrimmerVisibility() {
  const isGif = state.mode === "gif";
  const fullGif = isGif && $("gif-full-mode").checked;
  $("gif-preset-row").classList.toggle("hidden", fullGif);

  const showTrimmer = (state.mode === "video" || state.mode === "audio") || (isGif && !fullGif);
  $("trimmer-box").classList.toggle("hidden", !showTrimmer);

  $("trim-toggle-wrap").classList.toggle("hidden", isGif);
  $("trim-required-hint").hidden = !isGif;

  const active = (isGif && !fullGif) || $("trim-enabled").checked;
  $("trim-inputs").classList.toggle("hidden", !active);

  const showChapters = Boolean(state.media?.chapters?.length) && state.mode !== "subtitles";
  $("chapters-box").classList.toggle("hidden", !showChapters);
  syncYtPreviewVisibility();
  updateActionButtons();
}

function validateTrim() {
  const errEl = $("trim-error");
  const isGif = state.mode === "gif";
  const fullGif = isGif && $("gif-full-mode").checked;
  const trimActive = (isGif && !fullGif) || ((state.mode === "video" || state.mode === "audio") && $("trim-enabled").checked);
  syncSliderVisuals();

  if (!trimActive) {
    errEl.classList.add("hidden");
    const blocked = Boolean(state.media?.is_live);
    $("run-btn").disabled = blocked;
    $("add-clip-btn").disabled = blocked;
    return true;
  }

  const s = parseTimeInput($("trim-start").value);
  const e = parseTimeInput($("trim-end").value);
  const dur = state.media?.duration ?? null;

  let msg = "";
  if (Number.isNaN(s) || Number.isNaN(e)) {
    msg = "Use SS, MM:SS, or HH:MM:SS";
  } else if (isGif && (e === null || s === null)) {
    msg = "Start and End required for GIF";
  } else if (s !== null && e !== null && e <= s) {
    msg = "End must be after Start";
  } else if (dur !== null && s !== null && s >= dur) {
    msg = `Start exceeds ${formatTime(dur)}`;
  } else if (dur !== null && e !== null && e > dur + 1) {
    msg = `End exceeds ${formatTime(dur)}`;
  } else if (isGif && e !== null && s !== null) {
    const len = e - s;
    const badge = $("gif-dur-badge");
    badge.textContent = `${len.toFixed(len % 1 === 0 ? 0 : 1)}s / 20s max`;
    badge.className = `badge mono ${len > 20 ? "badge-danger" : "badge-neutral"}`;
    if (len > 20) msg = "GIF max length is 20s";
  }

  if (msg) {
    errEl.textContent = msg;
    errEl.classList.remove("hidden");
    $("run-btn").disabled = true;
    $("add-clip-btn").disabled = true;
    return false;
  }

  errEl.classList.add("hidden");
  const blocked = Boolean(state.media?.is_live);
  $("run-btn").disabled = blocked;
  $("add-clip-btn").disabled = blocked;
  return true;
}

// ---------------------------------------------------------------------------
// Multi-Clip Queue, Individual Playback & Selective Merge
// ---------------------------------------------------------------------------

function updateMergeButton() {
  const readySelected = state.clips.filter((c) => c.selected && c.status === "ready");
  const uniqueTypes = new Set(readySelected.map((c) => c.mode));
  const mergeBtn = $("merge-btn");

  if (readySelected.length >= 2 && uniqueTypes.size === 1) {
    mergeBtn.disabled = false;
    mergeBtn.textContent = readySelected.length === state.clips.length
      ? `Merge all (${readySelected.length})`
      : `Merge selected (${readySelected.length})`;
  } else {
    mergeBtn.disabled = true;
    mergeBtn.textContent = uniqueTypes.size > 1 ? "Same type only" : "Merge selected";
  }

  const allSelected = state.clips.length > 0 && state.clips.every((c) => c.selected);
  $("clips-select-all").textContent = allSelected ? "Select none" : "Select all";
}

function inlineStreamUrl(url) {
  if (!url) return "";
  return url.includes("?") ? `${url}&inline=1` : `${url}?inline=1`;
}

function closeClipStage() {
  state.playingClipId = null;
  const stage = $("clip-stage");
  const media = $("clip-stage-media");
  if (media) {
    const active = media.querySelector("video, audio");
    if (active) active.pause();
    clearEl(media);
  }
  if (stage) stage.classList.add("hidden");
  document.querySelectorAll(".clip-item.playing").forEach((el) => el.classList.remove("playing"));
}

function openClipStage(clip) {
  if (!clip || clip.status !== "ready" || !clip.result) return;
  if (state.playingClipId === clip.id) {
    closeClipStage();
    return;
  }
  state.playingClipId = clip.id;
  const stage = $("clip-stage");
  const mediaWrap = $("clip-stage-media");
  clearEl(mediaWrap);

  const el = document.createElement(clip.result.media_type === "audio" ? "audio" : "video");
  el.controls = true;
  el.preload = "auto";
  el.src = inlineStreamUrl(clip.result.download_url);
  if (clip.result.media_type !== "audio") {
    el.setAttribute("playsinline", "");
  }
  mediaWrap.appendChild(el);

  const orderIdx = state.clips.findIndex((c) => c.id === clip.id) + 1;
  $("clip-stage-title").textContent = `Now playing · #${orderIdx} Clip ${clip.index} (${clip.startStr} → ${clip.endStr})`;
  stage.classList.remove("hidden");
  stage.scrollIntoView({ behavior: "smooth", block: "nearest" });
  el.play().catch(() => {});

  // Highlight active card without destroying anything
  document.querySelectorAll(".clip-item").forEach((card) => {
    card.classList.toggle("playing", card.dataset.clipId === clip.id);
    const playBtn = card.querySelector(".clip-play-btn");
    if (playBtn) playBtn.textContent = card.dataset.clipId === clip.id ? "Playing" : "Play";
  });
}

function stepClipStage(delta) {
  const ready = state.clips.filter((c) => c.status === "ready" && c.result);
  if (ready.length === 0) return;
  const curIdx = ready.findIndex((c) => c.id === state.playingClipId);
  const nextIdx = curIdx === -1 ? 0 : (curIdx + delta + ready.length) % ready.length;
  state.playingClipId = null; // allow openClipStage to switch
  openClipStage(ready[nextIdx]);
}

function moveClip(clipId, newIndex) {
  const oldIndex = state.clips.findIndex((c) => c.id === clipId);
  if (oldIndex === -1 || newIndex < 0 || newIndex >= state.clips.length || oldIndex === newIndex) return;
  const [moved] = state.clips.splice(oldIndex, 1);
  state.clips.splice(newIndex, 0, moved);
  renderClipsList();
}

function renderClipsList() {
  const card = $("clips-card");
  const list = $("clips-list");
  clearEl(list);
  $("clips-count").textContent = `(${state.clips.length})`;
  card.classList.toggle("hidden", state.clips.length === 0);
  if (state.clips.length === 0) {
    closeClipStage();
    return;
  }

  state.clips.forEach((clip, idx) => {
    const item = document.createElement("div");
    item.className = `clip-item${clip.selected ? " selected" : ""}${state.playingClipId === clip.id ? " playing" : ""}`;
    item.draggable = true;
    item.dataset.clipId = clip.id;

    // Desktop & pointer drag-and-drop reordering
    item.addEventListener("dragstart", (ev) => {
      state.dragClipId = clip.id;
      item.classList.add("dragging");
      ev.dataTransfer.effectAllowed = "move";
      ev.dataTransfer.setData("text/plain", clip.id);
    });
    item.addEventListener("dragend", () => {
      state.dragClipId = null;
      item.classList.remove("dragging");
      document.querySelectorAll(".clip-item.drag-over").forEach((el) => el.classList.remove("drag-over"));
    });
    item.addEventListener("dragover", (ev) => {
      if (!state.dragClipId || state.dragClipId === clip.id) return;
      ev.preventDefault();
      ev.dataTransfer.dropEffect = "move";
      item.classList.add("drag-over");
    });
    item.addEventListener("dragleave", () => item.classList.remove("drag-over"));
    item.addEventListener("drop", (ev) => {
      ev.preventDefault();
      item.classList.remove("drag-over");
      const draggedId = state.dragClipId || ev.dataTransfer.getData("text/plain");
      if (!draggedId || draggedId === clip.id) return;
      const targetIdx = state.clips.findIndex((c) => c.id === clip.id);
      moveClip(draggedId, targetIdx);
    });

    const top = document.createElement("div");
    top.className = "clip-top";

    const left = document.createElement("div");
    left.className = "clip-left";

    const handle = document.createElement("span");
    handle.className = "drag-handle";
    handle.textContent = "⋮⋮";
    handle.title = "Drag to reorder merge sequence";

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.className = "clip-check";
    cb.checked = clip.selected;
    cb.setAttribute("aria-label", `Select Clip ${clip.index} for merging`);
    cb.addEventListener("change", () => {
      clip.selected = cb.checked;
      item.classList.toggle("selected", clip.selected);
      updateMergeButton();
    });

    const orderPill = document.createElement("span");
    orderPill.className = "clip-order-pill mono";
    orderPill.textContent = `#${idx + 1}`;

    const info = document.createElement("div");
    info.className = "clip-info";
    const name = document.createElement("div");
    name.className = "clip-name";
    name.textContent = `Clip ${clip.index} · ${clip.startStr} → ${clip.endStr}`;
    const sub = document.createElement("div");
    sub.className = "clip-sub mono";
    sub.appendChild(makeBadge(clip.mode.toUpperCase(), "neutral", true));
    const statusBadge = document.createElement("span");
    statusBadge.dataset.role = "clip-status";
    if (clip.status === "ready" && clip.result) {
      statusBadge.className = "badge badge-success mono";
      statusBadge.textContent = `Ready · ${clip.result.size_mb} MB`;
    } else if (clip.status === "error") {
      statusBadge.className = "badge badge-danger";
      statusBadge.textContent = clip.error || "Failed";
    } else {
      statusBadge.className = "badge badge-accent mono";
      statusBadge.textContent = `${clip.stageLabel || "Queued"} ${Math.round(clip.percent || 0)}%`;
    }
    sub.appendChild(statusBadge);

    info.appendChild(name);
    info.appendChild(sub);
    left.appendChild(handle);
    left.appendChild(cb);
    left.appendChild(orderPill);
    left.appendChild(info);
    top.appendChild(left);
    item.appendChild(top);

    if (clip.status === "queued" || clip.status === "running") {
      const bar = document.createElement("div");
      bar.className = "clip-progress";
      const fill = document.createElement("div");
      fill.className = "clip-progress-fill";
      fill.style.width = `${Math.max(5, clip.percent || 0)}%`;
      bar.appendChild(fill);
      item.appendChild(bar);
    }

    const bottom = document.createElement("div");
    bottom.className = "clip-bottom";

    const moveGrp = document.createElement("div");
    moveGrp.className = "clip-move-group";
    const movePrev = document.createElement("button");
    movePrev.type = "button";
    movePrev.className = "ghost-btn clip-btn-sm";
    movePrev.textContent = "←";
    movePrev.title = "Move earlier in merge order";
    movePrev.disabled = idx === 0;
    movePrev.addEventListener("click", () => moveClip(clip.id, idx - 1));

    const moveNext = document.createElement("button");
    moveNext.type = "button";
    moveNext.className = "ghost-btn clip-btn-sm";
    moveNext.textContent = "→";
    moveNext.title = "Move later in merge order";
    moveNext.disabled = idx === state.clips.length - 1;
    moveNext.addEventListener("click", () => moveClip(clip.id, idx + 1));

    moveGrp.appendChild(movePrev);
    moveGrp.appendChild(moveNext);

    const actions = document.createElement("div");
    actions.className = "clip-actions";

    if (clip.status === "ready" && clip.result) {
      const playBtn = document.createElement("button");
      playBtn.type = "button";
      playBtn.className = "ghost-btn clip-btn-sm clip-play-btn";
      playBtn.textContent = state.playingClipId === clip.id ? "Playing" : "Play";
      playBtn.addEventListener("click", () => openClipStage(clip));
      actions.appendChild(playBtn);

      const dl = document.createElement("a");
      dl.className = "ghost-btn clip-btn-sm";
      dl.href = clip.result.download_url;
      dl.setAttribute("download", clip.result.filename);
      dl.textContent = "Save";
      actions.appendChild(dl);
    }

    const del = document.createElement("button");
    del.type = "button";
    del.className = "ghost-btn clip-btn-sm";
    del.setAttribute("aria-label", `Remove Clip ${clip.index}`);
    del.textContent = "×";
    del.addEventListener("click", () => {
      if (state.playingClipId === clip.id) closeClipStage();
      state.clips = state.clips.filter((c) => c.id !== clip.id);
      renderClipsList();
    });
    actions.appendChild(del);

    bottom.appendChild(moveGrp);
    bottom.appendChild(actions);
    item.appendChild(bottom);
    list.appendChild(item);
  });

  updateMergeButton();
}

function patchClipCardProgress(clip) {
  const card = document.querySelector(`.clip-item[data-clip-id="${clip.id}"]`);
  if (!card) return false;
  const badge = card.querySelector('[data-role="clip-status"]');
  if (badge) {
    badge.className = "badge badge-accent mono";
    badge.textContent = `${clip.stageLabel || "Queued"} ${Math.round(clip.percent || 0)}%`;
  }
  const fill = card.querySelector(".clip-progress-fill");
  if (fill) fill.style.width = `${Math.max(5, clip.percent || 0)}%`;
  return true;
}

function ensureClipPolling() {
  if (state.clipPoller !== null) return;
  state.clipPoller = setInterval(async () => {
    const pending = state.clips.filter((c) => c.jobId && (c.status === "queued" || c.status === "running"));
    if (pending.length === 0) {
      stopClipPolling();
      setSceneState("idle");
      checkHealth();
      return;
    }

    let needsFullRender = false;
    await Promise.all(pending.map(async (clip) => {
      try {
        const resp = await fetch(`/api/jobs/${encodeURIComponent(clip.jobId)}`);
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
          clip.status = "error";
          clip.error = data.error || "Status error";
          needsFullRender = true;
          return;
        }
        const prevStatus = clip.status;
        clip.status = data.status;
        clip.percent = data.percent ?? clip.percent;
        clip.stageLabel = data.stage_label || data.stage;
        if (data.status === "ready" && data.result) {
          clip.result = data.result;
          needsFullRender = true;
        } else if (data.status === "error") {
          clip.error = data.error || "Failed";
          needsFullRender = true;
        } else if (prevStatus !== data.status || !patchClipCardProgress(clip)) {
          needsFullRender = true;
        }
      } catch {
        clip.status = "error";
        clip.error = "Network error";
        needsFullRender = true;
      }
    }));

    // Never destroy active player — clip-stage lives outside #clips-list!
    if (needsFullRender) {
      renderClipsList();
      checkHealth();
    }
  }, 1000);
}

async function addClipToQueue() {
  if (!state.media || !validateTrim()) return;
  const payload = buildJobPayload();
  const s = $("trim-start").value.trim() || "00:00";
  const e = $("trim-end").value.trim() || formatTime(state.media.duration || 8);

  const clip = {
    id: `c-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    jobId: null,
    index: ++state.clipSeq,
    mode: payload.mode,
    startStr: s,
    endStr: e,
    status: "queued",
    stageLabel: "Queued",
    percent: 4,
    result: null,
    error: null,
    selected: true,
  };
  state.clips.push(clip);
  renderClipsList();
  setSceneState("processing");

  try {
    const resp = await apiPost("/api/jobs", payload);
    clip.jobId = resp.job_id;
    ensureClipPolling();
  } catch (err) {
    clip.status = "error";
    clip.error = err.message;
    renderClipsList();
  }
}

async function mergeSelectedClips() {
  const readySelected = state.clips.filter((c) => c.selected && c.status === "ready" && c.jobId);
  if (readySelected.length < 2) return;
  await startJob({
    mode: "merge",
    clip_job_ids: readySelected.map((c) => c.jobId),
  });
}

// ---------------------------------------------------------------------------
// Single & Merged Job Submission, Polling & Result Rendering
// ---------------------------------------------------------------------------

function getCompressConfig() {
  const val = $("video-compress-preset").value;
  if (val.startsWith("target:")) {
    return { compress_preset: "balanced", target_size_mb: Number(val.split(":")[1]) };
  }
  if (val === "custom") {
    const mb = Number($("video-compress-mb").value);
    return { compress_preset: "balanced", target_size_mb: Number.isFinite(mb) && mb >= 1 ? mb : 15 };
  }
  return { compress_preset: val, target_size_mb: null };
}

function buildJobPayload(overrideMode = null) {
  const mode = overrideMode || state.mode;
  const payload = { url: state.media.url, mode };

  if (mode === "video") {
    payload.quality = Number($("video-quality").value) || 1080;
    payload.universal_mp4 = $("video-universal").checked;
    payload.force_transcode_mp4 = $("video-force-transcode").checked;
    if ($("video-compress").checked) {
      payload.compress = true;
      Object.assign(payload, getCompressConfig());
    }
    if ($("trim-enabled").checked) {
      payload.start_time = $("trim-start").value.trim() || null;
      payload.end_time = $("trim-end").value.trim() || null;
    }
  } else if (mode === "audio") {
    payload.audio_format = $("audio-format").value;
    payload.bitrate = $("audio-bitrate").value;
    payload.embed_thumbnail = $("audio-cover").checked;
    if ($("trim-enabled").checked) {
      payload.start_time = $("trim-start").value.trim() || null;
      payload.end_time = $("trim-end").value.trim() || null;
    }
  } else if (mode === "gif") {
    if ($("gif-full-mode").checked) {
      payload.start_time = null;
      payload.end_time = null;
    } else {
      payload.start_time = $("trim-start").value.trim() || "00:00";
      payload.end_time = $("trim-end").value.trim() || "00:08";
    }
    payload.fps = Number($("gif-fps").value) || 12;
    payload.width = Number($("gif-width").value) || 480;
    payload.max_size_mb = $("gif-cap").checked ? 10.0 : null;
  } else if (mode === "frame") {
    payload.timestamp = $("frame-timestamp").value.trim() || "00:00";
    payload.quality = Number($("frame-quality").value) || 1080;
  } else if (mode === "subtitles") {
    payload.lang = $("sub-lang").value || "en";
    payload.as_text = $("sub-format").value === "txt";
  }

  return payload;
}

function showJobCard(mode) {
  const card = $("job-card");
  card.classList.remove("hidden");
  $("job-mode-label").textContent = mode === "merge" ? "MERGED OUTPUT" : mode.toUpperCase();
  $("job-stage").textContent = "Queued";
  $("job-percent").textContent = "0%";
  const fill = $("progress-fill");
  fill.className = "progress-fill";
  fill.style.width = "4%";
  $("job-speed").textContent = "Starting worker…";
  $("job-eta").textContent = "";
  $("result-area").classList.add("hidden");
  $("error-area").classList.add("hidden");
  clearEl($("inline-preview"));
  $("inline-preview").classList.add("hidden");
  card.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function renderJobReady(job) {
  const r = job.result;
  $("job-stage").textContent = job.mode === "merge" ? "Merged clip ready" : "Ready to download";
  $("job-percent").textContent = "100%";
  const fill = $("progress-fill");
  fill.className = "progress-fill ready";
  fill.style.width = "100%";
  $("job-speed").textContent = `${r.size_mb} MB`;
  $("job-eta").textContent = r.duration ? formatTime(r.duration) : "";

  $("result-filename").textContent = r.filename;
  const badges = $("result-badges");
  clearEl(badges);
  badges.appendChild(makeBadge(`${r.size_mb} MB`, "neutral", true));
  const ci = r.codec_info || {};
  if (ci.video_codec) badges.appendChild(makeBadge(ci.video_codec.toUpperCase(), "accent", true));
  if (ci.audio_codec) badges.appendChild(makeBadge(ci.audio_codec.toUpperCase(), "neutral", true));
  if (ci.is_universal_mp4) badges.appendChild(makeBadge("Universal MP4", "success"));

  // Inline preview for images, GIFs, audio, AND videos using ?inline=1 for smooth seeking!
  const preview = $("inline-preview");
  clearEl(preview);
  const streamUrl = inlineStreamUrl(r.download_url);
  if (r.media_type === "image" || r.media_type === "gif") {
    const img = document.createElement("img");
    img.src = streamUrl;
    img.alt = r.filename;
    preview.appendChild(img);
    preview.classList.remove("hidden");
  } else if (r.media_type === "audio") {
    const audio = document.createElement("audio");
    audio.controls = true;
    audio.preload = "auto";
    audio.src = streamUrl;
    preview.appendChild(audio);
    preview.classList.remove("hidden");
  } else if (r.media_type === "video") {
    const video = document.createElement("video");
    video.controls = true;
    video.preload = "auto";
    video.setAttribute("playsinline", "");
    video.src = streamUrl;
    preview.appendChild(video);
    preview.classList.remove("hidden");
  }

  const link = $("download-link");
  link.href = r.download_url;
  link.setAttribute("download", r.filename);

  // Allow 1-click compression of any finished video or merged clip without re-downloading
  const compBtn = $("compress-result-btn");
  compBtn.classList.toggle("hidden", r.media_type !== "video");
  compBtn.dataset.jobId = job.job_id;

  $("result-area").classList.remove("hidden");
  setSceneState("ready");
  checkHealth();
}

function renderJobError(message, retryable = false) {
  $("job-stage").textContent = "Failed";
  $("progress-fill").className = "progress-fill error";
  $("job-speed").textContent = "";
  $("job-eta").textContent = "";
  $("job-error-msg").textContent = message;
  $("retry-btn").classList.toggle("hidden", !retryable);
  $("error-area").classList.remove("hidden");
  setSceneState("error");
  checkHealth();
}

async function pollJob(jobId) {
  try {
    const resp = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      stopPolling();
      renderJobError(data.error || "Lost connection to job status.", true);
      return;
    }

    const pct = data.percent ?? 0;
    $("job-stage").textContent = data.stage_label || data.stage || "Working…";
    $("job-percent").textContent = `${Math.round(pct)}%`;
    $("progress-fill").style.width = `${Math.max(4, pct)}%`;
    $("progress-track").setAttribute("aria-valuenow", String(Math.round(pct)));
    $("job-speed").textContent = formatSpeed(data.speed) || (data.status === "queued" ? "Queued…" : "Processing…");
    $("job-eta").textContent = formatEta(data.eta);

    if (data.status === "ready" && data.result) {
      stopPolling();
      renderJobReady(data);
    } else if (data.status === "error") {
      stopPolling();
      renderJobError(data.error || "Job failed.", Boolean(data.retryable));
    }
  } catch {
    stopPolling();
    renderJobError("Network error while polling job status.", true);
  }
}

async function startJob(payload) {
  if (!payload.url && payload.mode !== "merge") return;
  stopPolling();
  state.lastJobPayload = payload;
  showJobCard(payload.mode);
  setSceneState("processing");

  try {
    const resp = await apiPost("/api/jobs", payload);
    state.activeJobId = resp.job_id;
    checkHealth();
    state.pollTimer = setInterval(() => pollJob(resp.job_id), 1000);
    await pollJob(resp.job_id);
  } catch (err) {
    renderJobError(err.message, Boolean(err.retryable));
  }
}

// ---------------------------------------------------------------------------
// Wire Events
// ---------------------------------------------------------------------------

async function handleClipboardPaste(targetInput, badgesId, errorId) {
  try {
    const text = (await navigator.clipboard.readText()).trim();
    if (!text) return;
    targetInput.value = text;
    inspectUrl(text);
  } catch {
    targetInput.focus();
  }
}

// ---------------------------------------------------------------------------
// Custom Toggle-Safe Dropdowns (replaces buggy native mobile/desktop selects)
// ---------------------------------------------------------------------------

const _customSelects = new Map();

function closeAllCustomSelects(except = null) {
  _customSelects.forEach((entry, sel) => {
    if (sel !== except) {
      entry.wrap.classList.remove("open");
      entry.menu.classList.add("hidden");
      entry.trigger.setAttribute("aria-expanded", "false");
    }
  });
}

function buildCustomSelectMenu(selectEl, entry) {
  clearEl(entry.menu);
  const selectedOpt = selectEl.selectedOptions?.[0] || selectEl.options?.[0];
  entry.label.textContent = selectedOpt ? selectedOpt.textContent : "Select…";
  entry.trigger.disabled = Boolean(selectEl.disabled);

  const appendOption = (opt) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `cs-option${opt.selected ? " active" : ""}`;
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", String(opt.selected));
    const txt = document.createElement("span");
    txt.textContent = opt.textContent;
    btn.appendChild(txt);
    if (opt.selected) {
      const check = document.createElement("span");
      check.textContent = "✓";
      btn.appendChild(check);
    }
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      selectEl.value = opt.value;
      selectEl.dispatchEvent(new Event("change", { bubbles: true }));
      closeAllCustomSelects();
      buildCustomSelectMenu(selectEl, entry);
    });
    entry.menu.appendChild(btn);
  };

  for (const child of selectEl.children) {
    if (child.tagName === "OPTGROUP") {
      const lbl = document.createElement("div");
      lbl.className = "cs-group-label";
      lbl.textContent = child.label;
      entry.menu.appendChild(lbl);
      for (const opt of child.children) appendOption(opt);
    } else if (child.tagName === "OPTION") {
      appendOption(child);
    }
  }
}

function initCustomSelects() {
  document.querySelectorAll("select.select-input").forEach((sel) => {
    if (_customSelects.has(sel)) return;
    const wrap = document.createElement("div");
    wrap.className = "cs-wrap";
    sel.parentNode.insertBefore(wrap, sel);
    sel.classList.add("cs-native");
    wrap.appendChild(sel);

    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "cs-trigger";
    trigger.setAttribute("aria-haspopup", "listbox");
    trigger.setAttribute("aria-expanded", "false");

    const label = document.createElement("span");
    label.className = "cs-label";
    trigger.appendChild(label);
    trigger.insertAdjacentHTML("beforeend", `<svg class="cs-chev" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>`);

    const menu = document.createElement("div");
    menu.className = "cs-menu hidden";
    menu.setAttribute("role", "listbox");

    const entry = { wrap, trigger, label, menu };
    _customSelects.set(sel, entry);
    wrap.appendChild(trigger);
    wrap.appendChild(menu);

    trigger.addEventListener("click", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (sel.disabled) return;
      const isOpen = wrap.classList.contains("open");
      closeAllCustomSelects(isOpen ? null : sel);
      if (isOpen) {
        wrap.classList.remove("open");
        menu.classList.add("hidden");
        trigger.setAttribute("aria-expanded", "false");
      } else {
        buildCustomSelectMenu(sel, entry);
        wrap.classList.add("open");
        menu.classList.remove("hidden");
        trigger.setAttribute("aria-expanded", "true");
      }
    });

    sel.addEventListener("change", () => buildCustomSelectMenu(sel, entry));
    buildCustomSelectMenu(sel, entry);
  });

  document.addEventListener("click", (ev) => {
    if (!ev.target.closest?.(".cs-wrap")) closeAllCustomSelects();
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") closeAllCustomSelects();
  });
}

function syncCustomSelects() {
  _customSelects.forEach((entry, sel) => buildCustomSelectMenu(sel, entry));
}

// ---------------------------------------------------------------------------
// Scroll Reveal Animation for Visual Showcase
// ---------------------------------------------------------------------------

function initScrollReveal() {
  const els = document.querySelectorAll(".reveal");
  if (!els.length) return;
  if (!("IntersectionObserver" in window)) {
    els.forEach((el) => el.classList.add("in-view"));
    return;
  }
  const io = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in-view");
          io.unobserve(entry.target);
        }
      }
    },
    { threshold: 0.12 }
  );
  els.forEach((el) => io.observe(el));
}

function wireEvents() {
  // Seed initial history entry so pressing Back from workspace stays inside Cosmix
  if (!window.history.state?.view) {
    window.history.replaceState({ view: "landing" }, "", window.location.pathname);
  }
  window.addEventListener("popstate", (ev) => {
    const targetView = ev.state?.view;
    if (targetView !== "workspace" && state.view === "workspace") {
      showLandingView({ fromPopstate: true, focusInput: false });
    }
  });

  initTheme();
  initShareModal();
  initCustomSelects();
  initScrollReveal();
  populateSupportedStrip();
  syncDeviceAttr();
  window.addEventListener("resize", syncDeviceAttr, { passive: true });
  checkHealth();

  $("brand-reset").addEventListener("click", (ev) => {
    ev.preventDefault();
    showLandingView();
  });

  $("new-link-btn").addEventListener("click", () => showLandingView());
  $("another-link-btn").addEventListener("click", () => showLandingView());

  $("clear-input-btn").addEventListener("click", () => {
    $("url-input").value = "";
    $("clear-input-btn").classList.add("hidden");
    clearEl($("parse-badges"));
    $("parse-error").classList.add("hidden");
    $("url-input").focus();
  });

  $("url-input").addEventListener("input", (ev) => {
    clearTimeout(state.parseTimer);
    const val = ev.target.value;
    state.parseTimer = setTimeout(() => runParse(val, "parse-badges", "parse-error"), 220);
  });

  $("url-input").addEventListener("paste", (ev) => {
    const pasted = (ev.clipboardData?.getData("text") || "").trim();
    if (!pasted) return;
    ev.preventDefault();
    $("url-input").value = pasted;
    stopPolling();
    inspectUrl(pasted);
  });

  $("ws-url-input").addEventListener("input", (ev) => {
    clearTimeout(state.parseTimer);
    const val = ev.target.value;
    state.parseTimer = setTimeout(() => runParse(val, "ws-parse-badges", "ws-parse-error"), 220);
  });

  $("ws-url-input").addEventListener("paste", (ev) => {
    const pasted = (ev.clipboardData?.getData("text") || "").trim();
    if (!pasted) return;
    ev.preventDefault();
    $("ws-url-input").value = pasted;
    stopPolling();
    inspectUrl(pasted);
  });

  $("paste-btn").addEventListener("click", () => handleClipboardPaste($("url-input"), "parse-badges", "parse-error"));
  $("ws-paste-btn").addEventListener("click", () => handleClipboardPaste($("ws-url-input"), "ws-parse-badges", "ws-parse-error"));

  $("inspect-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    inspectUrl($("url-input").value);
  });

  $("ws-inspect-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    inspectUrl($("ws-url-input").value);
  });

  $("save-thumb-btn").addEventListener("click", () => {
    if (!state.media) return;
    startJob(buildJobPayload("thumbnail"));
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!btn.disabled) switchMode(btn.dataset.mode);
    });
  });

  // Trimmer toggle & 2-way interactive slider sync
  $("trim-enabled").addEventListener("change", () => {
    syncTrimmerVisibility();
    validateTrim();
  });
  $("gif-full-mode").addEventListener("change", () => {
    syncTrimmerVisibility();
    validateTrim();
  });
  $("trim-start").addEventListener("input", validateTrim);
  $("trim-end").addEventListener("input", validateTrim);

  $("trim-slider-start").addEventListener("input", (ev) => {
    let s = Number(ev.target.value);
    const e = Number($("trim-slider-end").value);
    const gap = Math.min(1, (state.media?.duration || 10) * 0.05);
    if (s >= e - gap) s = Math.max(0, e - gap);
    ev.target.value = String(s);
    $("trim-start").value = formatTime(s);
    validateTrim();
    seekYtPreview(s);
  });

  $("trim-slider-end").addEventListener("input", (ev) => {
    let e = Number(ev.target.value);
    const s = Number($("trim-slider-start").value);
    const dur = state.media?.duration || 60;
    const gap = Math.min(1, dur * 0.05);
    if (e <= s + gap) e = Math.min(dur, s + gap);
    ev.target.value = String(e);
    $("trim-end").value = formatTime(e);
    validateTrim();
    seekYtPreview(e);
  });

  $("frame-slider").addEventListener("input", (ev) => {
    const t = Number(ev.target.value);
    $("frame-timestamp").value = formatTime(t);
    syncSliderVisuals();
    seekYtPreview(t);
  });
  $("frame-timestamp").addEventListener("input", syncSliderVisuals);

  $("yt-preview-toggle").addEventListener("click", toggleYtPreview);
  $("yt-set-start").addEventListener("click", () => markYtTime("start"));
  $("yt-set-end").addEventListener("click", () => markYtTime("end"));
  $("yt-set-frame").addEventListener("click", () => markYtTime("frame"));
  $("yt-jump-start").addEventListener("click", () => {
    const s = parseTimeInput($("trim-start").value);
    if (Number.isFinite(s)) seekYtPreview(s);
  });

  document.querySelectorAll("[data-gif-dur]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const add = Number(btn.dataset.gifDur);
      const parsedStart = parseTimeInput($("trim-start").value);
      const startSec = Number.isFinite(parsedStart) ? parsedStart : 0;
      const maxDur = state.media?.duration ?? Infinity;
      const endSec = Math.min(maxDur, startSec + add);
      $("trim-start").value = formatTime(startSec);
      $("trim-end").value = formatTime(endSec);
      validateTrim();
    });
  });

  $("video-compress").addEventListener("change", () => {
    $("video-compress-options").classList.toggle("hidden", !$("video-compress").checked);
  });
  $("video-compress-preset").addEventListener("change", () => {
    $("video-compress-custom-wrap").classList.toggle("hidden", $("video-compress-preset").value !== "custom");
  });
  $("compress-result-btn").addEventListener("click", () => {
    const srcId = $("compress-result-btn").dataset.jobId;
    if (!srcId) return;
    const cfg = getCompressConfig();
    startJob({ mode: "compress", source_job_id: srcId, ...cfg });
  });

  $("audio-format").addEventListener("change", () => {
    $("audio-bitrate").disabled = $("audio-format").value === "wav";
    syncCustomSelects();
  });

  $("add-clip-btn").addEventListener("click", addClipToQueue);
  $("clips-select-all").addEventListener("click", () => {
    const allSelected = state.clips.length > 0 && state.clips.every((c) => c.selected);
    state.clips.forEach((c) => { c.selected = !allSelected; });
    renderClipsList();
  });
  $("merge-btn").addEventListener("click", mergeSelectedClips);
  $("clip-stage-close").addEventListener("click", closeClipStage);
  $("clip-stage-prev").addEventListener("click", () => stepClipStage(-1));
  $("clip-stage-next").addEventListener("click", () => stepClipStage(1));

  $("run-btn").addEventListener("click", () => {
    if (!validateTrim()) return;
    startJob(buildJobPayload());
  });

  $("retry-btn").addEventListener("click", () => {
    if (state.lastJobPayload) startJob(state.lastJobPayload);
  });

  $("dismiss-error-btn").addEventListener("click", () => {
    stopPolling();
    $("job-card").classList.add("hidden");
    setSceneState("idle");
  });
}

wireEvents();
