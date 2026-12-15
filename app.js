/* =========================================================
   Temp Mail Bot — Telegram Mini App
   Vanilla JS. Works standalone with mock data when API_BASE_URL
   is not configured; with a real backend it never shows fake data.
   ========================================================= */
"use strict";

/* ---------------------------------------------------------
   CONFIG
--------------------------------------------------------- */
const API_BASE_URL = "https://temp-mail-xgqk.onrender.com";
const API_TIMEOUT_MS = 60000; // Render free tier can take 30-50s to wake up
const AUTO_REFRESH_MS = 10000;
const DEFAULT_LIFETIME_SEC = 59 * 60 + 59; // 59:59
const EXTEND_SEC = 10 * 60;
const SERVER_TOAST_GAP_MS = 20000; // don't spam the "server waking" toast
const EXPIRE_RETRY_GAP_MS = 15000; // wait between auto-regeneration attempts

const DOMAINS = [
  { name: "cs.email", tag: "rec" },
  { name: "grr.la", tag: "fast" },
  { name: "spam4.me", tag: null },
  { name: "pokemail.net", tag: null }
];

/* ---------------------------------------------------------
   TELEGRAM WEBAPP
--------------------------------------------------------- */
const tg = (window.Telegram && window.Telegram.WebApp) ? window.Telegram.WebApp : null;
if (tg) {
  tg.ready();
  tg.expand();
}

/* ---------------------------------------------------------
   I18N
--------------------------------------------------------- */
const I18N = {
  bn: {
    tagline: "সাময়িক ইমেইল • দ্রুত ও নিরাপদ",
    activeEmail: "সক্রিয় ইমেইল", copy: "কপি", expiresIn: "ইমেইল মেয়াদ শেষ হবে:", extend: "10 মিনিট",
    qaNew: "নতুন ইমেইল", qaNewSub: "নতুন ঠিকানা তৈরি",
    qaInbox: "ইনবক্স", qaInboxSub: "মেসেজ ও OTP দেখুন",
    qaDomain: "ডোমেইন পরিবর্তন", qaDomainSub: "নতুন ডোমেইন বাছুন",
    qaSettings: "সেটিংস", qaSettingsSub: "প্রোফাইল ও নিরাপত্তা",
    tipLabel: "টিপস:", tipText: "ইমেইল কপি করে যেকোনো সাইটে ব্যবহার করুন, OTP এখানে আসবে",
    navHome: "হোম", navDomains: "ডোমেইন", navInbox: "ইনবক্স", navSettings: "সেটিংস",
    domainTitle: "ডোমেইন নির্বাচন", domainSub: "আপনার পছন্দের ডোমেইন বাছুন",
    recommended: "প্রস্তাবিত", fast: "দ্রুত",
    myInboxes: "আমার ইনবক্স", active: "সক্রিয়", minutes: "মিনিট",
    customName: "কাস্টম নাম", extendTime: "সময় বাড়ান +10 মিনিট", autoDelete: "অটো ডিলিট",
    langLabel: "ভাষা: বাংলা/English", deleteAccount: "অ্যাকাউন্ট মুছুন",
    inboxTab: "ইনবক্স", settingsTab: "সেটিংস",
    statusActive: "সক্রিয়:", autoRefresh: "অটো রিফ্রেশ", on: "চালু", off: "বন্ধ",
    newBadge: "নতুন", verifiedMsg: "যাচাইকৃত বার্তা • স্বয়ংক্রিয়", copyOtp: "OTP কপি করুন",
    otpValid: "এই কোড {n} মিনিটের জন্য বৈধ",
    autoNote: "নতুন বার্তা ১০ সেকেন্ডে স্বয়ংক্রিয় আপডেট হবে",
    refresh: "ইনবক্স রিফ্রেশ", deleteAll: "সব মুছুন", forward: "ফরওয়ার্ড",
    emptyInbox: "ইনবক্স খালি। নতুন বার্তার অপেক্ষা করুন…", emptyInboxes: "কোনো সক্রিয় ইনবক্স নেই",
    usernameLabel: "কাস্টম ইউজারনেম", save: "সংরক্ষণ",
    usernameHint: "শুধু ইংরেজি অক্ষর, সংখ্যা, ডট (.) ও আন্ডারস্কোর (_) ব্যবহার করুন।",
    autoDeleteDesc: "মেয়াদ শেষে ইমেইল ও বার্তা মুছে যাবে",
    soundNotif: "সাউন্ড / নোটিফিকেশন", soundNotifDesc: "নতুন বার্তা এলে জানান",
    darkMode: "ডার্ক মোড", darkModeDesc: "ডার্ক / লাইট থিম পরিবর্তন",
    qrTitle: "ইমেইল QR কোড", close: "বন্ধ করুন", cancel: "বাতিল", confirm: "নিশ্চিত করুন",
    ago_now: "এইমাত্র", ago_min: "{n} মিনিট আগে", ago_hour: "{n} ঘণ্টা আগে",
    t_copied: "ইমেইল কপি হয়েছে ✓", t_otpCopied: "OTP কপি হয়েছে ✓", t_new: "নতুন ইমেইল তৈরি হয়েছে",
    t_extended: "মেয়াদ ১০ মিনিট বাড়ানো হয়েছে", t_domain: "ডোমেইন পরিবর্তন হয়েছে", t_saved: "ইউজারনেম সংরক্ষিত হয়েছে",
    t_deleted: "বার্তা মুছে ফেলা হয়েছে", t_allDeleted: "সব বার্তা মুছে ফেলা হয়েছে", t_forwarded: "ফরওয়ার্ড করা হচ্ছে…",
    t_newMsg: "নতুন বার্তা এসেছে", t_accDeleted: "অ্যাকাউন্ট মুছে ফেলা হয়েছে", t_invalid: "অবৈধ ইউজারনেম (৩–২৪ অক্ষর)",
    t_refreshed: "ইনবক্স আপডেট হয়েছে", t_expired: "ইমেইলের মেয়াদ শেষ — নতুন ইমেইল তৈরি হয়েছে", t_empty: "কোনো বার্তা নেই",
    t_switched: "ইনবক্স পরিবর্তন হয়েছে", t_offline: "অফলাইন মোড: ডেমো ডেটা ব্যবহার হচ্ছে",
    t_serverWake: "সার্ভার জাগছে বা সমস্যা হচ্ছে, একটু পরে রিফ্রেশ করুন",
    t_newFail: "নতুন ইমেইল তৈরি করা যায়নি, আবার চেষ্টা করুন",
    loadingInbox: "লোড হচ্ছে… সার্ভার জাগতে ৩০–৫০ সেকেন্ড লাগতে পারে",
    c_allTitle: "সব বার্তা মুছবেন?", c_allText: "এই ইনবক্সের সব বার্তা স্থায়ীভাবে মুছে যাবে।",
    c_accTitle: "অ্যাকাউন্ট মুছবেন?", c_accText: "আপনার সব ইমেইল ও বার্তা স্থায়ীভাবে মুছে যাবে। এটি ফেরানো যাবে না।",
    del: "মুছুন", fwdText: "আমার অস্থায়ী ইমেইল",
    t_domainFail: "ডোমেইন পরিবর্তন করা যায়নি, আবার চেষ্টা করুন",
    qaCompose: "মেইল পাঠান", qaComposeSub: "নতুন মেইল পাঠান",
    cmpBtn: "মেইল পাঠান", cmpTitle: "নতুন মেইল",
    cmpFrom: "প্রেরক", cmpTo: "প্রাপক", cmpSubject: "বিষয়", cmpBody: "বার্তা",
    cmpToPh: "example@mail.com", cmpSubjectPh: "মেইলের বিষয়", cmpBodyPh: "এখানে আপনার বার্তা লিখুন…",
    cmpSend: "পাঠান", cmpSending: "পাঠানো হচ্ছে...",
    cmpNote: "কখনও কখনও মেইল পাঠানো সীমিত বা দেরি হতে পারে।",
    t_sent: "মেইল পাঠানো হয়েছে ✓", t_sendFail: "মেইল পাঠানো যায়নি",
    t_noTo: "সঠিক প্রাপকের ইমেইল দিন", t_noSubject: "মেইলের বিষয় লিখুন", t_noBody: "বার্তা লিখুন",
  },
  en: {
    tagline: "Temporary email • fast & secure",
    activeEmail: "Active Email", copy: "Copy", expiresIn: "Email expires in:", extend: "10 min",
    qaNew: "New Email", qaNewSub: "Generate new address",
    qaInbox: "Inbox", qaInboxSub: "View messages & OTP",
    qaDomain: "Change Domain", qaDomainSub: "Pick a new domain",
    qaSettings: "Settings", qaSettingsSub: "Profile & security",
    tipLabel: "Tip:", tipText: "Copy the email, use it on any site — the OTP will arrive here",
    navHome: "Home", navDomains: "Domains", navInbox: "Inbox", navSettings: "Settings",
    domainTitle: "Select Domain", domainSub: "Choose your preferred domain",
    recommended: "Recommended", fast: "Fast",
    myInboxes: "My Inboxes", active: "Active", minutes: "min",
    customName: "Custom Name", extendTime: "Extend +10 min", autoDelete: "Auto Delete",
    langLabel: "Language: বাংলা/English", deleteAccount: "Delete Account",
    inboxTab: "Inbox", settingsTab: "Settings",
    statusActive: "Active:", autoRefresh: "Auto refresh", on: "ON", off: "OFF",
    newBadge: "New", verifiedMsg: "Verified message • Automatic", copyOtp: "Copy OTP",
    otpValid: "This code is valid for {n} minutes",
    autoNote: "New messages update automatically every 10 seconds",
    refresh: "Refresh Inbox", deleteAll: "Delete All", forward: "Forward",
    emptyInbox: "Inbox is empty. Waiting for new messages…", emptyInboxes: "No active inboxes",
    usernameLabel: "Custom username", save: "Save",
    usernameHint: "Use only English letters, numbers, dot (.) and underscore (_).",
    autoDeleteDesc: "Email & messages are removed on expiry",
    soundNotif: "Sound / Notifications", soundNotifDesc: "Alert me on new messages",
    darkMode: "Dark mode", darkModeDesc: "Switch dark / light theme",
    qrTitle: "Email QR Code", close: "Close", cancel: "Cancel", confirm: "Confirm",
    ago_now: "just now", ago_min: "{n} min ago", ago_hour: "{n} h ago",
    t_copied: "Email copied ✓", t_otpCopied: "OTP copied ✓", t_new: "New email generated",
    t_extended: "Extended by 10 minutes", t_domain: "Domain changed", t_saved: "Username saved",
    t_deleted: "Message deleted", t_allDeleted: "All messages deleted", t_forwarded: "Forwarding…",
    t_newMsg: "New message received", t_accDeleted: "Account deleted", t_invalid: "Invalid username (3–24 chars)",
    t_refreshed: "Inbox updated", t_expired: "Email expired — a new one was generated", t_empty: "No messages",
    t_switched: "Inbox switched", t_offline: "Offline mode: using demo data",
    t_serverWake: "Server waking up, please refresh",
    t_newFail: "Couldn't create a new email, please try again",
    loadingInbox: "Loading… the server may take 30–50 seconds to wake up",
    c_allTitle: "Delete all messages?", c_allText: "Every message in this inbox will be permanently removed.",
    c_accTitle: "Delete account?", c_accText: "All your emails and messages will be permanently deleted. This cannot be undone.",
    del: "Delete", fwdText: "My temporary email",
    t_domainFail: "Couldn't change domain, please try again",
    qaCompose: "Compose Mail", qaComposeSub: "Send a new email",
    cmpBtn: "Compose", cmpTitle: "New Email",
    cmpFrom: "From", cmpTo: "To", cmpSubject: "Subject", cmpBody: "Message",
    cmpToPh: "example@mail.com", cmpSubjectPh: "Email subject", cmpBodyPh: "Write your message here…",
    cmpSend: "Send", cmpSending: "Sending...",
    cmpNote: "Sending may occasionally be limited or delayed.",
    t_sent: "Email sent ✓", t_sendFail: "Could not send email",
    t_noTo: "Enter a valid recipient email", t_noSubject: "Enter a subject", t_noBody: "Write a message",
  },
};

/* ---------------------------------------------------------
   STATE
--------------------------------------------------------- */
const now = () => Date.now();
const mins = (m) => m * 60 * 1000;

const state = {
  lang: "bn",
  theme: (tg && tg.colorScheme) || "dark",
  username: "Asikttttr45gmail",
  domain: "cs.email",
  expiresAt: now() + DEFAULT_LIFETIME_SEC * 1000,
  totalMs: DEFAULT_LIFETIME_SEC * 1000,
  inboxes: [], // empty by default (no fake demo inboxes)
  messages: [],
  selectedId: null,
  autoRefresh: true,
  autoDelete: true,
  sound: true,
  view: "home",
  refreshing: false,
  inboxLoading: false, // true while the inbox request is in flight
  mockTick: 0,
};

/* Persist the temporary email identity so it survives reopening the Mini App */
function persistEmail() {
  set("username", state.username);
  set("domain", state.domain);
  set("expiresAt", state.expiresAt);
}

const get = (k, d) => { try { const v = localStorage.getItem("tmb_" + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } };
const set = (k, v) => { try { localStorage.setItem("tmb_" + k, JSON.stringify(v)); } catch (e) { /* storage unavailable */ } };

/* ---------------------------------------------------------
   HELPERS
--------------------------------------------------------- */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const t = (key, vars = {}) => {
  let s = (I18N[state.lang] && I18N[state.lang][key]) || I18N.en[key] || key;
  Object.keys(vars).forEach((k) => { s = s.replace("{" + k + "}", vars[k]); });
  return s;
};
const esc = (str) => String(str).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fullEmail = () => `${state.username}@${state.domain}`.toLowerCase();
const pad = (n) => String(n).padStart(2, "0");
const fmtTime = (ms) => {
  const total = Math.max(0, Math.ceil(ms / 1000));
  return `${pad(Math.floor(total / 60))}:${pad(total % 60)}`;
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const uid = () => "m" + Math.random().toString(36).slice(2, 9);

function haptic(type = "success") {
  try {
    if (!tg || !tg.HapticFeedback) return;
    if (type === "light") tg.HapticFeedback.impactOccurred("light");
    else tg.HapticFeedback.notificationOccurred(type);
  } catch (e) { /* ignore */ }
}

let toastTimer;
function toast(text, kind = "success") {
  const el = $("#toast");
  const icon = $("i", el);
  icon.className = kind === "error" ? "fa-solid fa-circle-xmark" : kind === "info" ? "fa-solid fa-circle-info" : "fa-solid fa-circle-check";
  el.className = "toast show " + (kind === "success" ? "" : kind);
  $("#toastText").textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), kind === "error" ? 3800 : 2300);
  haptic(kind === "error" ? "error" : "success");
}

async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
    throw new Error("clipboard unavailable");
  } catch (e) {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.cssText = "position:fixed;opacity:0;top:0;left:0";
      document.body.appendChild(ta);
      ta.focus(); ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e2) { return false; }
  }
}

function relTime(ts) {
  const diff = Math.max(0, now() - ts);
  const m = Math.floor(diff / 60000);
  if (m < 1) return t("ago_now");
  if (m < 60) return t("ago_min", { n: m });
  return t("ago_hour", { n: Math.floor(m / 60) });
}

function showConfirm(title, text, onOk) {
  $("#confirmTitle").textContent = title;
  $("#confirmText").textContent = text;
  const ok = $("#confirmOk");
  const fresh = ok.cloneNode(true);
  ok.parentNode.replaceChild(fresh, ok);
  fresh.addEventListener("click", () => { closeModal("confirmModal"); onOk(); });
  openModal("confirmModal");
}

function openModal(id) { const m = $("#" + id); m.classList.add("open"); m.setAttribute("aria-hidden", "false"); }
function closeModal(id) { const m = $("#" + id); m.classList.remove("open"); m.setAttribute("aria-hidden", "true"); }

/* ---------------------------------------------------------
   API LAYER  (real backend first; mock fallback ONLY if no backend configured)
   Expected endpoints (adapt to your backend):
     GET    /api/email/new?domain=&username=  -> { email, expires_in }
     GET    /api/inbox?email=                 -> { messages: [...] }
     GET    /api/message/:id                  -> { message }
     DELETE /api/message/:id
     DELETE /api/inbox?email=
     POST   /api/domain       { email, domain }
     POST   /api/extend       { email, seconds }
     POST   /api/username     { username }
     DELETE /api/account
--------------------------------------------------------- */
const API_CONFIGURED = !/your-backend/i.test(API_BASE_URL);
let offlineNotified = false;
let lastServerToast = 0;

async function api(path, options = {}) {
  if (!API_CONFIGURED) throw new Error("API not configured");
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), API_TIMEOUT_MS);
  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      signal: ctrl.signal,
      headers: {
        "Content-Type": "application/json",
        "X-Telegram-Init-Data": (tg && tg.initData) || "",
        ...(options.headers || {}),
      },
    });
    if (!res.ok) {
      const err = new Error("HTTP " + res.status);
      try { err.data = await res.json(); } catch (_) { /* no JSON body */ }
      throw err;
    }
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

/* Called when a real API request fails.
   - Real backend configured: tell the user the server is waking / having trouble (throttled).
   - No backend configured: one-time notice that demo data is in use. */
function noteOffline() {
  if (API_CONFIGURED) {
    const t0 = now();
    if (t0 - lastServerToast > SERVER_TOAST_GAP_MS) {
      lastServerToast = t0;
      toast(t("t_serverWake"), "info");
    }
  } else if (!offlineNotified) {
    offlineNotified = true;
    toast(t("t_offline"), "info");
  }
}

/* ---------- Mock data (used ONLY when API is not configured) ---------- */
const MOCK_POOL = [
  { sender: "Telegram", icon: "fa-brands fa-telegram", color: "#2aabee", subject: "আপনার Telegram লগইন কোড", body: "আপনার Telegram লগইন কোড: {otp}\nএই কোড কাউকে শেয়ার করবেন না।", valid: 5 },
  { sender: "Facebook", icon: "fa-brands fa-facebook-f", color: "#1877f2", subject: "Facebook নিশ্চিতকরণ কোড", body: "আপনার Facebook নিশ্চিতকরণ কোড {otp}। অ্যাকাউন্ট নিরাপদ রাখতে কোডটি গোপন রাখুন।", valid: 10 },
  { sender: "Google", icon: "fa-brands fa-google", color: "#ea4335", subject: "Google যাচাইকরণ কোড G-{otp}", body: "G-{otp} আপনার Google যাচাইকরণ কোড। আপনি এটি অনুরোধ না করলে উপেক্ষা করুন।", valid: 5 },
];
const rnd6 = () => String(Math.floor(100000 + Math.random() * 900000));

function buildMock(tpl, otp, minutesAgo, unread) {
  return {
    id: uid(), sender: tpl.sender, icon: tpl.icon, color: tpl.color,
    subject: tpl.subject.replace("{otp}", otp), body: tpl.body.replace(/\{otp\}/g, otp),
    otp, valid: tpl.valid, ts: now() - mins(minutesAgo), unread,
  };
}

function seedMessages() {
  return [
    buildMock(MOCK_POOL[0], "482917", 0.3, true),
    buildMock(MOCK_POOL[1], "739204", 4, true),
    buildMock(MOCK_POOL[2], "615832", 12, false),
    {
      id: uid(), sender: "Amazon", icon: "fa-brands fa-amazon", color: "#ff9900",
      subject: "আপনার অর্ডার নিশ্চিত হয়েছে", body: "ধন্যবাদ! আপনার অর্ডারটি নিশ্চিত হয়েছে এবং শীঘ্রই পাঠানো হবে।",
      otp: null, valid: 0, ts: now() - mins(47), unread: false,
    },
  ];
}

function normalizeMessage(m) {
  return {
    id: String(m.id), sender: m.sender || m.from || "Unknown",
    icon: m.icon || "fa-solid fa-envelope", color: m.color || "#64748b",
    subject: m.subject || "", body: m.body || m.text || "",
    otp: m.otp || null, valid: m.valid || m.otp_valid_minutes || 5,
    ts: m.ts || (m.date ? new Date(m.date).getTime() : now()),
    unread: m.unread !== undefined ? !!m.unread : !m.read,
  };
}

/* ---------- API functions ---------- */

/* Returns { username, domain, expiresInSec } on success.
   Returns null if the real API fails (never fakes a success when API_CONFIGURED). */
async function generateNewEmail(opts = {}) {
  const username = opts.username || ("user" + Math.random().toString(36).slice(2, 8) + Math.floor(Math.random() * 90 + 10));
  const domain = opts.domain || state.domain;
  try {
    const data = await api(`/api/email/new?domain=${encodeURIComponent(domain)}&username=${encodeURIComponent(username)}`);
    const email = data && typeof data.email === "string" ? data.email.trim() : "";
    const at = email.lastIndexOf("@");
    if (at < 1 || at === email.length - 1) throw new Error("Invalid email in response");
    return {
      username: email.slice(0, at).toLowerCase(),
      domain: email.slice(at + 1).toLowerCase() || domain,
      expiresInSec: Number(data.expires_in) > 0 ? Number(data.expires_in) : DEFAULT_LIFETIME_SEC,
    };
  } catch (e) {
    if (API_CONFIGURED) return null; // real backend failed: do NOT fake a new address
    noteOffline();
    await sleep(350);
    return { username: username.toLowerCase(), domain, expiresInSec: DEFAULT_LIFETIME_SEC };
  }
}

/* Tracks whether the most recent fetchInbox() reached the real server. */
let lastInboxOk = true;

async function fetchInbox() {
  try {
    const data = await api(`/api/inbox?email=${encodeURIComponent(fullEmail())}`);
    lastInboxOk = true;
    return (data.messages || []).map(normalizeMessage);
  } catch (e) {
    if (API_CONFIGURED) {
      // Real backend failed: no fake/mock messages, just an empty list + notice
      lastInboxOk = false;
      noteOffline();
      return [];
    }
    lastInboxOk = true;
    noteOffline();
    await sleep(400);
    // Mock mode only: first load seeds data, later refreshes occasionally deliver a new OTP
    if (state.mockTick === 0 && state.messages.length === 0) {
      state.mockTick++;
      return seedMessages();
    }
    state.mockTick++;
    const list = state.messages.slice();
    if (Math.random() < 0.3) {
      const tpl = MOCK_POOL[Math.floor(Math.random() * MOCK_POOL.length)];
      list.unshift(buildMock(tpl, rnd6(), 0, true));
    }
    return list;
  }
}

async function readMessage(id) {
  try {
    const data = await api(`/api/message/${id}?email=${encodeURIComponent(fullEmail())}`);
    return normalizeMessage(data.message || data);
  } catch (e) {
    const m = state.messages.find((x) => x.id === id);
    return m ? { ...m, unread: false } : null;
  }
}

async function deleteMessage(id) {
  try { await api(`/api/message/${id}?email=${encodeURIComponent(fullEmail())}`, { method: "DELETE" }); }
  catch (e) { noteOffline(); }
  return true;
}

async function deleteAllMessages() {
  try { await api(`/api/inbox?email=${encodeURIComponent(fullEmail())}`, { method: "DELETE" }); }
  catch (e) { noteOffline(); }
  return true;
}

/* Split an "email" field from an API response into state.username / state.domain,
   persist, and re-render email + domains. Returns true if the response had a valid email. */
function applyEmailFromResponse(data) {
  const email = data && typeof data.email === "string" ? data.email.trim() : "";
  const at = email.lastIndexOf("@");
  if (at < 1 || at === email.length - 1) return false;
  state.username = email.slice(0, at).toLowerCase();
  state.domain = email.slice(at + 1).toLowerCase();
  persistEmail();
  renderEmail();
  renderDomains();
  return true;
}

/* Returns true on success, false if the real API failed (nothing is changed then). */
async function changeDomain(domain) {
  let data = null;
  try {
    data = await api("/api/domain", { method: "POST", body: JSON.stringify({ email: fullEmail(), domain }) });
  } catch (e) {
    if (API_CONFIGURED) return false; // real backend failed: don't pretend it worked
    noteOffline();
    await sleep(250);
  }
  if (!applyEmailFromResponse(data)) {
    // No email in response (or mock mode): apply the chosen domain locally
    state.domain = domain;
    persistEmail();
    renderEmail();
    renderDomains();
  }
  return true;
}

/* Send an email via the backend. Returns { ok, error }. */
async function sendEmail(to, subject, body) {
  try {
    const data = await api("/api/send", {
      method: "POST",
      body: JSON.stringify({ email: fullEmail(), to, subject, body }),
    });
    if (data && data.ok) return { ok: true };
    return { ok: false, error: data && data.error ? String(data.error) : "" };
  } catch (e) {
    const err = e && e.data && e.data.error ? String(e.data.error) : "";
    return { ok: false, error: err };
  }
}

async function extendEmail(seconds = EXTEND_SEC) {
  try { await api("/api/extend", { method: "POST", body: JSON.stringify({ email: fullEmail(), seconds }) }); }
  catch (e) { noteOffline(); }
  return true;
}

async function saveUsername(username) {
  let data = null;
  try {
    data = await api("/api/username", { method: "POST", body: JSON.stringify({ username, domain: state.domain }) });
  } catch (e) { noteOffline(); }
  if (!applyEmailFromResponse(data)) {
    // No email in response (or offline/mock): apply the chosen username locally
    state.username = username;
    persistEmail();
    renderEmail();
    renderDomains();
  }
  return true;
}

async function deleteAccount() {
  try { await api("/api/account", { method: "DELETE", body: JSON.stringify({ email: fullEmail() }) }); }
  catch (e) { noteOffline(); }
  return true;
}

/* ---------------------------------------------------------
   RENDERING
--------------------------------------------------------- */
function applyI18n() {
  document.documentElement.lang = state.lang;
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$(".lang-btn").forEach((b) => b.classList.toggle("active", b.dataset.lang === state.lang));
  renderAutoRefreshState();
  renderAutoDeleteState();
  renderDomains();
  renderMyInboxes();
  renderMessages();
  applyComposeI18n();
}

function renderEmail() {
  const e = fullEmail();
  $("#emailAddress").textContent = e;
  $("#stripEmail").textContent = e;
  $("#qrEmail").textContent = e;
  $("#usernameInput").value = state.username;
}

function unreadCount() { return state.messages.filter((m) => m.unread).length; }

function renderCounts() {
  const total = state.messages.length;
  const unread = unreadCount();
  $("#tabCount").textContent = total;
  $("#tabCount2").textContent = total;
  [$("#qaInboxBadge"), $("#navBadge")].forEach((b) => {
    b.textContent = unread;
    b.dataset.zero = unread === 0 ? "1" : "0";
  });
}

function renderDomains() {
  const html = DOMAINS.map((d) => {
    const badge = d.tag === "rec" ? `<span class="badge badge-rec">${esc(t("recommended"))}</span>`
      : d.tag === "fast" ? `<span class="badge badge-fast">${esc(t("fast"))}</span>` : "";
    return `<button class="domain-item glass ${d.name === state.domain ? "selected" : ""}" data-domain="${esc(d.name)}" role="radio" aria-checked="${d.name === state.domain}">
      <span class="radio"></span><span class="domain-name">${esc(d.name)}</span>${badge}</button>`;
  }).join("");
  $("#domainList").innerHTML = html;
}

function inboxColor(ib, remainingSec) {
  return remainingSec < 300 ? "orange" : ib.color === "orange" ? "blue" : ib.color;
}

function renderMyInboxes() {
  const list = $("#myInboxes");
  $("#inboxesCount").textContent = state.inboxes.length;
  if (!state.inboxes.length) {
    list.innerHTML = `<div class="empty-box glass"><i class="fa-regular fa-envelope"></i>${esc(t("emptyInboxes"))}</div>`;
    return;
  }
  list.innerHTML = state.inboxes.map((ib) => {
    const rem = Math.max(0, Math.ceil((ib.expiresAt - now()) / 1000));
    const c = inboxColor(ib, rem);
    return `<div class="inbox-item glass" data-ib="${ib.id}" role="button" tabindex="0">
      <div class="ii-avatar bg-${c}"><i class="fa-solid fa-envelope"></i></div>
      <div class="ii-body">
        <div class="ii-email">${esc(ib.email)}</div>
        <div class="ii-meta"><span class="ii-status">${esc(t("active"))}</span>
          <span class="ii-time c-${c}" data-ib-time="${ib.id}">${fmtTime(ib.expiresAt - now())} <small>${esc(t("minutes"))}</small></span></div>
      </div>
      <button class="ii-del" data-ib-del="${ib.id}" aria-label="Delete"><i class="fa-regular fa-trash-can"></i></button>
    </div>`;
  }).join("");
}

function renderMessages() {
  const box = $("#msgList");
  renderCounts();
  if (!state.messages.length) {
    if (state.inboxLoading) {
      // Loading state: spinner + wake-up hint, never any fake OTP
      box.innerHTML = `<div class="empty-box glass"><i class="fa-solid fa-spinner spin"></i>${esc(t("loadingInbox"))}</div>`;
    } else {
      box.innerHTML = `<div class="empty-box glass"><i class="fa-regular fa-envelope-open"></i>${esc(t("emptyInbox"))}</div>`;
    }
    return;
  }
  box.innerHTML = state.messages.map((m) => {
    const sel = m.id === state.selectedId;
    const badge = m.unread ? `<span class="msg-badge new">${esc(t("newBadge"))}</span>` : "";
    let detail = "";
    if (sel && m.otp) {
      detail = `<div class="otp-card">
        <div class="otp-verified"><i class="fa-solid fa-shield-check"></i> ${esc(t("verifiedMsg"))}</div>
        <div class="otp-code" id="otpCode">${esc(m.otp)}</div>
        <button class="otp-copy" data-copy-otp="${esc(m.otp)}"><i class="fa-regular fa-copy"></i> ${esc(t("copyOtp"))}</button>
        <div class="otp-valid"><i class="fa-regular fa-clock"></i>${esc(t("otpValid", { n: m.valid || 5 }))}</div>
        <div class="otp-foot"><button data-del-msg="${m.id}"><i class="fa-regular fa-trash-can"></i> ${esc(t("del"))}</button></div>
      </div>`;
    } else if (sel) {
      detail = `<div class="detail-card glass"><p>${esc(m.body)}</p>
        <div class="detail-actions"><button data-del-msg="${m.id}"><i class="fa-regular fa-trash-can"></i> ${esc(t("del"))}</button></div></div>`;
    }
    return `<div class="msg-wrap">
      <button class="msg-item glass ${m.unread ? "unread" : ""} ${sel ? "selected" : ""}" data-msg="${m.id}">
        <div class="msg-avatar" style="background:${esc(m.color)}"><i class="${esc(m.icon)}"></i></div>
        <div class="msg-body">
          <div class="msg-top"><span class="msg-sender">${esc(m.sender)}</span><span class="msg-time">${esc(relTime(m.ts))}</span></div>
          <div class="msg-subject">${esc(m.subject)}</div>
        </div>${badge}
      </button>${detail}</div>`;
  }).join("");
}

function renderAutoRefreshState() {
  const b = $("#autoRefreshState");
  b.textContent = state.autoRefresh ? t("on") : t("off");
  b.classList.toggle("off", !state.autoRefresh);
  $("#autoRefreshToggle").checked = state.autoRefresh;
  $("#autoRefreshToggle2").checked = state.autoRefresh;
}

function renderAutoDeleteState() {
  const s = $("#abAutoDeleteState");
  s.textContent = state.autoDelete ? "ON" : "OFF";
  s.classList.toggle("off", !state.autoDelete);
  $("#autoDeleteToggle").checked = state.autoDelete;
}

function applyTheme() {
  document.documentElement.setAttribute("data-theme", state.theme);
  $("#themeToggle i").className = state.theme === "dark" ? "fa-solid fa-sun" : "fa-solid fa-moon";
  $("#darkToggle").checked = state.theme === "dark";

  // Blend with Telegram's own theme colours when the chosen mode matches Telegram's scheme.
  const root = document.documentElement.style;
  const useTg = tg && tg.colorScheme === state.theme;
  if (!useTg) {
    // User picked the opposite of Telegram's scheme: override Telegram's vars with our palette
    const dark = state.theme === "dark";
    root.setProperty("--tg-theme-bg-color", dark ? "#0a0f1e" : "#f2f5fb");
    root.setProperty("--tg-theme-text-color", dark ? "#eef2ff" : "#0f172a");
    root.setProperty("--tg-theme-hint-color", dark ? "#93a0c0" : "#64748b");
  } else if (tg && tg.themeParams) {
    const p = tg.themeParams;
    if (p.bg_color) root.setProperty("--tg-theme-bg-color", p.bg_color);
    if (p.text_color) root.setProperty("--tg-theme-text-color", p.text_color);
    if (p.hint_color) root.setProperty("--tg-theme-hint-color", p.hint_color);
  }

  const bg = getComputedStyle(document.body).backgroundColor;
  try {
    if (tg) {
      tg.setHeaderColor && tg.setHeaderColor(rgbToHex(bg));
      tg.setBackgroundColor && tg.setBackgroundColor(rgbToHex(bg));
    }
  } catch (e) { /* older clients */ }
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", rgbToHex(bg));
}

function rgbToHex(rgb) {
  const m = rgb.match(/\d+/g);
  if (!m || m.length < 3) return "#0a0f1e";
  return "#" + m.slice(0, 3).map((n) => Number(n).toString(16).padStart(2, "0")).join("");
}

/* ---------------------------------------------------------
   NAVIGATION
--------------------------------------------------------- */
function showView(name) {
  state.view = name;
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + name));
  $$(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  window.scrollTo({ top: 0, behavior: "smooth" });
  if (tg && tg.BackButton) { name === "home" ? tg.BackButton.hide() : tg.BackButton.show(); }
  if (name === "inbox") {
    renderMessages();
    refreshInbox(true);
  }
  haptic("light");
}

/* ---------------------------------------------------------
   ACTIONS
--------------------------------------------------------- */

/* Returns true on success. On failure (real API down) it shows an error toast
   and leaves the current email, messages and timer untouched. */
async function actionNewEmail(opts = {}) {
  const btn = $("#qaNew");
  const icon = btn ? btn.querySelector("i") : null;
  btn.disabled = true;
  if (icon) icon.classList.add("spin");
  try {
    const data = await generateNewEmail(opts);
    if (!data) {
      toast(t("t_newFail"), "error");
      return false;
    }
    state.username = data.username;
    state.domain = data.domain;
    state.totalMs = data.expiresInSec * 1000;
    state.expiresAt = now() + state.totalMs;
    state.messages = [];
    state.selectedId = null;
    state.mockTick = 1; // new address starts with an empty inbox in mock mode
    persistEmail();
    renderEmail();
    renderMessages();
    renderDomains();
    tick();
    toast(t("t_new"));
    return true;
  } finally {
    btn.disabled = false;
    if (icon) icon.classList.remove("spin");
  }
}

async function actionExtend() {
  await extendEmail(EXTEND_SEC);
  state.expiresAt += EXTEND_SEC * 1000;
  state.totalMs = Math.max(state.totalMs, state.expiresAt - now());
  persistEmail();
  tick();
  toast(t("t_extended"));
}

let changingDomain = false;
async function actionChangeDomain(domain) {
  if (domain === state.domain || changingDomain) return;
  changingDomain = true;
  const list = $("#domainList");
  list.style.opacity = ".6";
  list.style.pointerEvents = "none";
  try {
    const ok = await changeDomain(domain); // updates username/domain from the API response
    if (!ok) { toast(t("t_domainFail"), "error"); return; }
    // New address => fresh inbox and fresh countdown
    state.messages = [];
    state.selectedId = null;
    state.mockTick = 1;
    state.totalMs = DEFAULT_LIFETIME_SEC * 1000;
    state.expiresAt = now() + state.totalMs;
    persistEmail();
    renderEmail();
    renderDomains();
    renderMessages();
    tick();
    toast(t("t_domain"));
  } finally {
    changingDomain = false;
    list.style.opacity = "";
    list.style.pointerEvents = "";
  }
}

function actionSwitchInbox(id) {
  const idx = state.inboxes.findIndex((i) => i.id === id);
  if (idx < 0) return;
  const picked = state.inboxes[idx];
  const [local, dom] = picked.email.split("@");
  // Current active email goes into the list; picked becomes active
  state.inboxes[idx] = { id: picked.id, email: fullEmail(), expiresAt: state.expiresAt, color: "blue" };
  state.username = local;
  state.domain = dom;
  state.expiresAt = picked.expiresAt;
  state.totalMs = Math.max(state.totalMs, picked.expiresAt - now());
  state.messages = [];
  state.selectedId = null;
  state.mockTick = 0;
  persistEmail();
  renderEmail(); renderDomains(); renderMyInboxes(); renderMessages(); tick();
  toast(t("t_switched"), "info");
}

async function refreshInbox(silent = false) {
  if (state.refreshing) return;
  state.refreshing = true;
  state.inboxLoading = true;
  // Show the loading state right away when there is nothing else to show
  if (!state.messages.length) renderMessages();
  const icons = [$("#refreshBtn i"), $(".auto-note .an-text i")];
  icons.forEach((i) => i && i.classList.add("spin"));
  try {
    const before = new Set(state.messages.map((m) => m.id));
    const list = await fetchInbox();

    if (!lastInboxOk) {
      // Server unreachable / waking up: keep whatever we already have, show no fake data
      return;
    }

    const added = list.filter((m) => !before.has(m.id));
    state.messages = list;
    if (!state.selectedId || !list.find((m) => m.id === state.selectedId)) {
      const firstOtp = list.find((m) => m.otp);
      state.selectedId = firstOtp ? firstOtp.id : (list[0] ? list[0].id : null);
    }
    state.inboxLoading = false;
    renderMessages();
    if (added.length && before.size && state.sound) {
      toast(t("t_newMsg"), "info");
    } else if (!silent) {
      toast(t("t_refreshed"), "info");
    }
  } finally {
    state.refreshing = false;
    state.inboxLoading = false;
    renderMessages(); // clears the loading state (also covers the failure path)
    setTimeout(() => icons.forEach((i) => i && i.classList.remove("spin")), 700);
  }
}

async function selectMessage(id) {
  state.selectedId = state.selectedId === id ? null : id;
  const m = state.messages.find((x) => x.id === id);
  if (m && m.unread && state.selectedId === id) {
    const updated = await readMessage(id);
    if (updated) {
      const i = state.messages.findIndex((x) => x.id === id);
      if (i >= 0) state.messages[i] = { ...state.messages[i], ...updated, unread: false };
    }
  }
  renderMessages();
}

async function actionDeleteMessage(id) {
  await deleteMessage(id);
  state.messages = state.messages.filter((m) => m.id !== id);
  if (state.selectedId === id) state.selectedId = null;
  renderMessages();
  toast(t("t_deleted"));
}

function actionDeleteAll() {
  if (!state.messages.length) { toast(t("t_empty"), "info"); return; }
  showConfirm(t("c_allTitle"), t("c_allText"), async () => {
    await deleteAllMessages();
    state.messages = [];
    state.selectedId = null;
    renderMessages();
    toast(t("t_allDeleted"));
  });
}

function actionForward() {
  const m = state.messages.find((x) => x.id === state.selectedId) || state.messages[0];
  const text = m
    ? `${m.sender}: ${m.subject}${m.otp ? "\nOTP: " + m.otp : ""}\n— ${fullEmail()}`
    : `${t("fwdText")}: ${fullEmail()}`;
  toast(t("t_forwarded"), "info");
  const url = "https://t.me/share/url?url=" + encodeURIComponent(" ") + "&text=" + encodeURIComponent(text);
  if (tg && tg.openTelegramLink) tg.openTelegramLink(url);
  else if (navigator.share) navigator.share({ text }).catch(() => {});
  else copyText(text);
}

function actionDeleteAccount() {
  showConfirm(t("c_accTitle"), t("c_accText"), async () => {
    await deleteAccount();
    state.inboxes = [];
    state.messages = [];
    state.selectedId = null;
    const ok = await actionNewEmail();
    if (ok) toast(t("t_accDeleted"));
    showView("home");
  });
}

async function actionSaveUsername() {
  const v = $("#usernameInput").value.trim().toLowerCase();
  if (!/^[a-z0-9._]{3,24}$/.test(v)) { toast(t("t_invalid"), "error"); return; }
  await saveUsername(v); // updates state (from API email if returned), persists and re-renders
  state.messages = [];
  state.selectedId = null;
  renderEmail(); renderMessages();
  toast(t("t_saved"));
}

function setLang(lang) {
  state.lang = lang;
  set("lang", lang);
  applyI18n();
  renderEmail();
}

function openQr() {
  const box = $("#qrcode");
  box.innerHTML = "";
  try {
    new QRCode(box, { text: fullEmail(), width: 200, height: 200, colorDark: "#0f172a", colorLight: "#ffffff", correctLevel: QRCode.CorrectLevel.M });
  } catch (e) {
    box.textContent = fullEmail();
  }
  $("#qrEmail").textContent = fullEmail();
  openModal("qrModal");
}

/* ---------------------------------------------------------
   COMPOSE / SEND EMAIL
   The modal, its styles and the two entry buttons (Home card +
   Inbox button) are injected from here, so index.html / style.css
   keep working unchanged.
--------------------------------------------------------- */
const COMPOSE_CSS = `
.cmp-modal{position:fixed;inset:0;z-index:1200;display:flex;align-items:flex-end;justify-content:center;visibility:hidden;pointer-events:none}
.cmp-modal.open{visibility:visible;pointer-events:auto}
.cmp-backdrop{position:absolute;inset:0;background:rgba(3,7,18,.55);-webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px);opacity:0;transition:opacity .25s ease}
.cmp-modal.open .cmp-backdrop{opacity:1}
.cmp-sheet{--cmp-bg:rgba(18,25,48,.93);--cmp-border:rgba(255,255,255,.12);--cmp-text:#eef2ff;--cmp-hint:#93a0c0;--cmp-field:rgba(255,255,255,.06);
  position:relative;width:100%;max-width:520px;max-height:92vh;overflow-y:auto;padding:10px 18px calc(18px + env(safe-area-inset-bottom));
  border-radius:26px 26px 0 0;background:var(--cmp-bg);border:1px solid var(--cmp-border);border-bottom:0;color:var(--cmp-text);
  -webkit-backdrop-filter:blur(24px) saturate(160%);backdrop-filter:blur(24px) saturate(160%);box-shadow:0 -20px 60px rgba(0,0,0,.45);
  transform:translateY(100%);transition:transform .3s cubic-bezier(.2,.8,.2,1)}
:root[data-theme="light"] .cmp-sheet{--cmp-bg:rgba(255,255,255,.95);--cmp-border:rgba(15,23,42,.1);--cmp-text:#0f172a;--cmp-hint:#64748b;--cmp-field:rgba(15,23,42,.05);box-shadow:0 -20px 60px rgba(15,23,42,.18)}
.cmp-modal.open .cmp-sheet{transform:translateY(0)}
.cmp-grab{width:42px;height:4px;border-radius:4px;background:var(--cmp-border);margin:0 auto 12px}
.cmp-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}
.cmp-title{display:flex;align-items:center;gap:10px;font-size:18px;font-weight:700}
.cmp-title i{width:36px;height:36px;border-radius:12px;display:grid;place-items:center;color:#fff;font-size:15px;background:linear-gradient(135deg,#3b82f6,#6366f1);box-shadow:0 6px 18px rgba(59,130,246,.35)}
.cmp-x{width:34px;height:34px;border:0;border-radius:50%;background:var(--cmp-field);color:var(--cmp-hint);cursor:pointer;font-size:15px}
.cmp-field{display:block;margin-bottom:12px}
.cmp-field>span{display:block;font-size:12px;font-weight:600;color:var(--cmp-hint);margin:0 0 6px 4px}
.cmp-field input,.cmp-field textarea{width:100%;box-sizing:border-box;padding:13px 14px;border-radius:14px;border:1px solid var(--cmp-border);background:var(--cmp-field);color:var(--cmp-text);font:inherit;font-size:16px;outline:none;transition:border-color .2s,box-shadow .2s}
.cmp-field input:focus,.cmp-field textarea:focus{border-color:#3b82f6;box-shadow:0 0 0 3px rgba(59,130,246,.22)}
.cmp-field input[readonly]{opacity:.75}
.cmp-field textarea{min-height:140px;resize:none;line-height:1.5}
.cmp-note{font-size:12px;color:var(--cmp-hint);margin:2px 4px 14px;display:flex;gap:6px;align-items:center}
.cmp-actions{display:flex;gap:10px}
.cmp-btn{flex:1;display:flex;align-items:center;justify-content:center;gap:8px;padding:14px;border-radius:16px;border:1px solid var(--cmp-border);font:inherit;font-weight:700;font-size:15px;cursor:pointer;transition:transform .15s,opacity .2s}
.cmp-btn:active{transform:scale(.97)}
.cmp-btn.ghost{background:var(--cmp-field);color:var(--cmp-text)}
.cmp-btn.primary{flex:1.6;border:0;color:#fff;background:linear-gradient(135deg,#3b82f6,#6366f1);box-shadow:0 8px 22px rgba(59,130,246,.4)}
.cmp-btn:disabled{opacity:.65;cursor:default}
.cmp-inline-btn{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;box-sizing:border-box;margin:0 0 12px;padding:14px;border:0;border-radius:16px;color:#fff;font:inherit;font-weight:700;font-size:15px;cursor:pointer;background:linear-gradient(135deg,#3b82f6,#6366f1);box-shadow:0 8px 22px rgba(59,130,246,.35);transition:transform .15s}
.cmp-inline-btn:active{transform:scale(.98)}
.cmp-qa-wide{grid-column:1 / -1;flex:1 1 100%;width:100%;box-sizing:border-box}
`;

let composeSending = false;

function injectCompose() {
  if ($("#composeModal")) return;

  const style = document.createElement("style");
  style.id = "composeStyles";
  style.textContent = COMPOSE_CSS;
  document.head.appendChild(style);

  const modal = document.createElement("div");
  modal.className = "cmp-modal";
  modal.id = "composeModal";
  modal.setAttribute("aria-hidden", "true");
  modal.innerHTML = `
    <div class="cmp-backdrop" data-cmp-close></div>
    <div class="cmp-sheet" role="dialog" aria-modal="true">
      <div class="cmp-grab"></div>
      <div class="cmp-head">
        <div class="cmp-title"><i class="fa-solid fa-paper-plane"></i><span data-i18n="cmpTitle"></span></div>
        <button type="button" class="cmp-x" data-cmp-close aria-label="Close"><i class="fa-solid fa-xmark"></i></button>
      </div>
      <label class="cmp-field"><span data-i18n="cmpFrom"></span><input id="cmpFrom" type="text" readonly></label>
      <label class="cmp-field"><span data-i18n="cmpTo"></span><input id="cmpTo" type="email" inputmode="email" autocomplete="off" autocapitalize="off" spellcheck="false"></label>
      <label class="cmp-field"><span data-i18n="cmpSubject"></span><input id="cmpSubject" type="text" autocomplete="off"></label>
      <label class="cmp-field"><span data-i18n="cmpBody"></span><textarea id="cmpBody"></textarea></label>
      <div class="cmp-note"><i class="fa-regular fa-circle-question"></i><span data-i18n="cmpNote"></span></div>
      <div class="cmp-actions">
        <button type="button" class="cmp-btn ghost" id="cmpCancel" data-cmp-close data-i18n="cancel"></button>
        <button type="button" class="cmp-btn primary" id="cmpSend"><i class="fa-solid fa-paper-plane"></i><span id="cmpSendLabel" data-i18n="cmpSend"></span></button>
      </div>
    </div>`;
  document.body.appendChild(modal);

  // Inbox view: primary Compose button just above the bottom action row
  const fwd = $("#forwardBtn");
  if (fwd && fwd.parentNode && fwd.parentNode.parentNode) {
    const b = document.createElement("button");
    b.type = "button";
    b.id = "composeBtn";
    b.className = "cmp-inline-btn";
    b.innerHTML = `<i class="fa-solid fa-paper-plane"></i><span data-i18n="cmpBtn"></span>`;
    fwd.parentNode.parentNode.insertBefore(b, fwd.parentNode);
    b.addEventListener("click", openCompose);
  }

  // Home view: 5th full-width quick-action card (cloned from an existing one to match its look)
  const qaSettings = $("#qaSettings");
  if (qaSettings && qaSettings.parentNode) {
    const card = qaSettings.cloneNode(true);
    card.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id"));
    card.id = "qaCompose";
    card.classList.add("cmp-qa-wide");
    const labels = card.querySelectorAll("[data-i18n]");
    if (labels[0]) labels[0].setAttribute("data-i18n", "qaCompose");
    if (labels[1]) labels[1].setAttribute("data-i18n", "qaComposeSub");
    const ic = card.querySelector("i");
    if (ic) ic.className = "fa-solid fa-paper-plane";
    qaSettings.parentNode.insertBefore(card, qaSettings.nextSibling);
    card.addEventListener("click", openCompose);
  }

  // Modal events
  modal.addEventListener("click", (e) => { if (e.target.closest("[data-cmp-close]")) closeCompose(); });
  $("#cmpSend").addEventListener("click", actionSendEmail);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeCompose(); });
}

function applyComposeI18n() {
  if (!$("#composeModal")) return;
  [["cmpTo", "cmpToPh"], ["cmpSubject", "cmpSubjectPh"], ["cmpBody", "cmpBodyPh"]].forEach(([id, key]) => {
    const el = $("#" + id);
    if (el) el.placeholder = t(key);
  });
  if (composeSending) $("#cmpSendLabel").textContent = t("cmpSending");
}

function openCompose() {
  const m = $("#composeModal");
  if (!m) return;
  $("#cmpFrom").value = fullEmail();
  m.classList.add("open");
  m.setAttribute("aria-hidden", "false");
  haptic("light");
  if (!$("#cmpTo").value) setTimeout(() => { try { $("#cmpTo").focus(); } catch (e) { /* ignore */ } }, 320);
}

function closeCompose() {
  const m = $("#composeModal");
  if (!m || composeSending || !m.classList.contains("open")) return;
  m.classList.remove("open");
  m.setAttribute("aria-hidden", "true");
  try { document.activeElement && document.activeElement.blur(); } catch (e) { /* ignore */ }
}

function setComposeSending(on) {
  composeSending = on;
  const btn = $("#cmpSend");
  btn.disabled = on;
  $("#cmpCancel").disabled = on;
  btn.querySelector("i").className = on ? "fa-solid fa-spinner spin" : "fa-solid fa-paper-plane";
  $("#cmpSendLabel").textContent = on ? t("cmpSending") : t("cmpSend");
}

async function actionSendEmail() {
  if (composeSending) return;
  const to = $("#cmpTo").value.trim();
  const subject = $("#cmpSubject").value.trim();
  const body = $("#cmpBody").value.trim();

  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(to)) { toast(t("t_noTo"), "error"); return; }
  if (!subject) { toast(t("t_noSubject"), "error"); return; }
  if (!body) { toast(t("t_noBody"), "error"); return; }

  setComposeSending(true);
  let res;
  try {
    res = await sendEmail(to, subject, body);
  } finally {
    setComposeSending(false);
  }

  if (res.ok) {
    closeCompose();
    $("#cmpTo").value = "";
    $("#cmpSubject").value = "";
    $("#cmpBody").value = "";
    toast(t("t_sent"));
  } else {
    const detail = res.error ? ": " + res.error.slice(0, 80) : "";
    toast(t("t_sendFail") + detail, "error");
  }
}

/* ---------------------------------------------------------
   TIMERS
--------------------------------------------------------- */
function tick() {
  const remaining = state.expiresAt - now();
  const cd = $("#countdown");
  cd.textContent = fmtTime(remaining);
  const banner = $("#expiryBanner");
  const sec = remaining / 1000;
  banner.classList.toggle("warn", sec <= 300 && sec > 60);
  banner.classList.toggle("danger", sec <= 60);
  const pct = Math.max(0, Math.min(100, (remaining / state.totalMs) * 100));
  const bar = $("#progressBar");
  bar.style.width = pct + "%";
  bar.style.background = sec <= 60 ? "var(--red)" : sec <= 300 ? "var(--orange)" : "";

  if (remaining <= 0) onExpired();

  // Update other inboxes in place (no re-render, keeps taps smooth)
  let removed = false;
  state.inboxes.forEach((ib) => {
    const rem = ib.expiresAt - now();
    if (rem <= 0) { removed = true; return; }
    const el = document.querySelector(`[data-ib-time="${ib.id}"]`);
    if (el) {
      const c = inboxColor(ib, rem / 1000);
      el.className = `ii-time c-${c}`;
      el.innerHTML = `${fmtTime(rem)} <small>${esc(t("minutes"))}</small>`;
    }
  });
  if (removed) {
    state.inboxes = state.inboxes.filter((ib) => ib.expiresAt > now());
    renderMyInboxes();
  }
}

let expiring = false;
let nextExpireAttempt = 0;
async function onExpired() {
  if (expiring || now() < nextExpireAttempt) return;
  expiring = true;
  try {
    const ok = await actionNewEmail({ domain: state.domain });
    if (ok) {
      toast(t("t_expired"), "info");
    } else {
      // Backend unavailable: back off instead of retrying every second
      nextExpireAttempt = now() + EXPIRE_RETRY_GAP_MS;
    }
  } finally {
    expiring = false;
  }
}

let refreshTimer;
function startAutoRefresh() {
  clearInterval(refreshTimer);
  if (!state.autoRefresh) return;
  refreshTimer = setInterval(() => {
    if (document.hidden) return;
    if (state.view === "inbox") refreshInbox(true);
  }, AUTO_REFRESH_MS);
}

function setAutoRefresh(on) {
  state.autoRefresh = on;
  set("autoRefresh", on);
  renderAutoRefreshState();
  startAutoRefresh();
}

function setAutoDelete(on) {
  state.autoDelete = on;
  set("autoDelete", on);
  renderAutoDeleteState();
}

/* ---------------------------------------------------------
   EVENTS
--------------------------------------------------------- */
function bindEvents() {
  // Language
  $$(".lang-btn").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));
  $("#abLang").addEventListener("click", () => setLang(state.lang === "bn" ? "en" : "bn"));

  // Theme
  const toggleTheme = (dark) => {
    state.theme = dark === undefined ? (state.theme === "dark" ? "light" : "dark") : (dark ? "dark" : "light");
    set("theme", state.theme);
    applyTheme();
  };
  $("#themeToggle").addEventListener("click", () => toggleTheme());
  $("#darkToggle").addEventListener("change", (e) => toggleTheme(e.target.checked));

  // Navigation
  $$(".nav-btn").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
  $$("[data-goto]").forEach((b) => b.addEventListener("click", () => showView(b.dataset.goto)));
  if (tg && tg.BackButton) tg.BackButton.onClick(() => showView("home"));

  // Home
  $("#copyEmailBtn").addEventListener("click", async () => { (await copyText(fullEmail())) ? toast(t("t_copied")) : toast("Copy failed", "error"); });
  $("#qrBtn").addEventListener("click", openQr);
  $("#extendBtn").addEventListener("click", actionExtend);
  $("#qaNew").addEventListener("click", () => actionNewEmail());
  $("#qaInbox").addEventListener("click", () => showView("inbox"));
  $("#qaDomain").addEventListener("click", () => showView("domains"));
  $("#qaSettings").addEventListener("click", () => showView("settings"));

  // Domains
  $("#domainList").addEventListener("click", (e) => {
    const b = e.target.closest("[data-domain]");
    if (b) actionChangeDomain(b.dataset.domain);
  });
  $("#myInboxes").addEventListener("click", (e) => {
    const del = e.target.closest("[data-ib-del]");
    if (del) {
      e.stopPropagation();
      state.inboxes = state.inboxes.filter((i) => i.id !== del.dataset.ibDel);
      renderMyInboxes();
      return;
    }
    const row = e.target.closest("[data-ib]");
    if (row) actionSwitchInbox(row.dataset.ib);
  });
  $("#abCustom").addEventListener("click", () => { showView("settings"); setTimeout(() => $("#usernameInput").focus(), 350); });
  $("#abExtend").addEventListener("click", actionExtend);
  $("#abAutoDelete").addEventListener("click", () => setAutoDelete(!state.autoDelete));
  $("#abDelete").addEventListener("click", actionDeleteAccount);

  // Inbox
  $("#msgList").addEventListener("click", async (e) => {
    const otpBtn = e.target.closest("[data-copy-otp]");
    if (otpBtn) { (await copyText(otpBtn.dataset.copyOtp)) ? toast(t("t_otpCopied")) : toast("Copy failed", "error"); return; }
    const del = e.target.closest("[data-del-msg]");
    if (del) { actionDeleteMessage(del.dataset.delMsg); return; }
    const item = e.target.closest("[data-msg]");
    if (item) selectMessage(item.dataset.msg);
  });
  $("#autoRefreshToggle").addEventListener("change", (e) => setAutoRefresh(e.target.checked));
  $("#autoRefreshToggle2").addEventListener("change", (e) => setAutoRefresh(e.target.checked));
  $("#refreshBtn").addEventListener("click", () => refreshInbox(false));
  $("#deleteAllBtn").addEventListener("click", actionDeleteAll);
  $("#forwardBtn").addEventListener("click", actionForward);

  // Settings
  $("#saveUsernameBtn").addEventListener("click", actionSaveUsername);
  $("#usernameInput").addEventListener("keydown", (e) => { if (e.key === "Enter") actionSaveUsername(); });
  $("#autoDeleteToggle").addEventListener("change", (e) => setAutoDelete(e.target.checked));
  $("#soundToggle").addEventListener("change", (e) => { state.sound = e.target.checked; set("sound", state.sound); });
  $("#deleteAccountBtn").addEventListener("click", actionDeleteAccount);

  // QR modal
  $("#qrCopyBtn").addEventListener("click", async () => { (await copyText(fullEmail())) ? toast(t("t_copied")) : toast("Copy failed", "error"); });

  // Generic modal close
  $$(".modal").forEach((m) => m.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeModal(m.id); }));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") $$(".modal.open").forEach((m) => closeModal(m.id)); });

  // Telegram theme change
  if (tg && tg.onEvent) tg.onEvent("themeChanged", () => applyTheme());
  document.addEventListener("visibilitychange", () => { if (!document.hidden && state.view === "inbox") refreshInbox(true); });
}

/* ---------------------------------------------------------
   INIT
--------------------------------------------------------- */
async function init() {
  // Restore preferences
  // Language: saved choice wins; otherwise follow the Telegram user's language
  const savedLang = get("lang", null);
  if (savedLang === "bn" || savedLang === "en") {
    state.lang = savedLang;
  } else {
    const code = tg?.initDataUnsafe?.user?.language_code;
    state.lang = (typeof code === "string" && code.toLowerCase().startsWith("en")) ? "en" : "bn";
  }

  // Restore the temporary email identity before rendering/refreshing
  const savedUser = get("username", null);
  const savedDomain = get("domain", null);
  const savedExpires = get("expiresAt", null);
  if (typeof savedUser === "string" && savedUser && typeof savedDomain === "string" && savedDomain) {
    state.username = savedUser;
    // Old/unsupported domains (e.g. sharklasers.com) fall back to the default short domain
    state.domain = DOMAINS.some((d) => d.name === savedDomain) ? savedDomain : DOMAINS[0].name;
    if (typeof savedExpires === "number" && isFinite(savedExpires)) {
      state.expiresAt = savedExpires;
      state.totalMs = Math.max(DEFAULT_LIFETIME_SEC * 1000, savedExpires - now());
    }
    state.mockTick = 0;
  }

  state.theme = get("theme", state.theme);
  state.autoRefresh = get("autoRefresh", true);
  state.autoDelete = get("autoDelete", true);
  state.sound = get("sound", true);
  $("#soundToggle").checked = state.sound;

  persistEmail(); // save the initial identity so reopening keeps the same address

  applyTheme();
  injectCompose();
  bindEvents();
  applyI18n();
  renderEmail();
  tick();
  setInterval(tick, 1000);
  startAutoRefresh();

  // Initial inbox load (shows a loading state while the backend wakes up)
  await refreshInbox(true);
}

document.addEventListener("DOMContentLoaded", init);
