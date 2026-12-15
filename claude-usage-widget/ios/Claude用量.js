// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: pink; icon-glyph: book-open;

/*
 * CLAUDE_USAGE_WIDGET
 * Claude 用量小工具 for Scriptable
 *
 * 資料：電腦端 exporter/export_usage.py 每 5 分鐘寫入 iCloud 的 claude-usage.json。
 * 主題：hand 日系繪本手帳（預設）／mochi 奶油療癒／pixel 復古電子寵物／ios 原生極簡／glass iOS 玻璃
 * 設定：小工具「Parameter」欄位，例如 theme=pixel, palette=sakura, display=remaining
 *       舊版寫法（空白／可愛／像素）仍然有效。
 * 在 Scriptable App 內直接執行 → 開啟預覽與設定選單。
 */

// ============================================================
// 1. 常數
// ============================================================
const VERSION = "2.3.0";
const DATA_FILE = "claude-usage.json";
const CACHE_FILE = "claude-usage-cache.json";
const SCRIPT_MARK = "CLAUDE_USAGE_WIDGET";
const RAW_BASE = "https://raw.githubusercontent.com/karta353962-dot/quanquan";
const SCRIPT_PATH = "claude-usage-widget/ios/Claude%E7%94%A8%E9%87%8F.js";
// 依序嘗試：main（長期）→ 開發分支（備援）
const UPDATE_URLS = [
  `${RAW_BASE}/main/${SCRIPT_PATH}`,
  `${RAW_BASE}/claude/dazzling-mccarthy-cf664w/${SCRIPT_PATH}`,
];
const TAP_URL = "https://claude.ai/settings/usage";
const REFRESH_MIN = 5;
const MIN = 60 * 1000, HOUR = 60 * MIN, DAY = 24 * HOUR;

// ============================================================
// 2. 共用小工具
// ============================================================
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const isNum = (v) => typeof v === "number" && isFinite(v);
function toNum(v, d = 0) {
  const n = typeof v === "string" && v.trim() !== "" ? Number(v) : v;
  return isNum(n) ? n : d;
}
function fmt(n) {
  n = toNum(n);
  const a = Math.abs(n);
  const f = (x) => (Math.abs(x) >= 100 ? x.toFixed(0) : x.toFixed(1).replace(/\.0$/, ""));
  if (a >= 1e9) return f(n / 1e9) + "B";
  if (a >= 1e6) return f(n / 1e6) + "M";
  if (a >= 1e3) return f(n / 1e3) + "K";
  return String(Math.round(n));
}
const fmtMoney = (n) => { n = toNum(n); return n >= 100 ? `$${n.toFixed(0)}` : `$${n.toFixed(2)}`; };
// 百分比文字：不誇大（99.6% → 99%，0.4% → 1%），只有真正 0 / 100 才顯示 0 / 100
function pctNum(v) {
  if (!isNum(v)) return null;
  if (v <= 0) return 0;
  if (v >= 100) return 100;
  return clamp(Math.round(v), 1, 99);
}
const pctText = (v) => (isNum(v) ? `${pctNum(v)}%` : "—");
function modelName(name) {
  const s = String(name || "").replace(/^claude-/i, "").replace(/-\d{8}$/, "");
  const parts = s.split("-");
  const fam = parts.find((t) => /[a-z]/i.test(t)) || s;
  const ver = parts.filter((t) => /^\d+$/.test(t)).join(".");
  const out = fam.charAt(0).toUpperCase() + fam.slice(1) + (ver ? " " + ver : "");
  return out.length > 14 ? out.slice(0, 13) + "…" : out;
}
function rng(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ============================================================
// 3. 參數
// ============================================================
const SEASONS = ["spring", "summer", "autumn", "winter", "xmas", "newyear"];
const DEFAULTS = {
  theme: "hand", palette: "default", mode: "auto", display: "auto", mascot: "on",
  season: "auto", chart: "30d", compact: false, limit: "5h",
};
const THEME_ALIAS = {
  hand: "hand", diary: "hand", japanese: "hand", "手繪": "hand", "手帳": "hand", "日系": "hand",
  mochi: "mochi", cute: "mochi", "可愛": "mochi", "麻糬": "mochi", "療癒": "mochi",
  pixel: "pixel", game: "pixel", quest: "pixel", "像素": "pixel", "遊戲": "pixel",
  ios: "ios", pure: "ios", minimal: "ios", native: "ios", "極簡": "ios", "原生": "ios",
  glass: "glass", liquid: "glass", "玻璃": "glass",
};
const OFF_RE = /^(off|none|no|false|0|關|關閉|無)$/;
function parseParams(raw) {
  const p = { ...DEFAULTS };
  const s = String(raw || "").trim().replace(/\s*[=:：]\s*/g, "=");
  if (!s) return p;
  for (const tk of s.split(/[,;&\n，；、\s]+/).filter(Boolean)) {
    const kv = tk.match(/^([A-Za-z]+)=(.+)$/);
    if (!kv) { // 舊版：整段只寫「可愛」「像素」等
      const t = THEME_ALIAS[tk.toLowerCase()] || THEME_ALIAS[tk];
      if (t) p.theme = t;
      continue;
    }
    const key = kv[1].toLowerCase(), v = kv[2].trim().toLowerCase();
    if (key === "theme" || key === "style") p.theme = THEME_ALIAS[v] || THEME_ALIAS[kv[2].trim()] || p.theme;
    else if (key === "palette" || key === "color") p.palette = v;
    else if (key === "mode" || key === "appearance")
      p.mode = { light: "light", dark: "dark", "淺色": "light", "深色": "dark" }[v] || "auto";
    else if (key === "display" || key === "show")
      p.display = { used: "used", "已用": "used", remaining: "remaining", remain: "remaining", left: "remaining", "剩餘": "remaining" }[v] || "auto";
    else if (key === "mascot" || key === "character") p.mascot = OFF_RE.test(v) ? "off" : "on";
    else if (key === "season") p.season = SEASONS.includes(v) ? v : OFF_RE.test(v) ? "off" : "auto";
    else if (key === "chart") p.chart = { 7: "7d", "7d": "7d", 30: "30d", "30d": "30d", both: "both", all: "both" }[v] || "30d";
    else if (key === "compact") p.compact = /^(true|1|yes|on|是)$/.test(v);
    else if (key === "limit" || key === "quota") p.limit = /^(week|weekly|w|週|每週)$/.test(v) ? "week" : "5h";
  }
  return p;
}
function paramString(p) {
  const out = [`theme=${p.theme}`];
  for (const k of ["palette", "mode", "display", "mascot", "season", "chart", "limit"])
    if (p[k] !== DEFAULTS[k]) out.push(`${k}=${p[k]}`);
  if (p.compact) out.push("compact=true");
  return out.join(", ");
}

// ============================================================
// 4. 日期與時間（使用裝置時區，台灣為 UTC+8）
// ============================================================
const WEEK = ["日", "一", "二", "三", "四", "五", "六"];
const MONTHS = { jan: 0, feb: 1, mar: 2, apr: 3, may: 4, jun: 5, jul: 6, aug: 7, sep: 8, oct: 9, nov: 10, dec: 11 };
const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const dayDiff = (d, now) => Math.round((startOfDay(d) - startOfDay(now)) / DAY);
const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function partOfDay(h) { return h < 5 ? "凌晨" : h < 11 ? "早上" : h < 13 ? "中午" : h < 18 ? "下午" : "晚上"; }
function clock(d, tight = false) {
  const h = d.getHours(), m = String(d.getMinutes()).padStart(2, "0");
  return `${partOfDay(h)}${tight ? "" : " "}${h % 12 || 12}:${m}`;
}
function dateLabel(d, now) {
  const dd = dayDiff(d, now);
  if (dd === 0) return "今天";
  if (dd === 1) return "明天";
  if (dd === -1) return "昨天";
  const y = d.getFullYear() !== now.getFullYear() ? `${d.getFullYear()}/` : "";
  return `${y}${d.getMonth() + 1}/${d.getDate()}（${WEEK[d.getDay()]}）`;
}
function dateShort(d, now) {
  const dd = dayDiff(d, now);
  if (dd === 0) return "今天";
  if (dd === 1) return "明天";
  const y = d.getFullYear() !== now.getFullYear() ? `${String(d.getFullYear()).slice(2)}/` : "";
  return `${y}${d.getMonth() + 1}/${d.getDate()}`;
}
function durText(ms) {
  const m = Math.max(1, Math.ceil(ms / MIN));
  if (m < 60) return `${m} 分鐘`;
  const h = Math.floor(m / 60), mm = m % 60;
  if (h < 24) return mm ? `${h} 小時 ${mm} 分` : `${h} 小時`;
  const d = Math.floor(h / 24), hh = h % 24;
  return hh ? `${d} 天 ${hh} 小時` : `${d} 天`;
}
function durShort(ms) {
  const m = Math.max(1, Math.ceil(ms / MIN));
  if (m < 60) return `${m}分`;
  const h = Math.floor(m / 60), mm = m % 60;
  if (h < 24) return mm ? `${h}時${mm}分` : `${h}小時`;
  const d = Math.floor(h / 24), hh = h % 24;
  return hh ? `${d}天${hh}時` : `${d}天`;
}
function agoDur(min) {
  if (min < 60) return `${Math.max(1, Math.round(min))} 分鐘`;
  if (min < 60 * 24) return `${Math.round(min / 60)} 小時`;
  return `${Math.round(min / 1440)} 天`;
}
function agoShort(min) {
  if (min < 60) return `${Math.max(1, Math.round(min))}分前`;
  if (min < 60 * 24) return `${Math.round(min / 60)}時前`;
  return `${Math.round(min / 1440)}天前`;
}
// 舊版 JSON 沒有 resets_at 時，從 "Nov 29, 4:50pm (Etc/GMT-8)" 這類文字推算
function parseResetString(s, ref) {
  if (typeof s !== "string" || !s.trim()) return null;
  let tz = null; // 與 UTC 的小時差
  const tzm = s.match(/\(([^)]+)\)/);
  if (tzm) {
    const g = tzm[1].trim().match(/^Etc\/GMT([+-])(\d{1,2})$/i);
    if (g) tz = (g[1] === "-" ? 1 : -1) * parseInt(g[2], 10);
    else if (/^(UTC|GMT|Etc\/UTC)$/i.test(tzm[1].trim())) tz = 0;
  }
  const body = s.replace(/\([^)]*\)/g, " ");
  const tm = body.match(/(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?/i);
  if (!tm) return null;
  const h = (parseInt(tm[1], 10) % 12) + (tm[3].toLowerCase() === "p" ? 12 : 0);
  const mi = tm[2] ? parseInt(tm[2], 10) : 0;
  const build = (y, mo, d) => (tz === null ? new Date(y, mo, d, h, mi, 0) : new Date(Date.UTC(y, mo, d, h, mi) - tz * HOUR));
  let ry, rm, rd;
  if (tz === null) { ry = ref.getFullYear(); rm = ref.getMonth(); rd = ref.getDate(); }
  else { const r = new Date(ref.getTime() + tz * HOUR); ry = r.getUTCFullYear(); rm = r.getUTCMonth(); rd = r.getUTCDate(); }
  const dm = body.match(/\b([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})\b/);
  let out;
  if (dm && MONTHS[dm[1].toLowerCase()] !== undefined) {
    const mo = MONTHS[dm[1].toLowerCase()], d = parseInt(dm[2], 10);
    out = build(ry, mo, d);
    if (out.getTime() < ref.getTime() - 2 * DAY) out = build(ry + 1, mo, d); // 跨年
  } else {
    out = build(ry, rm, rd);
    if (out.getTime() < ref.getTime() - MIN) out = new Date(out.getTime() + DAY); // 只有時間且已過 → 明天
  }
  return isNaN(out.getTime()) ? null : out;
}

// ============================================================
// 5. 資料讀取、快取與正規化
// ============================================================
function safeFM(kind) {
  try { return kind === "icloud" ? FileManager.iCloud() : FileManager.local(); } catch (e) { return null; }
}
const TIMEOUT = { timeout: true };
function withTimeout(promise, ms) {
  if (typeof Timer === "undefined") return promise;
  return Promise.race([promise, new Promise((res) => Timer.schedule(ms, false, () => res(TIMEOUT)))]);
}
const normKind = (k) => { k = String(k || "").toLowerCase(); return /session|5h|five|hour/.test(k) ? "session" : /week/.test(k) ? "week" : null; };
function bucket(x) {
  x = x && typeof x === "object" ? x : {};
  const o = {
    input: toNum(x.input), output: toNum(x.output), cache_write: toNum(x.cache_write),
    cache_read: toNum(x.cache_read), replies: toNum(x.replies), cost: toNum(x.cost),
  };
  o.tokens = isNum(x.tokens) ? x.tokens : o.input + o.output + o.cache_write + o.cache_read;
  return o;
}
function normalize(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Error("not an object");
  const gen = raw.generated ? new Date(raw.generated) : null;
  const generated = gen && !isNaN(gen.getTime()) ? gen : null;
  const ref = generated || new Date();
  const limits = {};
  (Array.isArray(raw.limits) ? raw.limits : []).forEach((l) => {
    if (!l || typeof l !== "object") return;
    const kind = normKind(l.kind);
    if (!kind || limits[kind]) return; // 依 kind 辨識，不依賴陣列順序
    const pct = toNum(l.percent, NaN);
    const at = l.resets_at ? new Date(l.resets_at) : null;
    limits[kind] = {
      kind, valid: isNum(pct), anomaly: isNum(pct) && (pct < 0 || pct > 100),
      used: isNum(pct) ? clamp(pct, 0, 100) : null,
      resetAt: at && !isNaN(at.getTime()) ? at : parseResetString(l.resets, ref),
      resetText: typeof l.resets === "string" ? l.resets : "",
    };
  });
  const daily = (Array.isArray(raw.daily) ? raw.daily : [])
    .filter((d) => d && typeof d.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(d.date))
    .map((d) => ({ date: d.date, tokens: Math.max(0, toNum(d.tokens)), output: toNum(d.output), replies: toNum(d.replies) }));
  const models = (Array.isArray(raw.models) ? raw.models : [])
    .filter((m) => m && m.name)
    .map((m) => ({ name: String(m.name), tokens: Math.max(0, toNum(m.tokens)), cost: toNum(m.cost) }))
    .sort((a, b) => b.tokens - a.tokens);
  const la = raw.limits_fetched ? new Date(raw.limits_fetched) : null;
  return {
    generated, today: bucket(raw.today), last30: bucket(raw.last30), daily, models, limits,
    limitsAt: la && !isNaN(la.getTime()) ? la : null, limitsStale: raw.limits_stale === true,
  };
}
// 資料夾裡所有的用量檔：每台電腦一份（claude-usage-<電腦>.json）、舊版單一檔，以及 iCloud 產生的衝突副本（「… 2.json」）
const DATA_RE = /^claude-usage(-[^ /]+?)?( \d+)?\.json$/;
// 合併多台電腦：額度取最新查到的那份；今日／30 天／每日趨勢／模型為各電腦加總（同一台只取最新一份）
function mergeRaw(list, now) {
  const by = {};
  for (const raw of list) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) continue;
    const g = Date.parse(raw.generated) || 0;
    const m = typeof raw.machine === "string" && raw.machine ? raw.machine : "legacy";
    if (!by[m] || g > by[m]._g) by[m] = { ...raw, _g: g };
  }
  let es = Object.values(by);
  if (!es.length) throw new Error("no data");
  const named = es.filter((e) => e.machine);
  if (named.length) { // 已更新的電腦存在時，舊版單一檔只有「很新」才算（代表另一台還沒更新的電腦仍在寫）
    const newest = Math.max(...named.map((e) => e._g));
    es = es.filter((e) => e.machine || e._g > newest - 30 * MIN);
  }
  es.sort((a, b) => b._g - a._g);
  if (es.length === 1) return es[0];
  const top = es[0];
  const limT = (e) => Date.parse(e.limits_fetched) || e._g;
  const withLim = es.filter((e) => Array.isArray(e.limits) && e.limits.length).sort((a, b) => limT(b) - limT(a));
  const KEYS = ["input", "output", "cache_write", "cache_read", "replies", "cost", "tokens"];
  const sum = (key, keep) => {
    const o = {};
    es.filter(keep).forEach((e) => { const b = e[key] || {}; KEYS.forEach((k) => { o[k] = (o[k] || 0) + toNum(b[k]); }); });
    return o;
  };
  const todayKey = ymd(now);
  const daily = {}, models = {};
  es.forEach((e) => {
    (Array.isArray(e.daily) ? e.daily : []).forEach((d) => {
      if (!d || typeof d.date !== "string") return;
      const x = daily[d.date] || (daily[d.date] = { date: d.date, tokens: 0, output: 0, replies: 0 });
      x.tokens += toNum(d.tokens); x.output += toNum(d.output); x.replies += toNum(d.replies);
    });
    (Array.isArray(e.models) ? e.models : []).forEach((m) => {
      if (!m || !m.name) return;
      const x = models[m.name] || (models[m.name] = { name: m.name, tokens: 0, cost: 0 });
      x.tokens += toNum(m.tokens); x.cost += toNum(m.cost);
    });
  });
  return {
    ...top,
    today: sum("today", (e) => ymd(new Date(e._g)) === todayKey), // 只加總「今天」有更新的電腦
    last30: sum("last30", () => true),
    daily: Object.values(daily), models: Object.values(models),
    limits: withLim.length ? withLim[0].limits : [],
    limits_fetched: withLim.length ? withLim[0].limits_fetched : null,
    limits_stale: withLim.length ? !!withLim[0].limits_stale : false,
    machines: es.map((e) => e.machine || "legacy"),
  };
}
const DIAG_FILE = "claude-usage-diag.json";
// 每次讀取的過程記在手機本機（只留最近 20 筆），選單「診斷」可以看小工具在背景刷新時實際發生什麼事
function saveDiag(d) {
  try {
    const lc = FileManager.local();
    const p = lc.joinPath(lc.documentsDirectory(), DIAG_FILE);
    let list = [];
    try { if (lc.fileExists(p)) list = JSON.parse(lc.readString(p)); } catch (e) { list = []; }
    if (!Array.isArray(list)) list = [];
    list.unshift(d);
    lc.writeString(p, JSON.stringify(list.slice(0, 20)));
  } catch (e) {}
}
function loadDiag() {
  try {
    const lc = FileManager.local();
    const p = lc.joinPath(lc.documentsDirectory(), DIAG_FILE);
    return lc.fileExists(p) ? JSON.parse(lc.readString(p)) : [];
  } catch (e) { return []; }
}
function diagText(d) {
  const t = (iso) => { const x = new Date(iso); return isNaN(x) ? "?" : `${x.getMonth() + 1}/${x.getDate()} ${String(x.getHours()).padStart(2, "0")}:${String(x.getMinutes()).padStart(2, "0")}`; };
  const lines = [`${t(d.at)} ${d.ctx} v${d.version} → ${d.result}（成功 ${d.parsed || 0} 份）`];
  if (d.dlMs !== undefined) lines.push(`  下載 ${d.dlMs}ms${d.dlTimeout ? "（逾時）" : ""}${d.retryTimeout ? "，重試也逾時" : ""}${d.dlErr ? "，錯誤 " + d.dlErr : ""}`);
  ["listErr", "err", "mergeErr"].forEach((k) => d[k] && lines.push(`  ${k}: ${d[k]}`));
  (d.files || []).forEach((f) => {
    lines.push(`  [${f.round}] ${f.name} 下載=${f.downloaded} ${f.ok ? "OK " + t(f.generated) : "失敗"}${f.mod ? " 修改 " + t(f.mod) : ""}${f.len !== undefined ? " " + f.len + "字" : ""}`);
    if (f.readErr) lines.push(`      讀取：${f.readErr}`);
    if (f.parseErr) lines.push(`      解析：${f.parseErr}｜結尾「${f.tail}」`);
  });
  return lines.join("\n");
}
async function showDiag() {
  const fresh = await loadData();
  const hist = loadDiag().filter((d) => d.ctx === "widget").slice(0, 3);
  const text = [`【現在在 App 裡讀取】\n${diagText(fresh.diag)}`, `【小工具最近 ${hist.length} 次背景刷新】`, ...hist.map(diagText)].join("\n\n");
  const a = new Alert();
  a.title = "診斷資訊";
  a.message = text;
  a.addAction("複製");
  a.addCancelAction("關閉");
  if ((await a.presentAlert()) === 0) Pasteboard.copyString(text);
}
// ---- 網路同步：電腦把同一份 JSON 上傳到 GitHub 私人 Gist（設定方式見 README）。
// 網址寫在 iCloud 檔案的 remote 欄位，在 App 裡讀到一次就記在手機本機；之後小工具背景刷新直接走網路，不受 iCloud 影響
const REMOTE_FILE = "claude-usage-remote.json";
function loadRemotes() {
  try {
    const lc = FileManager.local();
    const p = lc.joinPath(lc.documentsDirectory(), REMOTE_FILE);
    const v = lc.fileExists(p) ? JSON.parse(lc.readString(p)) : [];
    return Array.isArray(v) ? v.filter((r) => r && typeof r.raw === "string") : [];
  } catch (e) { return []; }
}
function rememberRemotes(raws) {
  const found = raws.map((r) => r && r.remote).filter((r) => r && typeof r.raw === "string" && /^https:\/\/gist\.githubusercontent\.com\//.test(r.raw));
  if (!found.length) return;
  const all = loadRemotes();
  found.forEach((r) => { if (!all.some((x) => x.raw === r.raw)) all.push({ raw: r.raw, api: r.api }); });
  try { const lc = FileManager.local(); lc.writeString(lc.joinPath(lc.documentsDirectory(), REMOTE_FILE), JSON.stringify(all.slice(-6))); } catch (e) {}
}
async function fetchRemote(r, diag) {
  const f = { round: "web", name: r.raw.split("/").pop() };
  diag.files.push(f);
  const get = async (url, json) => {
    const q = new Request(url);
    q.timeoutInterval = 10;
    q.headers = { "Cache-Control": "no-cache", "User-Agent": "claude-usage-widget" };
    const t = await withTimeout(json ? q.loadJSON() : q.loadString(), 11000);
    if (t === TIMEOUT) throw new Error("timeout");
    const code = q.response && q.response.statusCode;
    if (code && code !== 200) throw new Error("HTTP " + code);
    return t;
  };
  try {
    const j = JSON.parse(await get(`${r.raw}?t=${Math.floor(Date.now() / 60000)}`, false));
    if (!j || typeof j !== "object" || !j.generated) throw new Error("empty");
    f.ok = true; f.generated = j.generated; f.via = "raw";
    return j;
  } catch (e) { f.readErr = "raw: " + String(e).slice(0, 60); }
  if (r.api) { // 備援：API 一定是最新版本（未登入每小時 60 次，偶爾用沒問題）
    try {
      const g = await get(r.api, true);
      const file = g && g.files && g.files[f.name];
      const j = file && JSON.parse(file.content);
      if (!j || !j.generated) throw new Error("empty");
      f.ok = true; f.generated = j.generated; f.via = "api";
      return j;
    } catch (e) { f.readErr += " / api: " + String(e).slice(0, 60); }
  }
  f.ok = false;
  return null;
}
async function loadData() {
  const res = { data: null, source: "none", issue: null };
  const ic = safeFM("icloud"), lc = safeFM("local");
  const raws = [];
  let anyFile = false, corrupt = false;
  const diag = { at: new Date().toISOString(), version: VERSION, ctx: typeof config === "undefined" ? "?" : config.runsInWidget ? "widget" : "app", files: [] };
  res.diag = diag;
  const remotes = typeof Request !== "undefined" ? loadRemotes() : [];
  if (remotes.length) {
    const got = await Promise.all(remotes.map((r) => fetchRemote(r, diag).catch(() => null)));
    got.forEach((j) => j && raws.push(j));
    diag.web = got.filter(Boolean).length;
  }
  if (!ic) res.issue = "sync";
  else {
    try {
      const dir = ic.documentsDirectory();
      let names = [];
      try {
        // 還沒下載到手機的 iCloud 檔案，在部分 iOS 版本會列成「.檔名.icloud」占位檔，要換回真正的檔名
        names = ic.listContents(dir)
          .map((n) => { const m = n.match(/^\.(.+)\.icloud$/); return m ? m[1] : n; })
          .filter((n, i, arr) => DATA_RE.test(n) && arr.indexOf(n) === i);
      } catch (e) { names = []; diag.listErr = String(e).slice(0, 80); }
      diag.names = names.slice();
      if (!names.length) names = [DATA_FILE];
      const paths = names.map((n) => ic.joinPath(dir, n)).filter((p) => ic.fileExists(p));
      anyFile = paths.length > 0;
      // 每次都要求 iCloud 抓最新版本：檔案「已下載」只代表手機上有一份，不代表是電腦剛寫的那份
      if (paths.length) {
        const t0 = Date.now();
        const r = await withTimeout(Promise.all(paths.map((p) => ic.downloadFileFromiCloud(p).catch((e) => { diag.dlErr = String(e).slice(0, 80); return null; }))), 8000);
        diag.dlMs = Date.now() - t0; diag.dlTimeout = r === TIMEOUT;
        if (r === TIMEOUT && paths.every((p) => !ic.isFileDownloaded(p))) res.issue = "sync";
      }
      // 讀不完整（電腦剛好正在寫、iCloud 剛好在同步）的檔案先跳過；全部都失敗就等 1.2 秒再讀一次
      // readString 失敗時再試：原始 Data 轉字串、本機 FileManager 直接讀同一路徑
      const readText = (p) => {
        const tries = [
          () => ic.readString(p),
          () => { const d = ic.read(p); return d ? d.toRawString() : null; },
          () => { const l = FileManager.local(); return l.readString(p); },
        ];
        const errs = [];
        for (const t of tries) {
          try { const v = t(); if (typeof v === "string" && v.length) return { text: v, errs }; errs.push(v === null ? "null" : typeof v === "string" ? "empty" : typeof v); }
          catch (e) { errs.push(String(e).slice(0, 60)); }
        }
        return { text: null, errs };
      };
      const readAll = (round) => {
        const out = [];
        for (const p of paths) {
          const f = { round, name: p.split("/").pop() };
          diag.files.push(f);
          try { f.downloaded = ic.isFileDownloaded(p); } catch (e) { f.downloaded = "err"; }
          try { const md = ic.modificationDate(p); f.mod = md ? md.toISOString() : null; } catch (e) {}
          const r = readText(p);
          if (r.errs.length) f.readErr = r.errs.join(" / ");
          if (r.text === null) { f.ok = false; if (f.downloaded !== false) corrupt = true; continue; }
          f.len = r.text.length;
          try {
            const j = JSON.parse(r.text.replace(/^\uFEFF/, ""));
            if (!j || typeof j !== "object") throw new Error("not object");
            f.ok = true; f.generated = j.generated; out.push(j);
          } catch (e) { f.ok = false; f.parseErr = String(e).slice(0, 80); f.tail = r.text.slice(-20); corrupt = true; }
        }
        return out;
      };
      raws.push(...readAll(1));
      if (!raws.length && paths.length && typeof Timer !== "undefined") {
        await new Promise((r) => Timer.schedule(1200, false, r));
        const r2 = await withTimeout(Promise.all(paths.map((p) => ic.downloadFileFromiCloud(p).catch(() => null))), 5000);
        diag.retryTimeout = r2 === TIMEOUT;
        raws.push(...readAll(2));
      }
      if (!anyFile) res.issue = "missing";
    } catch (e) { res.issue = "sync"; diag.err = String(e).slice(0, 120); }
  }
  diag.parsed = raws.length;
  if (raws.length) {
    try {
      rememberRemotes(raws);
      const merged = mergeRaw(raws, new Date());
      diag.result = diag.web ? (diag.web === raws.length ? "web" : "web+icloud") : "icloud";
      saveDiag(diag);
      res.data = normalize(merged);
      res.source = "icloud";
      res.issue = null;
      try { if (lc) lc.writeString(lc.joinPath(lc.documentsDirectory(), CACHE_FILE), JSON.stringify(merged)); } catch (e) {}
      return res;
    } catch (e) { corrupt = true; diag.mergeErr = String(e).slice(0, 120); }
  }
  if (corrupt && !res.issue) res.issue = "corrupt";
  diag.result = res.issue || "none";
  saveDiag(diag);
  // 取不到或格式錯誤 → 用最後一次成功的本機快取（新舊檔名都試）
  if (lc) {
    for (const name of [CACHE_FILE, DATA_FILE]) {
      const cp = lc.joinPath(lc.documentsDirectory(), name);
      try {
        if (!lc.fileExists(cp)) continue;
        res.data = normalize(JSON.parse(lc.readString(cp)));
        res.source = "cache";
        break;
      } catch (e) { try { lc.remove(cp); } catch (_) {} }
    }
  }
  return res;
}

// ============================================================
// 6. 狀態、額度、角色情緒
// ============================================================
function statusOf(res, now) {
  if (!res.data) {
    const key = res.issue === "corrupt" ? "corrupt" : res.issue === "sync" ? "syncfail" : "nodata";
    return { key, age: null, via: null, limitsStale: false };
  }
  const d = res.data;
  const age = d.generated ? (now - d.generated) / MIN : Infinity;
  const key = !isFinite(age) ? "expired" : age <= 10 ? "fresh" : age <= 30 ? "normal" : age <= 120 ? "delayed" : "expired";
  const via = res.source === "sample" ? (res.issue || "sample") : res.source === "cache"
    ? (res.issue === "corrupt" ? "corrupt" : res.issue === "sync" ? "syncfail" : "cache") : null;
  const limitsStale = d.limitsStale || (d.limitsAt && d.generated && d.generated - d.limitsAt > 30 * MIN);
  const anomaly = Object.values(d.limits).some((l) => l.anomaly);
  return { key, age, via, limitsStale: !!limitsStale, anomaly };
}
function statusLabel(st) {
  if (st.key === "nodata") return { long: "尚未取得資料", short: "無資料", level: "error" };
  if (st.key === "corrupt") return { long: "資料格式異常", short: "格式異常", level: "error" };
  if (st.key === "syncfail") return { long: "iCloud 同步失敗", short: "同步失敗", level: "error" };
  const a = st.age;
  let long, short, level = "ok";
  if (!isFinite(a)) { long = "更新時間不明"; short = "時間不明"; level = "warn"; }
  else if (a < 2) { long = "剛剛更新"; short = "剛剛"; }
  else if (st.key === "fresh" || st.key === "normal") { long = `${agoDur(a)}前更新`; short = agoShort(a); }
  else if (st.key === "delayed") { long = `已 ${agoDur(a)}未更新`; short = "尚未更新"; level = "warn"; }
  else { long = `資料已過期（${agoDur(a)}前）`; short = "已過期"; level = "error"; }
  if (st.via === "sample") { long = `測試資料・${long}`; short = "測試"; }
  else if (st.via === "cache") { long = `本機快取・${long}`; short = "快取"; if (level === "ok") level = "warn"; }
  else if (st.via === "syncfail" || st.via === "sync") { long = `同步失敗，顯示${isFinite(a) ? agoDur(a) + "前" : "舊"}資料`; short = "同步失敗"; if (level === "ok") level = "warn"; }
  else if (st.via === "corrupt") { long = `同步中，顯示${isFinite(a) ? agoDur(a) + "前" : "舊"}資料`; short = "同步中"; if (level === "ok") level = "warn"; }
  if (st.limitsStale && level === "ok") { long += "・額度未更新"; short = "額度未更新"; level = "warn"; }
  if (st.anomaly && level === "ok") { long += "・額度數值異常已校正"; short = "數值異常"; level = "warn"; }
  return { long, short, level };
}
function resetInfo(at, now) {
  if (!(at instanceof Date) || isNaN(at.getTime())) return null;
  const diff = at - now;
  return {
    passed: diff <= 0, diff,
    rel: diff > 0 ? durText(diff) : "", relShort: diff > 0 ? durShort(diff) : "",
    abs: `${dateLabel(at, now)} ${clock(at)}`, dateShort: dateShort(at, now), time: clock(at, true),
  };
}
function quotaOf(data, kind, now, display) {
  const base = { kind, label: kind === "week" ? "每週" : "5 小時", short: kind === "week" ? "週" : "5h", word: display === "remaining" ? "剩餘" : "已用" };
  const l = data && data.limits[kind];
  if (!l || !l.valid) return { ...base, valid: false, value: null, used: null, remaining: null };
  return {
    ...base, valid: true, used: l.used, remaining: 100 - l.used,
    value: display === "remaining" ? 100 - l.used : l.used,
    anomaly: l.anomaly, resetAt: l.resetAt, resetText: l.resetText, reset: resetInfo(l.resetAt, now),
  };
}
// 重置說明：style = long（中大型）/ short（小型、鎖定畫面）
function resetLine(q, style = "long") {
  if (!q.valid) return style === "short" ? "無資料" : "尚無額度資料";
  const r = q.reset;
  if (!r) return style === "short" ? "時間不明" : (q.resetText ? `重置：${q.resetText}` : "重置時間不明");
  if (r.passed) return style === "short" ? "等待更新" : "已到重置時間，等待更新";
  if (r.diff < DAY) return style === "short" ? `${r.relShort}後重置` : `${r.rel}後重置・${r.time}`;
  return style === "short" ? `${r.dateShort} 重置` : `${r.abs} 重置`;
}
// 0 安心 / 1 過半 / 2 偏高 / 3 危險 / 4 用完
const sevOf = (used) => (!isNum(used) ? 0 : used >= 100 ? 4 : used >= 90 ? 3 : used >= 75 ? 2 : used >= 50 ? 1 : 0);
function moodOf(ctx) {
  if (!ctx.data) return { state: "nodata", kind: null };
  if (ctx.st.key === "expired") return { state: "stale", kind: null };
  const qs = [ctx.q.session, ctx.q.week].filter((q) => q.valid);
  if (!qs.length) return { state: "working", kind: null };
  const worst = qs.reduce((a, b) => (b.used > a.used ? b : a));
  if (worst.reset && worst.reset.passed) return { state: "stale", kind: worst.kind };
  const u = worst.used;
  const state = u >= 100 ? "sleep" : u >= 90 ? "waiting" : u >= 75 ? "tired" : u >= 50 ? "tea" : u >= 25 ? "working" : "energetic";
  return { state, kind: worst.kind };
}
const CAPTIONS = {
  hand: {
    energetic: "今天也慢慢來吧", working: "穩穩地前進中", tea: "{k}用了一半，喝杯茶吧",
    tired: "{k}所剩不多，休息一下", waiting: "{k}快用完了，等它恢復", sleep: "{k}已用完，先睡一下",
    stale: "等待電腦傳來新資料", nodata: "還沒有資料喔",
  },
  mochi: {
    energetic: "元氣滿滿！", working: "認真工作中～", tea: "{k}過半囉，喝口茶～",
    tired: "有點累了…{k}剩不多", waiting: "{k}快見底，等恢復中", sleep: "{k}用完了，呼呼…",
    stale: "等電腦送資料過來～", nodata: "還沒收到資料耶",
  },
  pixel: {
    energetic: "體力全滿！出發冒險！", working: "冒險進行中…", tea: "{k}剩一半，旅店歇腳",
    tired: "{k}危險！快撤退！", waiting: "{k}瀕臨耗盡，等待回復", sleep: "{k}耗盡，旅店休息中",
    stale: "連線中斷，等待存檔同步", nodata: "尚無存檔資料",
  },
};
function caption(ctx) {
  const set = CAPTIONS[ctx.theme] || CAPTIONS.hand;
  const k = ctx.mood.kind === "week" ? "本週額度" : ctx.mood.kind === "session" ? "5 小時額度" : "額度";
  return (set[ctx.mood.state] || "").replace("{k}", k);
}
function autoSeason(d) {
  const m = d.getMonth() + 1, day = d.getDate();
  if ((m === 12 && day >= 28) || (m === 1 && day <= 7)) return "newyear";
  if (m === 12 && day >= 18 && day <= 26) return "xmas";
  if (m >= 3 && m <= 5) return "spring";
  if (m >= 6 && m <= 8) return "summer";
  if (m >= 9 && m <= 11) return "autumn";
  return "winter";
}
function series(data, n, now) {
  const map = {};
  (data ? data.daily : []).forEach((d) => { map[d.date] = d.tokens; });
  const out = [];
  for (let i = n - 1; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
    out.push({ date: d, value: map[ymd(d)] || 0 });
  }
  return out;
}
function modelShares(data, n = 3) {
  const ms = data ? data.models : [];
  const total = ms.reduce((a, m) => a + m.tokens, 0);
  if (!total) return [];
  const top = ms.slice(0, n).map((m) => ({ name: modelName(m.name), share: m.tokens / total, tokens: m.tokens }));
  const rest = ms.slice(n).reduce((a, m) => a + m.tokens, 0);
  if (rest > 0) top.push({ name: "其他", share: rest / total, tokens: rest });
  return top;
}
const cacheShare = (b) => (b && b.tokens ? b.cache_read / b.tokens : 0);

// ============================================================
// 7. 尺寸（依 iPhone 螢幕估算小工具實際大小）
// ============================================================
const SIZE_TABLE = [
  // 螢幕寬, 高, 小, 中寬, 大高
  [440, 956, 170, 364, 382], [430, 932, 170, 364, 382], [428, 926, 170, 364, 382],
  [414, 896, 169, 360, 379], [414, 736, 159, 348, 357], [402, 874, 162, 344, 362],
  [393, 852, 158, 338, 354], [390, 844, 158, 338, 354], [375, 812, 155, 329, 345],
  [375, 667, 148, 321, 324], [320, 568, 141, 292, 311],
];
function widgetSize(fam) {
  let sw = 390, sh = 844;
  try { const s = Device.screenSize(); sw = Math.min(s.width, s.height); sh = Math.max(s.width, s.height); } catch (e) {}
  let best = SIZE_TABLE[7], bd = Infinity;
  for (const r of SIZE_TABLE) { const d = Math.abs(r[0] - sw) * 4 + Math.abs(r[1] - sh); if (d < bd) { bd = d; best = r; } }
  const [, , s, mw, lh] = best;
  const big = s >= 165;
  switch (fam) {
    case "small": return { w: s, h: s };
    case "large": return { w: mw, h: lh };
    case "extraLarge": return { w: mw * 2 + 20, h: lh };
    case "accessoryCircular": return { w: big ? 76 : 72, h: big ? 76 : 72 };
    case "accessoryRectangular": return { w: big ? 172 : 160, h: big ? 76 : 72 };
    case "accessoryInline": return { w: 234, h: 26 };
    default: return { w: mw, h: s };
  }
}

// ============================================================
// 8. 繪圖基礎
// ============================================================
const C = (hex, a = 1) => new Color(hex, a);
function canvas(w, h) {
  const dc = new DrawContext();
  dc.size = new Size(Math.max(1, Math.round(w)), Math.max(1, Math.round(h)));
  dc.opaque = false;
  dc.respectScreenScale = true;
  return dc;
}
function ell(dc, x, y, w, h, col) { dc.setFillColor(col); dc.fillEllipse(new Rect(x, y, w, h)); }
function strokeP(dc, p, col, w) { dc.addPath(p); dc.setStrokeColor(col); dc.setLineWidth(w); dc.strokePath(); }
function fillP(dc, p, col) { dc.addPath(p); dc.setFillColor(col); dc.fillPath(); }
function polyline(pts) {
  const p = new Path();
  pts.forEach((q, i) => (i ? p.addLine(new Point(q[0], q[1])) : p.move(new Point(q[0], q[1]))));
  return p;
}
function polygon(pts) { const p = polyline(pts); p.closeSubpath(); return p; }
function smoothClosed(pts) {
  const p = new Path(), n = pts.length;
  const mid = (a, b) => new Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
  p.move(mid(pts[n - 1], pts[0]));
  for (let i = 0; i < n; i++) p.addQuadCurve(mid(pts[i], pts[(i + 1) % n]), new Point(pts[i][0], pts[i][1]));
  p.closeSubpath();
  return p;
}
function roundRect(dc, x, y, w, h, r, col) {
  if (w <= 0 || h <= 0) return;
  const p = new Path();
  p.addRoundedRect(new Rect(x, y, w, h), Math.min(r, w / 2, h / 2), Math.min(r, w / 2, h / 2));
  fillP(dc, p, col);
}
function arcPts(cx, cy, r, from, to, step = 2) {
  const out = [], n = Math.max(2, Math.ceil(Math.abs(to - from) / step));
  for (let i = 0; i <= n; i++) {
    const a = ((from + ((to - from) * i) / n - 90) * Math.PI) / 180;
    out.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]);
  }
  return out;
}
// 圓角端點的圓弧；deg <= 0 不畫（避免 0% 出現小圓點），>= 360 畫完整圓
function arcStroke(dc, cx, cy, r, deg, col, w) {
  if (deg <= 0) return;
  if (deg >= 359.5) { strokeP(dc, polygon(arcPts(cx, cy, r, 0, 360, 2)), col, w); return; }
  const pts = arcPts(cx, cy, r, 0, deg, 2);
  strokeP(dc, polyline(pts), col, w);
  [pts[0], pts[pts.length - 1]].forEach((q) => ell(dc, q[0] - w / 2, q[1] - w / 2, w, w, col));
}
function drawLabel(dc, str, rect, font, col, align = "center") {
  dc.setFont(font);
  dc.setTextColor(col);
  if (align === "left") dc.setTextAlignedLeft();
  else if (align === "right") dc.setTextAlignedRight();
  else dc.setTextAlignedCenter();
  dc.drawTextInRect(str, rect);
}

// 3×5 像素字型（數字、英文、常用符號）
const PF = {
  "0": ["111", "101", "101", "101", "111"], "1": ["010", "110", "010", "010", "111"], "2": ["111", "001", "111", "100", "111"],
  "3": ["111", "001", "111", "001", "111"], "4": ["101", "101", "111", "001", "001"], "5": ["111", "100", "111", "001", "111"],
  "6": ["111", "100", "111", "101", "111"], "7": ["111", "001", "010", "010", "010"], "8": ["111", "101", "111", "101", "111"],
  "9": ["111", "101", "111", "001", "111"], "%": ["11001", "11010", "00100", "01011", "10011"], "/": ["001", "001", "010", "100", "100"],
  ":": ["000", "010", "000", "010", "000"], ".": ["000", "000", "000", "000", "010"], "+": ["000", "010", "111", "010", "000"],
  "-": ["000", "000", "111", "000", "000"], " ": ["00", "00", "00", "00", "00"], "$": ["011", "110", "010", "011", "110"],
  "!": ["010", "010", "010", "000", "010"], "?": ["110", "001", "010", "000", "010"], "A": ["010", "101", "111", "101", "101"],
  "B": ["110", "101", "110", "101", "110"], "C": ["011", "100", "100", "100", "011"], "D": ["110", "101", "101", "101", "110"],
  "E": ["111", "100", "110", "100", "111"], "G": ["011", "100", "101", "101", "011"], "H": ["101", "101", "111", "101", "101"],
  "I": ["111", "010", "010", "010", "111"], "K": ["101", "101", "110", "101", "101"], "L": ["100", "100", "100", "100", "111"],
  "M": ["10001", "11011", "10101", "10001", "10001"], "N": ["110", "101", "101", "101", "101"], "O": ["010", "101", "101", "101", "010"],
  "P": ["110", "101", "110", "100", "100"], "R": ["110", "101", "110", "101", "101"], "S": ["011", "100", "010", "001", "110"],
  "T": ["111", "010", "010", "010", "010"], "U": ["101", "101", "101", "101", "111"], "V": ["101", "101", "101", "101", "010"],
  "W": ["10001", "10001", "10101", "11011", "10001"], "X": ["101", "101", "010", "101", "101"], "Y": ["101", "101", "010", "010", "010"],
  "F": ["111", "100", "110", "100", "100"], "Z": ["111", "001", "010", "100", "111"],
};
const glyph = (ch) => PF[ch] || PF[" "];
const pixW = (str, s) => Math.max(1, [...String(str).toUpperCase()].reduce((a, ch) => a + (glyph(ch)[0].length + 1) * s, 0) - s);
function pixText(dc, str, x, y, s, col) {
  dc.setFillColor(col);
  let cx = x;
  for (const ch of String(str).toUpperCase()) {
    const g = glyph(ch);
    g.forEach((row, ry) => [...row].forEach((b, rx) => {
      if (b === "1") dc.fillRect(new Rect(cx + rx * s, y + ry * s, s, s));
    }));
    cx += (g[0].length + 1) * s;
  }
}
function pixImg(str, s, col) {
  const w = pixW(str, s), h = 5 * s, dc = canvas(w, h);
  pixText(dc, str, 0, 0, s, col);
  return { image: dc.getImage(), w, h };
}

// ============================================================
// 9. 角色共用工具（手繪飯糰、麻糬共用表情與道具）
// ============================================================
function makeKit(dc, u, T) {
  const P = (x, y) => { const t = T(x, y); return new Point(t[0], t[1]); };
  const k = {
    u, T, P,
    line(pts, col, w) { strokeP(dc, polyline(pts.map((q) => T(q[0], q[1]))), col, w * u); },
    curve(a, c, b, col, w) { const p = new Path(); p.move(P(a[0], a[1])); p.addQuadCurve(P(b[0], b[1]), P(c[0], c[1])); strokeP(dc, p, col, w * u); },
    dot(x, y, w, h, col) { const t = T(x, y); ell(dc, t[0] - (w * u) / 2, t[1] - (h * u) / 2, w * u, h * u, col); },
    poly(pts, col, smooth) { const tp = pts.map((q) => T(q[0], q[1])); fillP(dc, smooth ? smoothClosed(tp) : polygon(tp), col); },
    outline(pts, col, w, smooth) { const tp = pts.map((q) => T(q[0], q[1])); strokeP(dc, smooth ? smoothClosed(tp) : polygon(tp), col, w * u); },
    text(str, x, y, size, col, font) {
      dc.setFont(font ? font(size * u) : new Font("Noteworthy-Bold", size * u));
      dc.setTextColor(col);
      dc.setTextAlignedLeft();
      const t = T(x, y);
      dc.drawText(str, new Point(t[0], t[1]));
    },
  };
  return k;
}
function drawFace(k, state, f) {
  const ink = f.ink, w = f.lw;
  [f.cheekL, f.cheekR].forEach(([x, y]) => { k.dot(x, y, 12, 7, f.cheek); k.dot(x, y, 7, 4, f.cheek); });
  const happy = (x, y) => k.curve([x - 4.5, y + 2], [x, y - 5], [x + 4.5, y + 2], ink, w);
  const relax = (x, y) => k.curve([x - 4.5, y - 1], [x, y + 4], [x + 4.5, y - 1], ink, w);
  const open = (x, y) => { k.dot(x, y, 5.6, 6.6, ink); k.dot(x - 1.2, y - 1.6, 2, 2, f.hl); };
  const half = (x, y) => { k.line([[x - 5, y - 0.8], [x + 5, y - 0.8]], ink, w); k.dot(x, y + 1.4, 5, 3, ink); };
  const flat = (x, y) => k.line([[x - 4.5, y + 1], [x + 4.5, y + 1]], ink, w);
  const look = (x, y) => { k.dot(x + 0.6, y - 1.4, 5.6, 6.6, ink); k.dot(x - 0.4, y - 3.2, 2, 2, f.hl); };
  const eyes = { energetic: happy, working: open, tea: relax, tired: half, waiting: flat, sleep: relax, stale: look, nodata: open }[state] || open;
  eyes(f.eyeL[0], f.eyeL[1]);
  eyes(f.eyeR[0], f.eyeR[1]);
  const [mx, my] = f.mouth;
  if (state === "energetic") {
    k.poly([[mx - 4.5, my - 1], [mx + 4.5, my - 1], [mx + 3, my + 3.4], [mx, my + 4.6], [mx - 3, my + 3.4]], ink, true);
    k.dot(mx, my + 2.6, 4, 2.2, f.tongue);
  } else if (state === "working" || state === "nodata") k.curve([mx - 3.4, my], [mx, my + 3.4], [mx + 3.4, my], ink, w * 0.85);
  else if (state === "tea") k.curve([mx - 3, my + 0.4], [mx, my + 2.4], [mx + 3, my + 0.4], ink, w * 0.8);
  else if (state === "tired") k.line([[mx - 4, my + 1], [mx - 1.4, my - 0.4], [mx + 1.4, my + 1], [mx + 4, my - 0.4]], ink, w * 0.75);
  else if (state === "waiting") k.line([[mx - 2.5, my + 1], [mx + 2.5, my + 1]], ink, w * 0.8);
  else if (state === "sleep") k.dot(mx, my + 1, 3.4, 2.8, ink);
  else if (state === "stale") k.dot(mx, my + 1, 3.6, 4, ink);
}
const PROP = {
  sparkle(k, x, y, r, col) {
    const q = r * 0.28;
    k.poly([[x, y - r], [x + q, y - q], [x + r, y], [x + q, y + q], [x, y + r], [x - q, y + q], [x - r, y], [x - q, y - q]], col, false);
  },
  heart(k, x, y, s, col) {
    k.poly([[x, y + s * 0.95], [x - s, y], [x - s * 0.95, y - s * 0.6], [x - s * 0.5, y - s * 0.92], [x, y - s * 0.42],
      [x + s * 0.5, y - s * 0.92], [x + s * 0.95, y - s * 0.6], [x + s, y]], col, true);
  },
  sweat(k, x, y, col) { k.poly([[x, y - 5.5], [x + 3.4, y + 1.4], [x, y + 4.2], [x - 3.4, y + 1.4]], col, true); },
  cup(k, x, y, body, ink, steam) {
    const pts = [[x - 8, y - 11], [x + 8, y - 11], [x + 6.4, y], [x - 6.4, y]];
    k.poly(pts, body, false);
    k.line([[x - 7.2, y - 6], [x + 7.2, y - 6]], C("#FFFFFF", 0.45), 1.4);
    k.outline(pts, ink, 1.1, false);
    k.curve([x - 3, y - 14], [x - 6.5, y - 18.5], [x - 2.5, y - 23], steam, 1.3);
    k.curve([x + 2.6, y - 14], [x - 0.6, y - 18.5], [x + 3, y - 24], steam, 1.2);
  },
  pencil(k, x1, y1, x2, y2, body, ink) {
    const dx = x2 - x1, dy = y2 - y1, len = Math.hypot(dx, dy) || 1, ux = dx / len, uy = dy / len;
    k.line([[x1, y1], [x2, y2]], body, 5);
    k.line([[x2, y2], [x2 + ux * 4.5, y2 + uy * 4.5]], C("#EAD9BC"), 4.2);
    k.dot(x2 + ux * 6, y2 + uy * 6, 2.2, 2.2, ink);
    k.line([[x1, y1], [x1 - ux * 2.4, y1 - uy * 2.4]], C("#E8B4BC"), 5);
  },
  hourglass(k, x, y, sand, ink) {
    k.line([[x - 7, y - 10], [x + 7, y - 10]], ink, 1.6);
    k.line([[x - 7, y + 10], [x + 7, y + 10]], ink, 1.6);
    k.poly([[x - 3, y - 5.5], [x + 3, y - 5.5], [x, y - 1.5]], sand, false);
    k.poly([[x, y + 3], [x + 4.2, y + 9], [x - 4.2, y + 9]], sand, false);
    k.outline([[x - 5.5, y - 9.5], [x + 5.5, y - 9.5], [x, y], [x + 5.5, y + 9.5], [x - 5.5, y + 9.5], [x, y]], ink, 1.1, false);
  },
  blanket(k, top, col, dots, ink) {
    const edge = [[2, top + 5], [18, top], [34, top + 5], [50, top], [66, top + 5], [82, top], [98, top + 5]];
    k.poly([[2, 104], ...edge, [98, 104]], col, false);
    for (let yy = top + 8; yy < 100; yy += 8)
      for (let xx = 8 + ((yy / 8) % 2) * 6; xx < 96; xx += 12) k.dot(xx, yy, 2.4, 2.4, dots);
    k.line(edge, ink, 1.1);
  },
  zz(k, x, y, col) { k.text("z", x, y, 13, col); k.text("z", x + 9, y - 8, 9, col); },
  question(k, x, y, col) { k.text("?", x, y, 18, col); },
  dots(k, x, y, col) { [0, 6, 12].forEach((d) => k.dot(x + d, y, 3, 3, col)); },
  flower(k, x, y, r, petal, center) {
    for (let i = 0; i < 5; i++) {
      const a = ((i * 72 - 90) * Math.PI) / 180;
      k.dot(x + Math.cos(a) * r * 0.62, y + Math.sin(a) * r * 0.62, r * 0.95, r * 0.95, petal);
    }
    k.dot(x, y, r * 0.55, r * 0.55, center);
  },
  petal(k, x, y, col) { k.poly([[x, y - 3], [x + 3.4, y], [x + 0.6, y + 3.6], [x - 2.6, y + 1]], col, true); },
  maple(k, x, y, r, col) {
    const pts = [];
    for (let i = 0; i < 10; i++) {
      const a = ((i * 36 - 90) * Math.PI) / 180, rr = i % 2 ? r * 0.45 : r;
      pts.push([x + Math.cos(a) * rr, y + Math.sin(a) * rr]);
    }
    k.poly(pts, col, false);
    k.line([[x, y + 2], [x + 1.5, y + r + 2]], col, 1.2);
  },
  furin(k, x, y, glass, strip, ink) {
    k.line([[x, y - 4], [x, y + 4]], ink, 0.9);
    const dome = [[x - 6, y + 12], [x - 6, y + 8.5], [x - 3.5, y + 5], [x, y + 4.2], [x + 3.5, y + 5], [x + 6, y + 8.5], [x + 6, y + 12]];
    k.poly(dome, glass, true);
    k.outline(dome, ink, 0.9, true);
    k.line([[x, y + 12], [x, y + 16]], ink, 0.8);
    k.poly([[x - 1.6, y + 16], [x + 1.6, y + 16], [x + 1.8, y + 27], [x - 1.4, y + 27]], strip, false);
  },
  santaHat(k, hx, hy) {
    k.poly([[hx - 13, hy + 7], [hx + 13, hy + 7], [hx + 16, hy - 4], [hx + 21, hy - 11], [hx + 4, hy - 10]], C("#C8443C"), true);
    k.poly([[hx - 15, hy + 4], [hx + 15, hy + 4], [hx + 15, hy + 11], [hx - 15, hy + 11]], C("#FFFDF8"), true);
    k.dot(hx + 21, hy - 11, 7, 7, C("#FFFDF8"));
  },
  kagami(k, x, y, ink) {
    k.dot(x, y, 17, 8.5, C("#FFFDF8")); k.dot(x, y - 6.4, 12, 7, C("#FFFDF8"));
    k.outline([[x - 8.5, y], [x - 6, y - 4], [x, y - 4.4], [x + 6, y - 4], [x + 8.5, y], [x, y + 4.2]], C(ink, 0.5), 0.8, true);
    k.dot(x, y - 11.5, 5.4, 5.4, C("#F0A030"));
    k.dot(x + 2.6, y - 14, 3.2, 1.8, C("#7FA06A"));
  },
  scarf(k, y, x1, x2, col) {
    k.poly([[x1, y], [x2, y], [x2 + 1.5, y + 7], [x1 - 1.5, y + 7]], col, true);
    k.poly([[x2 - 13, y + 5], [x2 - 5, y + 5], [x2 - 3, y + 21], [x2 - 11, y + 20]], col, true);
    k.line([[x2 - 11, y + 17], [x2 - 3.5, y + 17.6]], C("#FFFFFF", 0.6), 1);
  },
};
function drawSeason(k, season, head, ink, scarfY, scarfX) {
  if (!season) return;
  const [hx, hy] = head;
  if (season === "spring") { PROP.flower(k, hx + 8, hy + 1, 7, C("#F4C3CE"), C("#E3A33D")); PROP.petal(k, 10, 30, C("#F4C3CE")); PROP.petal(k, 90, 46, C("#F4C3CE", 0.8)); }
  else if (season === "summer") PROP.furin(k, 12, 6, C("#8DBCDC", 0.55), C("#E8B4BC"), C(ink, 0.7));
  else if (season === "autumn") { PROP.maple(k, hx + 9, hy, 7.5, C("#D9784A")); PROP.maple(k, 88, 74, 4.5, C("#E3A33D", 0.8)); }
  else if (season === "winter") PROP.scarf(k, scarfY, scarfX[0], scarfX[1], C("#C8443C", 0.92));
  else if (season === "xmas") PROP.santaHat(k, hx, hy);
  else if (season === "newyear") { PROP.flower(k, hx + 8, hy + 1, 6.5, C("#E57C8E"), C("#F3D36B")); PROP.kagami(k, 12, 90, ink); }
}
// 依狀態加上姿勢與道具（arms 為身體兩側座標）
function drawPose(k, state, o) {
  const { ink, arms, accent, prop } = o;
  const hand = (x, y) => { k.dot(x, y, 7, 7, o.skin); k.outline([[x - 3.5, y], [x, y - 3.5], [x + 3.5, y], [x, y + 3.5]], C(ink, 0.7), 1, true); };
  if (state === "energetic") {
    k.line([[arms.L[0], arms.L[1]], [arms.L[0] - 9, arms.L[1] - 14]], C(ink, 0.8), 1.8); hand(arms.L[0] - 9, arms.L[1] - 15);
    k.line([[arms.R[0], arms.R[1]], [arms.R[0] + 9, arms.R[1] - 14]], C(ink, 0.8), 1.8); hand(arms.R[0] + 9, arms.R[1] - 15);
    PROP.sparkle(k, 12, 20, 5, accent.star); PROP.sparkle(k, 90, 16, 4, accent.star); PROP.sparkle(k, 92, 32, 2.5, accent.star);
  } else if (state === "working") {
    PROP.pencil(k, arms.R[0] - 2, arms.R[1] + 6, arms.R[0] + 12, arms.R[1] - 10, accent.pencil, C(ink));
    hand(arms.R[0] + 1, arms.R[1] + 2);
  } else if (state === "tea") {
    PROP.cup(k, arms.R[0] + 4, 94, accent.cup, C(ink, 0.75), C(ink, 0.35));
    hand(arms.R[0] - 3, 86);
  } else if (state === "tired") {
    PROP.sweat(k, arms.R[0] + 4, 26, C("#8BA9C9", 0.8));
  } else if (state === "waiting") {
    PROP.hourglass(k, 88, 76, accent.sand, C(ink, 0.8));
    PROP.dots(k, 70, 30, C(ink, 0.45));
  } else if (state === "sleep") {
    PROP.zz(k, 76, 22, accent.z);
  } else if (state === "stale") {
    PROP.hourglass(k, 88, 74, accent.sand, C(ink, 0.8));
  } else if (state === "nodata") {
    PROP.question(k, 78, 8, accent.z);
  }
  if (prop) prop();
}

// ---------- 手繪飯糰 ----------
function drawOnigiri(state, season, S, dark) {
  const dc = canvas(S, S), u = S / 100;
  const lying = state === "waiting";
  const T = lying ? (x, y) => [(50 + (x - 50) * 1.12) * u, (66 + (y - 50) * 0.68) * u] : (x, y) => [x * u, y * u];
  const k = makeKit(dc, u, T);
  const ink = "#4A4540";
  const R = rng(17);
  const corners = [[50, 14], [12, 85], [88, 85]];
  const cx = 50, cy = 61;
  const pts = [];
  for (let i = 0; i < 3; i++) {
    const a = corners[i], b = corners[(i + 1) % 3];
    pts.push([a[0], a[1]]);
    [0.36, 0.64].forEach((t) => {
      let x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t;
      const nx = x - cx, ny = y - cy, nl = Math.hypot(nx, ny) || 1;
      x += (nx / nl) * 3.2 + (R() - 0.5) * 1.4; y += (ny / nl) * 3.2 + (R() - 0.5) * 1.4;
      pts.push([x, y]);
    });
  }
  // 水彩暈染陰影 → 米飯 → 柔和陰影
  k.poly(pts.map(([x, y]) => [x + 2.2, y + 2.6]), C("#C8B5A2", 0.35), true);
  k.poly(pts, C("#FFFDF7"), true);
  k.dot(56, 70, 40, 24, C("#C8B5A2", 0.14));
  k.dot(64, 76, 18, 10, C("#C8B5A2", 0.12));
  k.dot(40, 34, 10, 6, C("#FFFFFF", 0.9));
  if (state !== "sleep") {
    const nori = [[35, 64], [50, 63], [65, 63.5], [66.5, 75], [66, 86.5], [50, 87.5], [34, 86.5], [33.5, 75]];
    k.poly(nori, C("#2F3A33"), true);
    k.line([[38, 70], [62, 69.5]], C("#FFFFFF", 0.08), 1);
    k.line([[37, 78], [63, 78.5]], C("#FFFFFF", 0.06), 1);
  }
  // 鉛筆輪廓：兩道略有偏移的線
  k.outline(pts, C(ink, 0.82), 1.9, true);
  const R2 = rng(29);
  k.outline(pts.map(([x, y]) => [x + (R2() - 0.5) * 1.6, y + (R2() - 0.5) * 1.6]), C(ink, 0.22), 1, true);
  drawFace(k, state, {
    eyeL: [40, 48], eyeR: [60, 48], mouth: [50, 55], cheekL: [30, 56], cheekR: [70, 56],
    ink: C(ink), lw: 2.1, cheek: C("#E8B4BC", 0.5), hl: C("#FFFFFF"), tongue: C("#E8A0A8"),
  });
  if (state === "sleep") PROP.blanket(k, 62, C("#E8B4BC", 0.95), C("#FFFFFF", 0.55), C(ink, 0.45));
  drawPose(k, state, {
    ink, skin: C("#FFFDF7"), arms: { L: [24, 70], R: [76, 70] },
    accent: { star: C("#E3C67E"), pencil: C("#E3C67E"), cup: C("#9EAF8C"), sand: C("#C8B5A2"), z: C("#8BA3BF") },
  });
  if (state !== "sleep") drawSeason(k, season, [50, 15], ink, 58, [24, 76]);
  else if (season === "xmas") drawSeason(k, season, [50, 15], ink, 58, [24, 76]);
  return dc.getImage();
}

// ---------- 麻糬 ----------
function drawMochi(state, season, S) {
  const dc = canvas(S, S), u = S / 100;
  const lying = state === "waiting";
  const T = lying ? (x, y) => [(50 + (x - 50) * 1.16) * u, (70 + (y - 60) * 0.66) * u] : (x, y) => [x * u, y * u];
  const k = makeKit(dc, u, T);
  const ink = "#59483F";
  const body = [];
  for (let i = 0; i < 28; i++) {
    const t = (i / 28) * Math.PI * 2, c = Math.cos(t), s = Math.sin(t);
    const x = 50 + 40 * Math.sign(c) * Math.pow(Math.abs(c), 0.82);
    const y = 62 + (s < 0 ? 31 : 24) * Math.sign(s) * Math.pow(Math.abs(s), s < 0 ? 0.95 : 0.7);
    body.push([x, y]);
  }
  k.dot(50, 90, 66, 8, C(ink, 0.07));
  k.poly(body.map(([x, y]) => [x + 1.5, y + 2.6]), C("#F3B5A5", 0.32), true);
  k.poly(body, C("#FFF6EC"), true);
  k.dot(54, 76, 58, 20, C("#F3B5A5", 0.13));
  k.dot(32, 44, 18, 10, C("#FFFFFF", 0.85));
  k.dot(46, 39, 5, 3.4, C("#FFFFFF", 0.9));
  k.outline(body, C(ink, 0.42), 1.6, true);
  // 嫩芽
  if (!lying && state !== "sleep") {
    k.curve([50, 32], [48.5, 25], [51, 19], C("#86AD8E"), 2.2);
    k.poly([[51, 19], [44, 18.5], [37, 13], [44, 11.5]], C("#A8C5AD"), true);
    k.poly([[51, 19], [58, 16], [66, 9], [57, 9.5]], C("#A8C5AD"), true);
    k.line([[50, 18.5], [42, 13.8]], C("#FFFFFF", 0.5), 0.8);
    k.line([[52, 17.5], [61, 11]], C("#FFFFFF", 0.5), 0.8);
  }
  drawFace(k, state, {
    eyeL: [40, 60], eyeR: [60, 60], mouth: [50, 66], cheekL: [30, 67], cheekR: [70, 67],
    ink: C(ink), lw: 2.2, cheek: C("#F3B5A5", 0.55), hl: C("#FFFFFF"), tongue: C("#F3A0A0"),
  });
  if (state === "sleep") PROP.blanket(k, 66, C("#D8C9E8", 0.97), C("#FFFFFF", 0.6), C(ink, 0.35));
  drawPose(k, state, {
    ink, skin: C("#FFF6EC"), arms: { L: [14, 70], R: [86, 70] },
    accent: { star: C("#F6D98E"), pencil: C("#F6E5B8"), cup: C("#D8C9E8"), sand: C("#F3B5A5"), z: C("#B6A3D6") },
    prop: state === "energetic" ? () => { PROP.heart(k, 84, 40, 4, C("#F3B5A5")); } : null,
  });
  if (state !== "sleep") drawSeason(k, season, [50, 30], ink, 70, [14, 86]);
  return dc.getImage();
}

// ---------- 像素寵物（24×24） ----------
const PIXEL_PALETTES = {
  gb: { screen: "#9BBC0F", fg: "#0F380F", dim: "#306230", empty: "#8BAC0F", body: "#C9DE7A", hi: "#E6F2B5", shade: "#6E9A2A", line: "#0F380F", accent: "#306230", frame2: "#306230" },
  cream: { screen: "#F3E6CC", fg: "#3A2A1E", dim: "#7A5E45", empty: "#E0CBA6", body: "#FFF8EA", hi: "#FFFFFF", shade: "#D9B98C", line: "#3A2A1E", accent: "#B5673F", frame2: "#C8A97E" },
  sakura: { screen: "#FBE4EC", fg: "#4A2333", dim: "#8C4A63", empty: "#F1C2D2", body: "#FFF6F9", hi: "#FFFFFF", shade: "#EBA9BF", line: "#4A2333", accent: "#C0567A", frame2: "#E8A3B9" },
  midnight: { screen: "#1C1636", fg: "#EDE7FF", dim: "#A99BE0", empty: "#3A2F6A", body: "#D3C8F5", hi: "#F5F1FF", shade: "#8C7AD8", line: "#0B0818", accent: "#FFC86B", frame2: "#5A4BA0" },
  glacier: { screen: "#E4F3FA", fg: "#0E2A3A", dim: "#3F7F9E", empty: "#BCDDEC", body: "#F6FCFF", hi: "#FFFFFF", shade: "#9ACDE2", line: "#0E2A3A", accent: "#2F8FBF", frame2: "#9ACDE2" },
};
const PIXEL_ALIAS = { default: "gb", gameboy: "gb", green: "gb", classic: "gb", brown: "cream", pink: "sakura", purple: "midnight", night: "midnight", blue: "glacier", ice: "glacier" };
function drawPixelPet(state, pal, size) {
  const N = 24, px = Math.max(1, Math.floor(size / N)), dc = canvas(N * px, N * px);
  const put = (x, y, hex) => { if (x < 0 || y < 0 || x >= N || y >= N) return; dc.setFillColor(C(hex)); dc.fillRect(new Rect(x * px, y * px, px, px)); };
  const many = (pts, hex) => pts.forEach(([x, y]) => put(x, y, hex));
  const lying = state === "waiting" || state === "sleep";
  const cy = lying ? 16.5 : 14.5, rx = lying ? 10.6 : 9.2, ry = lying ? 6.2 : 8.2;
  const inside = (x, y) => ((x + 0.5 - 12) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1;
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    if (!inside(x, y)) continue;
    const edge = !inside(x - 1, y) || !inside(x + 1, y) || !inside(x, y - 1) || !inside(x, y + 1);
    const nx = (x + 0.5 - 12) / rx, ny = (y + 0.5 - cy) / ry;
    put(x, y, edge ? pal.line : nx * 0.5 + ny > 0.62 ? pal.shade : nx + ny < -0.95 ? pal.hi : pal.body);
  }
  const top = Math.ceil(cy - ry), ey = Math.round(cy) - 1;
  // 腳
  if (!lying) many([[7, 22], [8, 22], [15, 22], [16, 22]], pal.line);
  // 嫩芽
  if (!lying) { many([[12, top - 1], [12, top - 2]], pal.shade); many([[13, top - 3], [14, top - 3], [14, top - 4], [15, top - 4], [10, top - 3], [11, top - 3], [10, top - 4]], pal.accent); }
  // 腮紅
  many([[6, ey + 2], [17, ey + 2]], pal.shade);
  const L = pal.line;
  const eyes = {
    energetic: () => many([[8, ey + 1], [9, ey], [10, ey + 1], [13, ey + 1], [14, ey], [15, ey + 1]], L),
    working: () => many([[9, ey], [9, ey + 1], [14, ey], [14, ey + 1]], L),
    tea: () => many([[8, ey], [9, ey + 1], [10, ey], [13, ey], [14, ey + 1], [15, ey]], L),
    tired: () => many([[8, ey], [9, ey], [10, ey], [9, ey + 1], [13, ey], [14, ey], [15, ey], [14, ey + 1]], L),
    waiting: () => many([[8, ey + 1], [9, ey + 1], [10, ey + 1], [13, ey + 1], [14, ey + 1], [15, ey + 1]], L),
    sleep: () => many([[8, ey + 1], [9, ey + 1], [10, ey + 1], [13, ey + 1], [14, ey + 1], [15, ey + 1]], L),
    stale: () => many([[9, ey - 1], [9, ey], [14, ey - 1], [14, ey]], L),
    nodata: () => many([[9, ey], [9, ey + 1], [14, ey], [14, ey + 1]], L),
  };
  (eyes[state] || eyes.working)();
  const my = ey + 3;
  if (state === "energetic") many([[11, my], [12, my], [11, my + 1], [12, my + 1]], L);
  else if (state === "tired") many([[10, my + 1], [11, my], [12, my + 1], [13, my]], L);
  else if (state === "stale") many([[11, my], [12, my], [11, my + 1], [12, my + 1]], pal.line);
  else many([[11, my], [12, my]], L);
  const A = pal.accent;
  if (state === "energetic") { many([[1, 4], [2, 3], [2, 4], [2, 5], [3, 4], [21, 2], [20, 3], [21, 3], [22, 3], [21, 4]], A); many([[3, 13], [2, 12], [1, 11], [20, 13], [21, 12], [22, 11]], L); }
  else if (state === "working") { many([[19, 15], [20, 14], [21, 13], [22, 12]], A); put(18, 16, L); }
  else if (state === "tea") { many([[18, 17], [19, 17], [20, 17], [21, 17], [18, 18], [21, 18], [18, 19], [21, 19], [19, 20], [20, 20], [22, 18]], L); many([[19, 18], [20, 18], [19, 19], [20, 19]], A); many([[19, 15], [20, 14], [20, 13]], pal.dim); }
  else if (state === "tired") many([[19, 4], [19, 5], [18, 5]], A);
  else if (state === "waiting") { many([[15, 5], [17, 5], [19, 5]], L); many([[20, 13], [21, 13], [22, 13], [21, 14], [21, 15], [20, 16], [21, 16], [22, 16]], L); }
  else if (state === "sleep") {
    for (let y = Math.round(cy); y < N - 1; y++) for (let x = 1; x < N - 1; x++) put(x, y, (x + y) % 4 === 0 ? pal.hi : A);
    for (let x = 1; x < N - 1; x++) put(x, Math.round(cy), L);
    many([[17, 3], [18, 3], [19, 3], [18, 4], [17, 5], [18, 5], [19, 5], [21, 0], [22, 0], [22, 1], [21, 2], [22, 2]], L);
  } else if (state === "stale") many([[20, 12], [21, 12], [22, 12], [21, 13], [21, 14], [20, 15], [21, 15], [22, 15]], L);
  else if (state === "nodata") many([[17, 1], [18, 1], [19, 2], [18, 3], [18, 5]], L);
  return dc.getImage();
}

// ============================================================
// 10. 共用元件（進度條、圓環、圖表）
// ============================================================
// 圖表：values 由舊到新，最後一筆是今天
function drawChart(o) {
  const { pts, w, h, st } = o;
  const dc = canvas(w, h);
  const n = pts.length, values = pts.map((p) => p.value);
  const topH = 12, labH = 12, ch = h - topH - labH;
  const gap = n > 14 ? (w > 260 ? 3 : 2) : 7;
  const bw = (w - gap * (n - 1)) / n;
  const max = Math.max(0, ...values);
  const maxI = max > 0 ? values.indexOf(max) : -1;
  if (st.base) st.base(dc, 0, topH + ch, w);
  values.forEach((v, i) => {
    const x = i * (bw + gap);
    if (v <= 0 || max <= 0) { st.zero(dc, x, topH + ch, bw); return; }
    const bh = Math.max(st.minH || 3, (v / max) * ch);
    st.bar(dc, x, topH + ch - bh, bw, bh, { today: i === n - 1, max: i === maxI });
  });
  // 日期標示
  const lab = (str, cx, align) => {
    const tw = 48;
    let x = cx - tw / 2;
    if (align === "left") x = cx; else if (align === "right") x = cx - tw;
    st.label(dc, str, new Rect(clamp(x, 0, w - tw), topH + ch + 2, tw, labH), align);
  };
  if (n <= 7) pts.forEach((p, i) => lab(i === n - 1 ? (st.todayWord || "今天") : (st.weekday ? st.weekday(p.date) : WEEK[p.date.getDay()]), i * (bw + gap) + bw / 2, "center"));
  else {
    const md = (d) => `${d.getMonth() + 1}/${d.getDate()}`;
    lab(md(pts[0].date), 0, "left");
    lab(md(pts[Math.floor(n / 2)].date), Math.floor(n / 2) * (bw + gap) + bw / 2, "center");
    lab(st.todayWord || "今天", w, "right");
  }
  // 最高用量標示
  if (maxI >= 0 && st.maxLabel) {
    const cx = maxI * (bw + gap) + bw / 2;
    const tw = 70;
    const align = cx < tw / 2 ? "left" : cx > w - tw / 2 ? "right" : "center";
    const x = align === "left" ? 0 : align === "right" ? w - tw : cx - tw / 2;
    st.maxLabel(dc, `${st.maxWord || "最高"} ${fmt(max)}`, new Rect(x, 0, tw, topH), align, cx);
  }
  return dc.getImage();
}

// ============================================================
// 11. 版面共用
// ============================================================
function tx(stack, str, font, color, o = {}) {
  const t = stack.addText(String(str));
  t.font = font;
  t.textColor = color;
  t.lineLimit = o.lines || 1;
  t.minimumScaleFactor = o.scale || 0.75;
  if (o.align === "center") t.centerAlignText(); else if (o.align === "right") t.rightAlignText();
  if (o.opacity != null) t.textOpacity = o.opacity;
  return t;
}
// 置中一行：左右彈性空白（Scriptable 直向堆疊預設靠左）
function centerLine(parent, str, font, color, o = {}) { const r = hs(parent); r.addSpacer(); const t = tx(r, str, font, color, { ...o, align: "center" }); r.addSpacer(); return t; }
function im(stack, image, w, h) { const i = stack.addImage(image); i.imageSize = new Size(w, h == null ? w : h); return i; }
function hs(parent, center = true) { const s = parent.addStack(); s.layoutHorizontally(); if (center) s.centerAlignContent(); return s; }
function vs(parent) { const s = parent.addStack(); s.layoutVertically(); return s; }
function fixedW(parent, w, vertical = true) { const s = parent.addStack(); if (vertical) s.layoutVertically(); else s.layoutHorizontally(); s.size = new Size(Math.max(1, Math.round(w)), 0); return s; }
function sym(stack, name, size, color) {
  try {
    const s = SFSymbol.named(name);
    if (!s) return null;
    s.applyFont(Font.semiboldSystemFont(size));
    const i = stack.addImage(s.image);
    i.imageSize = new Size(size, size);
    i.tintColor = color;
    return i;
  } catch (e) { return null; }
}
function mkColor(mode) {
  return (l, d, a = 1) => (mode === "light" ? new Color(l, a) : mode === "dark" ? new Color(d, a) : Color.dynamic(new Color(l, a), new Color(d, a)));
}

// ============================================================
// 12. 主題：日系繪本手帳（hand）
// ============================================================
const HAND = {
  bg: ["#FAF7F0", "#25221E"], ink: ["#4A4540", "#EDE6DA"], soft: ["#8F857B", "#A59C90"], warn: ["#C8443C", "#E07A6E"],
  matcha: "#9EAF8C", sakura: "#E8B4BC", milktea: "#C8B5A2", shu: "#C8443C", ai: "#8BA3BF", yamabuki: "#E3C67E",
};
const handSev = (s) => [HAND.matcha, HAND.yamabuki, "#E39AA6", HAND.shu, HAND.shu][s];
const handF = {
  title: (s) => new Font("Noteworthy-Bold", s), num: (s) => new Font("Noteworthy-Bold", s),
  text: (s) => Font.systemFont(s), bold: (s) => Font.semiboldSystemFont(s), light: (s) => Font.lightSystemFont(s),
};
function handPaper(ctx, o = {}) {
  const { w, h } = ctx.size;
  const dc = canvas(w, h);
  const R = rng(42);
  for (let x = 9; x < w; x += 13) for (let y = 9; y < h; y += 13) ell(dc, x, y, 1.1, 1.1, C("#9A8B78", 0.13));
  for (let i = 0; i < Math.round((w * h) / 900); i++) {
    const x = R() * w, y = R() * h, len = 2 + R() * 6, a = R() * Math.PI;
    strokeP(dc, polyline([[x, y], [x + Math.cos(a) * len, y + Math.sin(a) * len]]), C("#A89880", 0.07 + R() * 0.08), 0.6);
  }
  // 紙膠帶與季節小裝飾放在頂部中央（標題與狀態之間的留白）
  const tx0 = w * 0.5 - 22;
  if (o.tape) {
    fillP(dc, polygon([[tx0, -2], [tx0 + 40, -2], [tx0 + 36, 12], [tx0 - 4, 12]]), C(HAND.sakura, 0.4));
    for (let i = 0; i < 5; i++) ell(dc, tx0 + 2 + i * 8, 3 + (i % 2) * 3.5, 2.4, 2.4, C("#FFFFFF", 0.55));
  }
  const sx = tx0 + 52, sy = 8, s = ctx.season;
  const k = makeKit(dc, 1, (x, y) => [x, y]);
  if (o.tape && s) {
    if (s === "spring" || s === "newyear") { PROP.flower(k, sx, sy, 6, C(s === "spring" ? "#F4C3CE" : "#E57C8E", 0.8), C("#E3A33D", 0.8)); PROP.petal(k, sx + 12, sy + 6, C("#F4C3CE", 0.6)); }
    else if (s === "autumn") { PROP.maple(k, sx, sy, 5.5, C("#D9784A", 0.65)); PROP.maple(k, sx + 12, sy + 5, 3.5, C("#E3A33D", 0.6)); }
    else if (s === "winter" || s === "xmas") [[sx, sy, 4.5], [sx + 12, sy + 5, 3]].forEach(([x, y, r]) => {
      for (let a2 = 0; a2 < 3; a2++) { const t = (a2 * Math.PI) / 3; k.line([[x - Math.cos(t) * r, y - Math.sin(t) * r], [x + Math.cos(t) * r, y + Math.sin(t) * r]], C("#8BA3BF", 0.7), 1); }
    });
    else if (s === "summer") { k.curve([sx - 6, sy + 2], [sx + 2, sy - 4], [sx + 10, sy + 2], C("#8BA3BF", 0.55), 1.1); k.curve([sx - 2, sy + 7], [sx + 6, sy + 1], [sx + 14, sy + 7], C("#8BA3BF", 0.4), 1.1); }
  }
  return dc.getImage();
}
function handBrush(frac, w, h, hex, seed) {
  const dc = canvas(w, h + 4);
  const mid = h / 2 + 2;
  const R0 = rng(seed + 3);
  // 鉛筆底線
  const base = [];
  for (let x = 0; x <= w; x += 6) base.push([x, mid + 0.6 + (R0() - 0.5) * 0.8]);
  strokeP(dc, polyline(base), C("#B8A894", 0.55), 0.9);
  frac = clamp(frac, 0, 1);
  if (frac <= 0) return dc.getImage();
  const fw = Math.max(h * 0.9, w * frac);
  for (let layer = 0; layer < 3; layer++) {
    const R = rng(seed * 7 + layer);
    const topPts = [], botPts = [];
    const steps = Math.max(4, Math.round(fw / 8));
    for (let i = 0; i <= steps; i++) {
      const x = (fw * i) / steps, taper = i === 0 || i === steps ? 0.25 : 1;
      topPts.push([x, mid - (h / 2) * taper - (R() - 0.5) * 1.6 + layer * 0.4]);
      botPts.unshift([x, mid + (h / 2) * taper + (R() - 0.5) * 1.6 - layer * 0.4]);
    }
    fillP(dc, smoothClosed([...topPts, ...botPts]), C(hex, layer === 0 ? 0.42 : 0.3));
  }
  ell(dc, fw - h * 0.7, mid - h * 0.4, h * 0.8, h * 0.8, C(hex, 0.35)); // 筆尾積色
  return dc.getImage();
}
function handStamp(size, now) {
  const dc = canvas(size, size), c = size / 2;
  const k = makeKit(dc, 1, (x, y) => [x, y]);
  const R = rng(5);
  const ring = (r, a, w) => { const p = arcPts(c, c, r, 0, 360, 10).map(([x, y]) => [x + (R() - 0.5) * 0.7, y + (R() - 0.5) * 0.7]); strokeP(dc, smoothClosed(p), C(HAND.shu, a), w); };
  ring(c - 1.5, 0.85, 1.5);
  ring(c - 4, 0.45, 0.7);
  drawLabel(dc, `${now.getMonth() + 1}/${now.getDate()}`, new Rect(0, size * 0.29, size, size * 0.45), new Font("Noteworthy-Bold", size * 0.3), C(HAND.shu, 0.9));
  return dc.getImage();
}
function handStyleChart(ctx) {
  return {
    minH: 3, todayWord: "今天",
    base: (dc, x, y, w) => strokeP(dc, polyline([[0, y + 0.5], [w, y + 0.3]]), C("#B8A894", 0.6), 0.8),
    zero: (dc, x, y, bw) => ell(dc, x + bw / 2 - 1, y - 2.5, 2, 2, C("#B8A894", 0.6)),
    bar: (dc, x, y, bw, bh, f) => {
      const hex = f.today ? HAND.sakura : HAND.matcha;
      fillP(dc, polygon([[x, y + bh], [x + 0.4, y + 0.6], [x + bw, y], [x + bw - 0.3, y + bh]]), C(hex, 0.32));
      for (let s = 3; s < bw + bh; s += 3.2) {
        const p1 = s <= bh ? [x, y + bh - s] : [x + s - bh, y];
        const p2 = s <= bw ? [x + s, y + bh] : [x + bw, y + bh - (s - bw)];
        strokeP(dc, polyline([p1, p2]), C(hex, 0.85), 0.9);
      }
      strokeP(dc, polyline([[x, y + bh], [x + 0.3, y + 0.5], [x + bw, y], [x + bw - 0.2, y + bh]]), C("#6E655C", 0.55), 0.8);
    },
    label: (dc, str, rect, align) => drawLabel(dc, str, rect, Font.systemFont(8.5), C("#8F857B"), align),
    maxLabel: (dc, str, rect, align) => drawLabel(dc, str, rect, new Font("Noteworthy-Bold", 9), C(HAND.shu, 0.85), align),
  };
}
function handHeader(w, ctx, c, small) {
  const h = hs(w);
  tx(h, "Claude", handF.title(small ? 14 : 15), c.ink);
  if (!small) { h.addSpacer(5); tx(h, "用量手帳", handF.text(10.5), c.soft); }
  h.addSpacer();
  const sl = statusLabel(ctx.st);
  tx(h, small ? sl.short : sl.long, handF.text(small ? 8.5 : 9), sl.level === "ok" ? c.soft : c.warn, { scale: 0.7 });
  if (!small || ctx.size.w > 150) { h.addSpacer(5); im(h, handStamp(small ? 20 : 24, ctx.now), small ? 20 : 24); }
}
function handQuota(parent, ctx, c, q, W, o = {}) {
  const col = fixedW(parent, W);
  const barH = o.bar || (o.tight ? 6 : 8);
  const r1 = hs(col);
  tx(r1, q.label, handF.bold(o.small ? 10 : 11), c.ink);
  r1.addSpacer(4);
  if (q.valid) tx(r1, q.word, handF.text(8.5), c.soft);
  r1.addSpacer();
  tx(r1, pctText(q.value), handF.num(o.big || 17), q.valid ? c.ink : c.soft);
  im(col, handBrush(q.valid ? q.value / 100 : 0, W, barH, handSev(sevOf(q.used)), q.kind === "week" ? 9 : 4), W, barH + 4);
  const rl = resetLine(q, o.short ? "short" : "long");
  tx(col, rl, handF.text(o.small ? 8.5 : 9), q.valid && q.reset && q.reset.passed ? c.warn : c.soft);
}
function handSmall(w, ctx, c) {
  const { w: cw, h: H } = ctx.inner, tight = H < 130;
  handHeader(w, ctx, c, true);
  w.addSpacer();
  const top = hs(w);
  const ms = tight ? 38 : 50;
  if (ctx.showMascot) { im(top, drawOnigiri(ctx.mood.state, ctx.season, ms * 2), ms); top.addSpacer(6); }
  const big = vs(top);
  const s = ctx.q.session;
  tx(big, `5 小時・${s.word}`, handF.text(9), c.soft);
  tx(big, pctText(s.value), handF.num(tight ? 24 : 30), s.valid ? c.ink : c.soft);
  top.addSpacer();
  w.addSpacer(2);
  im(w, handBrush(s.valid ? s.value / 100 : 0, cw, 8, handSev(sevOf(s.used)), 4), cw, 12);
  tx(w, resetLine(s, "short"), handF.text(9), s.valid && s.reset && s.reset.passed ? c.warn : c.soft);
  w.addSpacer();
  const wk = ctx.q.week;
  const r = hs(w);
  tx(r, `每週・${wk.word}`, handF.text(10), c.ink);
  r.addSpacer();
  tx(r, pctText(wk.value), handF.num(17), wk.valid ? c.ink : c.soft);
  im(w, handBrush(wk.valid ? wk.value / 100 : 0, cw, 6, handSev(sevOf(wk.used)), 9), cw, 10);
  if (!tight) tx(w, resetLine(wk, "short"), handF.text(8.5), c.soft);
}
function handMedium(w, ctx, c) {
  const { w: cw, h: H } = ctx.inner, tight = H < 135;
  handHeader(w, ctx, c, false);
  w.addSpacer();
  const row = hs(w);
  const ms = ctx.showMascot ? (tight ? 58 : 76) : 0;
  if (ms) { im(row, drawOnigiri(ctx.mood.state, ctx.season, ms * 2), ms); row.addSpacer(12); }
  const W = cw - ms - (ms ? 12 : 0);
  const col = fixedW(row, W);
  handQuota(col, ctx, c, ctx.q.session, W, { big: tight ? 15 : 19, tight });
  col.addSpacer(tight ? 3 : 7);
  handQuota(col, ctx, c, ctx.q.week, W, { big: tight ? 15 : 19, tight });
  w.addSpacer();
  const f = hs(w);
  if (!ctx.compact) { tx(f, `「${caption(ctx)}」`, handF.text(10), c.soft, { scale: 0.7 }); f.addSpacer(6); }
  f.addSpacer();
  const t = ctx.data ? ctx.data.today : bucket({});
  tx(f, `今日 ${fmt(t.tokens)} tokens・${t.replies} 則`, handF.text(10), c.ink, { scale: 0.7 });
}
function handLarge(w, ctx, c) {
  const { w: cw, h: H } = ctx.inner, tight = H < 330;
  const charts = ctx.p.chart === "both" ? ["7d", "30d"] : [ctx.p.chart];
  const ms = ctx.showMascot ? (tight ? 52 : 66) : 0;
  const fixed = 26 + Math.max(ms, 58) + 46 + 84 + charts.length * 14;
  const chH = Math.round(clamp((H - fixed - 30 - (charts.length - 1) * 4) / charts.length, 30, charts.length === 2 ? 56 : 104));
  handHeader(w, ctx, c, false);
  w.addSpacer();
  const hero = hs(w);
  const t = ctx.data ? ctx.data.today : bucket({});
  if (ms) { im(hero, drawOnigiri(ctx.mood.state, ctx.season, ms * 2), ms); hero.addSpacer(12); }
  const hc = vs(hero);
  if (!ctx.compact) { tx(hc, caption(ctx), handF.bold(13), c.ink); hc.addSpacer(3); }
  const r1 = hs(hc);
  tx(r1, fmt(t.tokens), handF.num(22), c.ink);
  r1.addSpacer(4);
  tx(r1, "今日處理 tokens", handF.text(9.5), c.soft);
  tx(hc, `輸出 ${fmt(t.output)}・快取讀取 ${Math.round(cacheShare(t) * 100)}%・${t.replies} 則回覆`, handF.text(9.5), c.soft, { scale: 0.7 });
  hero.addSpacer();
  w.addSpacer();
  const qr = hs(w, false);
  const half = (cw - 14) / 2;
  handQuota(qr, ctx, c, ctx.q.session, half, { big: 18 });
  qr.addSpacer(14);
  handQuota(qr, ctx, c, ctx.q.week, half, { big: 18 });
  w.addSpacer();
  charts.forEach((ch, i) => {
    const th = hs(w);
    tx(th, ch === "7d" ? "近 7 天" : "近 30 天", handF.bold(10.5), c.ink);
    th.addSpacer(4);
    tx(th, "每日處理 tokens", handF.text(9), c.soft);
    th.addSpacer();
    im(w, drawChart({ pts: series(ctx.data, ch === "7d" ? 7 : 30, ctx.now), w: cw, h: chH, st: handStyleChart(ctx) }), cw, chH);
    if (i < charts.length - 1) w.addSpacer(4);
  });
  w.addSpacer();
  const bot = hs(w, false);
  const mcol = fixedW(bot, cw * 0.56);
  tx(mcol, "模型分布", handF.bold(10.5), c.ink);
  mcol.addSpacer(2);
  const shares = modelShares(ctx.data, tight ? 2 : 3);
  if (!shares.length) tx(mcol, "尚無資料", handF.text(9.5), c.soft);
  shares.forEach((m, i) => {
    const r = hs(mcol);
    tx(fixedW(r, 70), m.name, handF.text(9.5), c.ink, { scale: 0.7 });
    im(r, handBrush(m.share, cw * 0.56 - 108, 5, [HAND.matcha, HAND.sakura, HAND.ai, HAND.milktea][i % 4], 20 + i), cw * 0.56 - 108, 9);
    r.addSpacer(4);
    tx(r, `${Math.round(m.share * 100)}%`, handF.num(10.5), c.soft);
  });
  bot.addSpacer();
  const notes = vs(bot);
  const note = (label, value, hex) => {
    const n = notes.addStack();
    n.layoutVertically();
    n.backgroundColor = C(hex, 0.3);
    n.cornerRadius = 2;
    n.setPadding(4, 8, 4, 8);
    n.size = new Size(cw * 0.4, 0);
    tx(n, label, handF.text(8), c.soft);
    tx(n, value, handF.num(14), c.ink);
  };
  const l30 = ctx.data ? ctx.data.last30 : bucket({});
  note("30 天 API 等值・估算", fmtMoney(l30.cost), HAND.yamabuki);
  notes.addSpacer(4);
  note("30 天快取讀取比例", `${Math.round(cacheShare(l30) * 100)}%`, HAND.sakura);
  tx(notes, "＊估算值，非訂閱實際扣款", handF.text(7.5), c.soft);
}

// ============================================================
// 13. 主題：奶油療癒（mochi）
// ============================================================
const MOCHI = {
  bgTop: ["#FFF8EF", "#2C2522"], bgBot: ["#FBEFE7", "#231E1C"], ink: ["#59483F", "#F4E9DC"], soft: ["#A08D80", "#B3A397"],
  card: ["#FFFFFF", "#3A312D"], warn: ["#D9705E", "#F0907E"],
  peach: "#F3B5A5", butter: "#F6E5B8", sage: "#A8C5AD", lavender: "#D8C9E8", cocoa: "#59483F",
};
const mochiSev = (s) => [MOCHI.sage, "#EBCB7E", MOCHI.peach, "#E8907F", "#E07A6B"][s];
const mochiF = {
  title: (s) => Font.heavyRoundedSystemFont(s), num: (s) => Font.heavyRoundedSystemFont(s),
  text: (s) => Font.mediumRoundedSystemFont(s), bold: (s) => Font.boldRoundedSystemFont(s),
};
function mochiRing(frac, size, hex) {
  const dc = canvas(size, size), lw = Math.max(5, size * 0.13), r = size / 2 - lw / 2 - 1;
  strokeP(dc, polygon(arcPts(size / 2, size / 2, r, 0, 360, 3)), C(MOCHI.peach, 0.22), lw);
  arcStroke(dc, size / 2, size / 2, r, clamp(frac, 0, 1) * 360, C(hex), lw);
  return dc.getImage();
}
function mochiRingBlock(parent, ctx, c, q, size, extra = 12) {
  const col = fixedW(parent, size + extra);
  const top = hs(col);
  top.addSpacer();
  const z = top.addStack();
  z.size = new Size(size, size);
  z.backgroundImage = mochiRing(q.valid ? q.value / 100 : 0, size, mochiSev(sevOf(q.used)));
  z.layoutVertically();
  z.centerAlignContent();
  const zz = hs(z); zz.addSpacer(); tx(zz, pctText(q.value), mochiF.num(size * 0.27), q.valid ? c.ink : c.soft); zz.addSpacer();
  const zw = hs(z); zw.addSpacer(); tx(zw, q.word, mochiF.text(Math.max(8, size * 0.15)), c.soft); zw.addSpacer();
  top.addSpacer();
  col.addSpacer(3);
  centerLine(col, q.label, mochiF.bold(10), c.ink);
  centerLine(col, resetLine(q, "short"), mochiF.text(8.5), q.valid && q.reset && q.reset.passed ? c.warn : c.soft, { scale: 0.65 });
}
function mochiBubble(parent, c, str, size = 10, lines = 1) {
  const r = hs(parent);
  const d1 = r.addStack(); d1.size = new Size(4, 4); d1.cornerRadius = 2; d1.backgroundColor = c.card;
  r.addSpacer(2);
  const d2 = r.addStack(); d2.size = new Size(7, 7); d2.cornerRadius = 3.5; d2.backgroundColor = c.card;
  r.addSpacer(3);
  const b = r.addStack();
  b.backgroundColor = c.card;
  b.cornerRadius = 11;
  b.setPadding(4, 9, 4, 9);
  tx(b, str, mochiF.text(size), c.ink, { scale: 0.7, lines });
  return r;
}
function mochiChip(parent, c, str) {
  const b = parent.addStack();
  b.backgroundColor = c.chip;
  b.cornerRadius = 8;
  b.setPadding(2, 7, 2, 7);
  tx(b, str, mochiF.bold(9), c.ink, { scale: 0.7 });
}
function mochiHeader(w, ctx, c) {
  const h = hs(w);
  tx(h, "Claude", mochiF.title(14), c.ink);
  h.addSpacer(4);
  tx(h, "用量", mochiF.text(10), c.soft);
  h.addSpacer();
  const sl = statusLabel(ctx.st);
  tx(h, ctx.fam === "small" ? sl.short : sl.long, mochiF.text(9), sl.level === "ok" ? c.soft : c.warn, { scale: 0.7 });
}
function mochiStyleChart() {
  return {
    minH: 4, todayWord: "今天",
    zero: (dc, x, y, bw) => ell(dc, x + bw / 2 - 1.2, y - 2.6, 2.4, 2.4, C(MOCHI.peach, 0.35)),
    bar: (dc, x, y, bw, bh, f) => roundRect(dc, x, y, bw, bh, bw / 2, C(f.today ? MOCHI.peach : MOCHI.sage, f.today ? 1 : 0.85)),
    label: (dc, str, rect, align) => drawLabel(dc, str, rect, Font.mediumRoundedSystemFont(8.5), C("#A08D80"), align),
    maxLabel: (dc, str, rect, align) => drawLabel(dc, `♡ ${str}`, rect, Font.boldRoundedSystemFont(8.5), C("#D9705E"), align),
  };
}
function mochiSmall(w, ctx, c) {
  const { w: cw, h: H } = ctx.inner;
  const ms = ctx.showMascot ? (H < 130 ? 38 : 48) : 0;
  const top = hs(w);
  if (ms) { im(top, drawMochi(ctx.mood.state, ctx.season, ms * 2), ms); top.addSpacer(6); }
  const tc = vs(top);
  tx(tc, "Claude", mochiF.title(14), c.ink);
  const sl = statusLabel(ctx.st);
  tx(tc, sl.short, mochiF.text(9), sl.level === "ok" ? c.soft : c.warn);
  top.addSpacer();
  w.addSpacer();
  const rs = Math.floor(Math.min(64, (cw - 6) / 2 - 10, H - Math.max(ms, 34) - 36));
  const r = hs(w, false);
  r.addSpacer();
  mochiRingBlock(r, ctx, c, ctx.q.session, rs, 10);
  r.addSpacer(6);
  mochiRingBlock(r, ctx, c, ctx.q.week, rs, 10);
  r.addSpacer();
  w.addSpacer();
}
function mochiMedium(w, ctx, c) {
  const { w: cw, h: H } = ctx.inner;
  const rs = Math.round(clamp(H - 82, 44, 64));
  const ms = ctx.showMascot ? Math.round(rs + 14) : 0;
  mochiHeader(w, ctx, c);
  w.addSpacer();
  const row = hs(w);
  if (ms) { im(row, drawMochi(ctx.mood.state, ctx.season, ms * 2), ms); row.addSpacer(8); }
  const t = ctx.data ? ctx.data.today : bucket({});
  const mid = vs(row);
  tx(mid, "今日處理", mochiF.text(9.5), c.soft);
  tx(mid, fmt(t.tokens), mochiF.num(24), c.ink);
  tx(mid, `輸出 ${fmt(t.output)}・${t.replies} 則`, mochiF.text(9.5), c.soft, { scale: 0.7 });
  row.addSpacer();
  mochiRingBlock(row, ctx, c, ctx.q.session, rs);
  row.addSpacer(4);
  mochiRingBlock(row, ctx, c, ctx.q.week, rs);
  w.addSpacer();
  if (!ctx.compact) { const f = hs(w); mochiBubble(f, c, caption(ctx), 10); f.addSpacer(); }
}
function mochiLarge(w, ctx, c) {
  const { w: cw, h: H } = ctx.inner, tight = H < 330;
  const ms = ctx.showMascot ? (tight ? 60 : 76) : 0;
  const rs = tight ? 54 : 64;
  const fixed = 18 + Math.max(ms, 68) + 16 + rs + 28 + 14 + 26;
  const chH = Math.round(clamp(H - fixed - 30, 36, 100));
  mochiHeader(w, ctx, c);
  w.addSpacer();
  const hero = hs(w);
  hero.backgroundColor = c.card;
  hero.cornerRadius = 18;
  hero.setPadding(8, 10, 8, 12);
  if (ms) { im(hero, drawMochi(ctx.mood.state, ctx.season, ms * 2), ms); hero.addSpacer(8); }
  const hc = vs(hero);
  if (!ctx.compact) { tx(hc, caption(ctx), mochiF.bold(13), c.ink); hc.addSpacer(4); }
  const t = ctx.data ? ctx.data.today : bucket({});
  const r1 = hs(hc);
  tx(r1, fmt(t.tokens), mochiF.num(22), c.ink);
  r1.addSpacer(4);
  tx(r1, "今日處理 tokens", mochiF.text(9.5), c.soft);
  hc.addSpacer(4);
  const chips = hs(hc);
  mochiChip(chips, c, `輸出 ${fmt(t.output)}`); chips.addSpacer(4);
  mochiChip(chips, c, `快取 ${Math.round(cacheShare(t) * 100)}%`); chips.addSpacer(4);
  mochiChip(chips, c, `${t.replies} 則`);
  hero.addSpacer();
  w.addSpacer();
  const rr = hs(w, false);
  mochiRingBlock(rr, ctx, c, ctx.q.session, rs);
  rr.addSpacer(8);
  mochiRingBlock(rr, ctx, c, ctx.q.week, rs);
  rr.addSpacer();
  const side = vs(rr);
  const l30 = ctx.data ? ctx.data.last30 : bucket({});
  tx(side, "30 天 API 等值（估算）", mochiF.text(9), c.soft);
  tx(side, fmtMoney(l30.cost), mochiF.num(18), c.ink);
  tx(side, "非訂閱實際扣款", mochiF.text(8), c.soft);
  side.addSpacer(5);
  tx(side, "30 天快取讀取", mochiF.text(9), c.soft);
  tx(side, `${Math.round(cacheShare(l30) * 100)}%`, mochiF.num(18), c.ink);
  w.addSpacer();
  const ch = ctx.p.chart === "7d" ? "7d" : "30d";
  const th = hs(w);
  tx(th, ch === "7d" ? "近 7 天" : "近 30 天", mochiF.bold(10.5), c.ink);
  th.addSpacer(4);
  tx(th, "每日處理 tokens", mochiF.text(9), c.soft);
  th.addSpacer();
  im(w, drawChart({ pts: series(ctx.data, ch === "7d" ? 7 : 30, ctx.now), w: cw, h: chH, st: mochiStyleChart() }), cw, chH);
  w.addSpacer();
  const shares = modelShares(ctx.data, 3);
  if (shares.length) {
    const cols = [MOCHI.peach, MOCHI.sage, MOCHI.lavender, MOCHI.butter];
    const dc = canvas(cw, 8);
    let x = 0;
    shares.forEach((m, i) => { const ww = Math.max(2, cw * m.share - (i < shares.length - 1 ? 2 : 0)); roundRect(dc, x, 0, ww, 8, 4, C(cols[i % 4])); x += cw * m.share; });
    im(w, dc.getImage(), cw, 8);
    w.addSpacer(4);
    const lg = hs(w);
    shares.forEach((m, i) => {
      const d = lg.addStack(); d.size = new Size(7, 7); d.cornerRadius = 3.5; d.backgroundColor = C(cols[i % 4]);
      lg.addSpacer(3);
      tx(lg, `${m.name} ${Math.round(m.share * 100)}%`, mochiF.text(9), c.soft, { scale: 0.6 });
      if (i < shares.length - 1) lg.addSpacer(8);
    });
    lg.addSpacer();
  }
}

// ============================================================
// 14. 主題：復古電子寵物（pixel）
// ============================================================
function pixelPal(ctx) {
  let key = PIXEL_ALIAS[ctx.p.palette] || ctx.p.palette;
  if (!PIXEL_PALETTES[key]) key = ctx.p.mode === "dark" ? "midnight" : "gb";
  return PIXEL_PALETTES[key];
}
const pixF = {
  text: (s) => Font.mediumMonospacedSystemFont(s), bold: (s) => Font.boldMonospacedSystemFont(s), heavy: (s) => Font.heavyMonospacedSystemFont(s),
};
function pixelFrame(ctx, pal) {
  const { w, h } = ctx.size, dc = canvas(w, h), s = 2;
  dc.setFillColor(C(pal.screen)); dc.fillRect(new Rect(0, 0, w, h));
  const rectLine = (inset, thick, hex) => {
    dc.setFillColor(C(hex));
    dc.fillRect(new Rect(inset + s, inset, w - 2 * inset - 2 * s, thick));
    dc.fillRect(new Rect(inset + s, h - inset - thick, w - 2 * inset - 2 * s, thick));
    dc.fillRect(new Rect(inset, inset + s, thick, h - 2 * inset - 2 * s));
    dc.fillRect(new Rect(w - inset - thick, inset + s, thick, h - 2 * inset - 2 * s));
  };
  rectLine(5, 2 * s, pal.fg);
  rectLine(5 + 3 * s, s, pal.frame2);
  return dc.getImage();
}
function pixSeg(frac, w, h, pal, segs = 20) {
  const dc = canvas(w, h), gap = 1.5, sw = (w - gap * (segs - 1)) / segs;
  const v = clamp(frac, 0, 1) * 100;
  const full = v <= 0 ? 0 : v >= 100 ? segs : Math.max(1, Math.floor(v / (100 / segs)));
  for (let i = 0; i < segs; i++) { dc.setFillColor(C(i < full ? pal.fg : pal.empty)); dc.fillRect(new Rect(i * (sw + gap), 0, sw, h)); }
  return dc.getImage();
}
const HEART = [".XX.XX.", "XXXXXXX", "XXXXXXX", ".XXXXX.", "..XXX..", "...X..."];
// 5 顆愛心＝100%，以半顆為單位無條件捨去（不誇大），只要大於 0 至少顯示半顆
function pixHearts(value, pal, s = 2) {
  const n = 5, dc = canvas((n * 8 - 1) * s, 6 * s);
  let halves = isNum(value) ? Math.floor(clamp(value, 0, 100) / 10) : 0;
  if (isNum(value) && value > 0 && halves === 0) halves = 1;
  for (let i = 0; i < n; i++) HEART.forEach((row, y) => [...row].forEach((ch, x) => {
    if (ch !== "X") return;
    const filled = halves >= i * 2 + 2 || (halves === i * 2 + 1 && x <= 3);
    dc.setFillColor(C(filled ? pal.fg : pal.empty));
    dc.fillRect(new Rect((i * 8 + x) * s, y * s, s, s));
  }));
  return dc.getImage();
}
function pixLabel(stack, str, s, hex) { const p = pixImg(str, s, C(hex)); return im(stack, p.image, p.w, p.h); }
function pixelStyleChart(pal) {
  return {
    minH: 2, todayWord: "NOW", maxWord: "MAX",
    weekday: (d) => String(d.getDate()),
    base: (dc, x, y, w) => { dc.setFillColor(C(pal.dim)); dc.fillRect(new Rect(0, y, w, 1)); },
    zero: () => {},
    bar: (dc, x, y, bw, bh, f) => {
      const step = 3, blocks = Math.max(1, Math.round(bh / step));
      for (let b = 0; b < blocks; b++) { dc.setFillColor(C(f.today ? pal.accent : pal.fg)); dc.fillRect(new Rect(Math.round(x), y + bh - (b + 1) * step + 1, Math.max(1, Math.floor(bw)), step - 1)); }
    },
    label: (dc, str, rect, align) => {
      const s = 1, tw = pixW(str, s);
      const x = align === "left" ? rect.x : align === "right" ? rect.x + rect.width - tw : rect.x + (rect.width - tw) / 2;
      pixText(dc, str, Math.round(x), rect.y + 3, s, C(pal.dim));
    },
    maxLabel: (dc, str, rect, align) => {
      const s = 1, tw = pixW(str, s);
      const x = align === "left" ? rect.x : align === "right" ? rect.x + rect.width - tw : rect.x + (rect.width - tw) / 2;
      pixText(dc, str, Math.round(x), rect.y + 4, s, C(pal.fg));
    },
  };
}
function pixHeader(w, ctx, pal, c) {
  const h = hs(w);
  pixLabel(h, "CLAUDE", 2, pal.fg);
  h.addSpacer();
  const sl = statusLabel(ctx.st);
  tx(h, `${sl.level === "ok" ? "" : "! "}${ctx.fam === "small" ? sl.short : sl.long}`, pixF.bold(8.5), sl.level === "ok" ? c.dim : c.fg, { scale: 0.6 });
}
function pixStat(parent, ctx, pal, c, q, tag, W, big) {
  const col = fixedW(parent, W);
  const r = hs(col);
  pixLabel(r, tag, 2, pal.fg);
  r.addSpacer(6);
  pixLabel(r, q.valid ? `${pctNum(q.value)}%` : "--", big ? 3 : 2, pal.fg);
  r.addSpacer();
  tx(r, q.valid ? q.word : "無資料", pixF.text(8.5), c.dim);
  col.addSpacer(3);
  im(col, pixSeg(q.valid ? q.value / 100 : 0, W, big ? 8 : 6, pal), W, big ? 8 : 6);
  col.addSpacer(3);
  const rr = hs(col);
  if (q.valid && q.reset && !q.reset.passed && q.reset.diff < DAY) {
    tx(rr, "回復 ", pixF.text(9), c.dim);
    const d = rr.addDate(q.resetAt);
    d.applyTimerStyle();
    d.font = pixF.bold(9);
    d.textColor = c.dim;
  } else tx(rr, q.valid && q.reset ? (q.reset.passed ? "已到回復時間，等待同步" : `回復 ${q.reset.dateShort} ${q.reset.time}`) : resetLine(q, "short"), pixF.text(9), c.dim);
}
function pixDialog(w, ctx, pal, c, extra) {
  const box = hs(w);
  box.borderColor = c.fg;
  box.borderWidth = 2;
  box.cornerRadius = 1;
  box.setPadding(4, 7, 4, 7);
  tx(box, `▶ ${caption(ctx)}`, pixF.bold(9.5), c.fg, { scale: 0.65 });
  box.addSpacer();
  if (extra) tx(box, extra, pixF.text(8.5), c.dim);
}
function pixSmall(w, ctx, pal, c) {
  const { w: cw, h: H } = ctx.inner, tight = H < 125;
  pixHeader(w, ctx, pal, c);
  w.addSpacer();
  const top = hs(w);
  const ss = 48; // 24×24 × 2，整數倍放大保持像素清晰
  if (ctx.showMascot) { im(top, drawPixelPet(ctx.mood.state, pal, ss), ss); top.addSpacer(6); }
  if (!ctx.compact) tx(top, caption(ctx), pixF.bold(9), c.fg, { lines: 3, scale: 0.7 });
  top.addSpacer();
  w.addSpacer();
  const pw = pixW("100%", 2);
  const hw = Math.max(40, Math.min(78, cw - 14 - 6 - pw - 4));
  [["HP", ctx.q.session], ["MP", ctx.q.week]].forEach(([tag, q], i) => {
    const r = hs(w);
    pixLabel(r, tag, 2, pal.fg);
    r.addSpacer(6);
    im(r, pixHearts(q.value, pal, 2), hw, (hw * 12) / 78);
    r.addSpacer();
    pixLabel(r, q.valid ? `${pctNum(q.value)}%` : "--", 2, pal.fg);
    w.addSpacer(i ? 4 : 5);
  });
  const s = ctx.q.session;
  const ft = hs(w);
  if (s.valid && s.reset && !s.reset.passed && s.reset.diff < DAY) {
    tx(ft, "HP回復 ", pixF.text(8.5), c.dim);
    const d = ft.addDate(s.resetAt); d.applyTimerStyle(); d.font = pixF.bold(8.5); d.textColor = c.dim;
  } else tx(ft, resetLine(s, "short"), pixF.text(8.5), c.dim);
  ft.addSpacer();
  tx(ft, ctx.display === "remaining" ? "剩餘" : "已用", pixF.text(8), c.dim);
}
function pixMedium(w, ctx, pal, c, inLarge) {
  const { w: cw, h: H } = ctx.inner;
  const bs = inLarge ? (H < 300 ? 64 : 80) : Math.round(clamp(H - 58, 56, 84));
  pixHeader(w, ctx, pal, c);
  if (inLarge) w.addSpacer(6); else w.addSpacer();
  const row = hs(w);
  let used = 0;
  if (ctx.showMascot) {
    const box = row.addStack();
    box.size = new Size(bs, bs);
    box.borderColor = c.fg; box.borderWidth = 2; box.cornerRadius = 1;
    box.centerAlignContent();
    const ps = Math.floor((bs - 8) / 24) * 24 || 48;
    im(box, drawPixelPet(ctx.mood.state, pal, ps), ps);
    row.addSpacer(10);
    used = bs + 10;
  }
  const W = cw - used;
  const col = fixedW(row, W);
  pixStat(col, ctx, pal, c, ctx.q.session, "HP", W, bs >= 72);
  col.addSpacer(bs >= 72 ? 8 : 5);
  pixStat(col, ctx, pal, c, ctx.q.week, "MP", W, bs >= 72);
  if (inLarge) w.addSpacer(6); else w.addSpacer();
  const t = ctx.data ? ctx.data.today : bucket({});
  if (!ctx.compact) pixDialog(w, ctx, pal, c, `EXP+${fmt(t.tokens)} ⚔${t.replies}`);
}
function pixLarge(w, ctx, pal, c) {
  const { w: cw, h: H } = ctx.inner, tight = H < 300;
  const fixed = 12 + (tight ? 64 : 80) + 12 + 24 + 50 + 12 + (tight ? 34 : 46);
  const chH = Math.round(clamp(H - fixed - 26, 34, 96));
  pixMedium(w, ctx, pal, c, true);
  w.addSpacer();
  const t = ctx.data ? ctx.data.today : bucket({});
  const l30 = ctx.data ? ctx.data.last30 : bucket({});
  const r = hs(w, false);
  const cell = (label, value, cn) => {
    const b = r.addStack();
    b.layoutVertically();
    b.borderColor = c.fg; b.borderWidth = 1.5; b.cornerRadius = 1;
    b.setPadding(4, 5, 4, 5);
    b.size = new Size((cw - 12) / 4, 0);
    if (/^[A-Z$]+$/.test(label)) pixLabel(b, label, 1, pal.dim); else tx(b, label, pixF.text(8), c.dim);
    b.addSpacer(2);
    tx(b, value, pixF.heavy(12), c.fg, { scale: 0.6 });
    if (cn) tx(b, cn, pixF.text(7.5), c.dim, { scale: 0.6 });
  };
  cell("EXP", fmt(t.tokens), "今日處理"); r.addSpacer(4);
  cell("OUT", fmt(t.output), "今日輸出"); r.addSpacer(4);
  cell("CACHE", `${Math.round(cacheShare(t) * 100)}%`, "快取讀取"); r.addSpacer(4);
  cell("冒險次數", `${t.replies}`, "今日回覆");
  w.addSpacer();
  const ch = ctx.p.chart === "7d" ? "7d" : "30d";
  const th = hs(w);
  pixLabel(th, ch === "7d" ? "LOG 7D" : "LOG 30D", 1, pal.fg);
  th.addSpacer();
  tx(th, "每日處理 tokens", pixF.text(8), c.dim);
  w.addSpacer(2);
  im(w, drawChart({ pts: series(ctx.data, ch === "7d" ? 7 : 30, ctx.now), w: cw, h: chH, st: pixelStyleChart(pal) }), cw, chH);
  w.addSpacer();
  const party = hs(w, false);
  const pc = fixedW(party, cw * 0.62);
  pixLabel(pc, "PARTY", 1, pal.fg);
  pc.addSpacer(3);
  modelShares(ctx.data, tight ? 2 : 3).forEach((m) => {
    const rr = hs(pc);
    tx(fixedW(rr, 66), m.name.toUpperCase(), pixF.bold(8.5), c.fg, { scale: 0.6 });
    im(rr, pixSeg(m.share, cw * 0.62 - 100, 5, pal, 10), cw * 0.62 - 100, 5);
    rr.addSpacer(4);
    pixLabel(rr, `${Math.round(m.share * 100)}%`, 1, pal.dim);
  });
  party.addSpacer();
  const g = vs(party);
  pixLabel(g, "GOLD", 1, pal.fg);
  tx(g, fmtMoney(l30.cost), pixF.heavy(14), c.fg);
  tx(g, "API 等值估算", pixF.text(7.5), c.dim);
  tx(g, "非實際扣款", pixF.text(7.5), c.dim);
}

// ============================================================
// 15. 主題：原生極簡（ios）
// ============================================================
const IOS_ACCENTS = {
  default: { a5: "#FF9500", aw: "#5E5CE6" }, claude: { a5: "#D97757", aw: "#B58863" },
  ocean: { a5: "#30B0C7", aw: "#007AFF" }, mono: { a5: "#A1A1A6", aw: "#6E6E73" },
};
const IOS = { bg: ["#FFFFFF", "#1C1C1E"], card: ["#F2F2F7", "#2C2C2E"], label: ["#000000", "#FFFFFF"], sec: ["#8E8E93", "#98989F"], danger: "#FF3B30" };
const iosF = {
  title: (s) => Font.semiboldSystemFont(s), num: (s) => Font.boldRoundedSystemFont(s),
  text: (s) => Font.systemFont(s), bold: (s) => Font.semiboldSystemFont(s), med: (s) => Font.mediumSystemFont(s),
};
// ---- iOS 玻璃（glass）：沿用極簡版面，換成霧面玻璃材質 ----
// Scriptable 無法透出真正的桌布，這裡以漸層＋模糊光暈＋霧面＋邊緣反光模擬玻璃質感
const GLASS = {
  aurora: { stops: ["#101C3A", "#1E2F5C", "#2A2350"], blobs: [["#7F5AF0", 0.6], ["#2CB1BC", 0.55], ["#FF6AC1", 0.4], ["#3A86FF", 0.5]], dark: false, a5: "#FFB86B", aw: "#9AD0FF" },
  sunset: { stops: ["#2B1055", "#6A2C82", "#B8456F"], blobs: [["#FF9A62", 0.6], ["#FF5E8A", 0.5], ["#8E54E9", 0.5], ["#FFD166", 0.35]], dark: false, a5: "#FFD166", aw: "#FFFFFF" },
  ocean: { stops: ["#0B1E3F", "#123E6B", "#175E78"], blobs: [["#38B6FF", 0.55], ["#00E0C6", 0.45], ["#5B6CFF", 0.5], ["#A0E9FF", 0.3]], dark: false, a5: "#7CF5D8", aw: "#AFC4FF" },
  graphite: { stops: ["#17181B", "#222328", "#2B2D33"], blobs: [["#5E6472", 0.55], ["#3A4A6B", 0.5], ["#6B5B73", 0.4], ["#8A8F98", 0.3]], dark: false, a5: "#FF9F0A", aw: "#9C9AFF" },
  frost: { stops: ["#E6ECF5", "#F3EFF7", "#E8F2EF"], blobs: [["#AFC0FF", 0.6], ["#FFC2D9", 0.55], ["#B5DBFF", 0.55], ["#C8E8BA", 0.45]], dark: true, a5: "#F08300", aw: "#5856D6" },
};
const hexRGB = (h) => { const n = parseInt(h.replace("#", ""), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
function lerpHex(stops, t) {
  const seg = (stops.length - 1) * clamp(t, 0, 1), i = Math.min(stops.length - 2, Math.floor(seg)), f = seg - i;
  const a = hexRGB(stops[i]), b = hexRGB(stops[i + 1]);
  return "#" + a.map((v, k) => Math.round(v + (b[k] - v) * f).toString(16).padStart(2, "0")).join("");
}
function glassBg(ctx, g) {
  const { w, h } = ctx.size, dc = canvas(w, h);
  const n = 40;
  for (let i = 0; i < n; i++) { dc.setFillColor(C(lerpHex(g.stops, i / (n - 1)))); dc.fillRect(new Rect(0, (h * i) / n, w, h / n + 1)); }
  // 模糊光暈：同心橢圓疊出柔和邊緣
  const pos = [[0.12, 0.15, 0.62], [0.9, 0.2, 0.55], [0.3, 1.0, 0.7], [0.8, 0.92, 0.5]];
  g.blobs.forEach(([hex, a], i) => {
    const [px, py, pr] = pos[i], R = Math.max(w, h) * pr * 0.5;
    for (let k = 22; k >= 1; k--) { const r = (R * k) / 22; ell(dc, px * w - r, py * h - r * 0.75, 2 * r, 1.5 * r, C(hex, (a / 22) * 1.5)); }
  });
  dc.setFillColor(C("#FFFFFF", g.dark ? 0.28 : 0.05)); // 霧面
  dc.fillRect(new Rect(0, 0, w, h));
  fillP(dc, polygon([[0, 0], [w * 0.5, 0], [w * 0.22, h], [0, h]]), C("#FFFFFF", g.dark ? 0.12 : 0.045)); // 斜向反光
  const rim = new Path();
  rim.addRoundedRect(new Rect(0.8, 0.8, w - 1.6, h - 1.6), 22, 22);
  strokeP(dc, rim, C("#FFFFFF", g.dark ? 0.8 : 0.3), 1.4); // 玻璃邊緣
  return dc.getImage();
}
function iosRings(ctx, size, acc) {
  const dc = canvas(size, size), c = size / 2;
  const lw = size * 0.13, gap = size * 0.03, g = ctx.glass;
  [[ctx.q.session, acc.a5, c - lw / 2 - 1], [ctx.q.week, acc.aw, c - lw * 1.5 - gap - 1]].forEach(([q, hex, r]) => {
    strokeP(dc, polygon(arcPts(c, c, r, 0, 360, 3)), g ? C(g.dark ? "#000000" : "#FFFFFF", g.dark ? 0.08 : 0.18) : C(hex, 0.2), lw);
    const col = sevOf(q.used) >= 3 ? IOS.danger : hex;
    if (!q.valid) return;
    const deg = clamp(q.value, 0, 100) * 3.6;
    arcStroke(dc, c, c, r, deg, C(col), lw);
    if (g && deg > 0) { // 光澤：外緣細高光
      const hl = Math.max(1, lw * 0.22);
      const pts = arcPts(c, c, r + lw * 0.26, 0, Math.min(deg, 359.5), 2);
      strokeP(dc, polyline(pts), C("#FFFFFF", 0.45), hl);
    }
  });
  return dc.getImage();
}
function iosHeader(w, ctx, c, acc) {
  const h = hs(w);
  sym(h, "sparkle", 12, C(acc.a5));
  h.addSpacer(4);
  tx(h, "Claude", iosF.title(13), c.label);
  h.addSpacer();
  const sl = statusLabel(ctx.st);
  if (sl.level !== "ok") { sym(h, sl.level === "error" ? "exclamationmark.triangle.fill" : "clock.badge.exclamationmark", 10, C(sl.level === "error" ? IOS.danger : "#FF9500")); h.addSpacer(3); }
  tx(h, ctx.fam === "small" ? sl.short : sl.long, iosF.text(10), c.sec, { scale: 0.7 });
}
function iosMetric(parent, ctx, c, q, hex, symName, W, o = {}) {
  const r = fixedW(parent, W, false);
  r.centerAlignContent();
  const dot = r.addStack(); dot.size = new Size(8, 8); dot.cornerRadius = 4; dot.backgroundColor = C(hex);
  r.addSpacer(6);
  const l = vs(r);
  tx(l, `${q.label}・${q.word}`, iosF.med(o.lab || 11), c.label);
  tx(l, resetLine(q, o.short ? "short" : "long"), iosF.text(o.sub || 9.5), q.valid && q.reset && q.reset.passed ? C("#FF9500") : c.sec, { scale: 0.7 });
  r.addSpacer();
  tx(r, pctText(q.value), iosF.num(o.big || 22), q.valid ? (sevOf(q.used) >= 3 ? C(IOS.danger) : c.label) : c.sec);
}
function iosStyleChart(acc, g) {
  const lab = g ? (g.dark ? C("#1C1C1E", 0.55) : C("#FFFFFF", 0.7)) : C("#8E8E93");
  const bar = (today) => (g ? (today ? C(acc.a5) : C(g.dark ? "#1C1C1E" : "#FFFFFF", g.dark ? 0.28 : 0.5)) : C(acc.a5, today ? 1 : 0.45));
  return {
    minH: 3, todayWord: "今天",
    base: (dc, x, y, w) => { dc.setFillColor(g ? C(g.dark ? "#000000" : "#FFFFFF", 0.25) : C("#8E8E93", 0.3)); dc.fillRect(new Rect(0, y, w, 0.8)); },
    zero: () => {},
    bar: (dc, x, y, bw, bh, f) => roundRect(dc, x, y, bw, bh, Math.min(3, bw / 2), bar(f.today)),
    label: (dc, str, rect, align) => drawLabel(dc, str, rect, Font.mediumSystemFont(8.5), lab, align),
    maxLabel: (dc, str, rect, align) => drawLabel(dc, str, rect, Font.semiboldSystemFont(8.5), lab, align),
  };
}
function iosSmall(w, ctx, c, acc) {
  const { w: cw, h: H } = ctx.inner;
  iosHeader(w, ctx, c, acc);
  w.addSpacer();
  const r = hs(w);
  const rs = Math.floor(Math.min(80, H - 46, cw - 60));
  im(r, iosRings(ctx, rs * 2, acc), rs);
  r.addSpacer(10);
  const col = vs(r);
  [[ctx.q.session, acc.a5], [ctx.q.week, acc.aw]].forEach(([q, hex], i) => {
    const l = hs(col);
    const d = l.addStack(); d.size = new Size(6, 6); d.cornerRadius = 3; d.backgroundColor = C(hex);
    l.addSpacer(4);
    tx(l, `${q.short}・${q.word}`, iosF.med(10), c.sec);
    tx(col, pctText(q.value), iosF.num(rs >= 70 ? 22 : 19), q.valid ? (sevOf(q.used) >= 3 ? C(IOS.danger) : c.label) : c.sec);
    if (!i) col.addSpacer(3);
  });
  r.addSpacer();
  w.addSpacer();
  const f = hs(w);
  if (ctx.glass) {
    const g = new LinearGradient(); g.colors = c.glassGrad; g.locations = [0, 1];
    f.backgroundGradient = g; f.borderColor = c.border; f.borderWidth = 0.8; f.cornerRadius = 10; f.setPadding(3, 8, 3, 8);
  }
  sym(f, "arrow.clockwise", 9, c.sec);
  f.addSpacer(3);
  tx(f, resetLine(ctx.q.session, "short"), iosF.text(10), c.sec);
  if (ctx.glass) f.addSpacer();
}
function iosMedium(w, ctx, c, acc) {
  const { w: cw, h: H } = ctx.inner;
  iosHeader(w, ctx, c, acc);
  w.addSpacer();
  const row = hs(w);
  const rs = Math.round(clamp(H - 30, 84, 112));
  im(row, iosRings(ctx, rs * 2, acc), rs);
  row.addSpacer(16);
  const W = cw - rs - 16;
  // 右欄與圓環同高，三列平均分布，避免上下留白
  const col = ctx.glass ? iosCard(row, c, W) : fixedW(row, W);
  col.size = new Size(W, rs);
  const roomy = rs >= 100;
  if (ctx.glass) col.setPadding(roomy ? 10 : 7, 12, roomy ? 10 : 7, 12);
  const IW = ctx.glass ? W - 24 : W;
  const o2 = { big: IW >= 180 ? (roomy ? 27 : 23) : 21, lab: roomy ? 12.5 : 11.5, sub: roomy ? 10.5 : 9.5, short: IW < 230 };
  iosMetric(col, ctx, c, ctx.q.session, acc.a5, "clock", IW, o2);
  col.addSpacer();
  iosMetric(col, ctx, c, ctx.q.week, acc.aw, "calendar", IW, o2);
  col.addSpacer();
  const t = ctx.data ? ctx.data.today : bucket({});
  const tr = hs(col);
  sym(tr, "text.bubble", roomy ? 11 : 10, c.sec);
  tr.addSpacer(4);
  tx(tr, `今日 ${fmt(t.tokens)}・輸出 ${fmt(t.output)}・${t.replies} 則`, iosF.text(roomy ? 10.5 : 9.5), c.sec, { scale: 0.65 });
  w.addSpacer();
}
function iosCard(parent, c, W) {
  const s = parent.addStack();
  s.layoutVertically();
  if (c.glassGrad) {
    const g = new LinearGradient();
    g.colors = c.glassGrad;
    g.locations = [0, 1];
    s.backgroundGradient = g;
    s.borderColor = c.border;
    s.borderWidth = 0.8;
    s.cornerRadius = 16;
  } else {
    s.backgroundColor = c.card;
    s.cornerRadius = 14;
  }
  s.setPadding(8, 10, 8, 10);
  if (W) s.size = new Size(W, 0);
  return s;
}
function iosLarge(w, ctx, c, acc) {
  const { w: cw, h: H } = ctx.inner, tight = H < 320;
  const rs = tight ? 80 : 100;
  const fixed = 16 + rs + 32 + 82;
  const chH = Math.round(clamp(H - fixed - 30, 40, 110));
  iosHeader(w, ctx, c, acc);
  w.addSpacer();
  const row = hs(w);
  im(row, iosRings(ctx, rs * 2, acc), rs);
  row.addSpacer(16);
  const W = cw - rs - 16;
  const col = ctx.glass ? iosCard(row, c, W) : fixedW(row, W);
  col.size = new Size(W, rs);
  if (ctx.glass) col.setPadding(10, 12, 10, 12);
  const IW = ctx.glass ? W - 24 : W;
  const o2 = { big: IW >= 180 ? (tight ? 24 : 28) : 21, lab: tight ? 11.5 : 12.5, sub: tight ? 9.5 : 10.5, short: IW < 230 };
  col.addSpacer();
  iosMetric(col, ctx, c, ctx.q.session, acc.a5, "clock", IW, o2);
  col.addSpacer();
  iosMetric(col, ctx, c, ctx.q.week, acc.aw, "calendar", IW, o2);
  col.addSpacer();
  w.addSpacer();
  const card = iosCard(w, c);
  const ch = ctx.p.chart === "7d" ? "7d" : "30d";
  const th = hs(card);
  tx(th, "每日處理 tokens", iosF.bold(11), c.label);
  th.addSpacer();
  tx(th, ch === "7d" ? "近 7 天" : "近 30 天", iosF.text(10), c.sec);
  card.addSpacer(2);
  im(card, drawChart({ pts: series(ctx.data, ch === "7d" ? 7 : 30, ctx.now), w: cw - 20, h: chH, st: iosStyleChart(acc, ctx.glass) }), cw - 20, chH);
  w.addSpacer();
  const bot = hs(w, false);
  const half = (cw - 8) / 2;
  const t = ctx.data ? ctx.data.today : bucket({});
  const l30 = ctx.data ? ctx.data.last30 : bucket({});
  const a = iosCard(bot, c, half);
  tx(a, "今日", iosF.text(10), c.sec);
  tx(a, `${fmt(t.tokens)}`, iosF.num(20), c.label);
  tx(a, `輸出 ${fmt(t.output)}・快取 ${Math.round(cacheShare(t) * 100)}%`, iosF.text(9.5), c.sec, { scale: 0.7 });
  tx(a, `${t.replies} 則回覆`, iosF.text(9.5), c.sec);
  bot.addSpacer(8);
  const b = iosCard(bot, c, half);
  tx(b, "模型分布", iosF.text(10), c.sec);
  const shares = modelShares(ctx.data, tight ? 2 : 3);
  if (!shares.length) tx(b, "尚無資料", iosF.text(10), c.sec);
  shares.forEach((m) => {
    const r = hs(b);
    tx(r, m.name, iosF.med(10), c.label, { scale: 0.7 });
    r.addSpacer();
    tx(r, `${Math.round(m.share * 100)}%`, iosF.text(10), c.sec);
  });
  b.addSpacer(2);
  tx(b, `API 等值估算 ${fmtMoney(l30.cost)}`, iosF.text(9), c.sec, { scale: 0.7 });
}

// ============================================================
// 16. 鎖定畫面（單色，所有主題共用）
// ============================================================
function lockRing(frac, size, dim) {
  const dc = canvas(size, size), lw = size * 0.085, r = size / 2 - lw / 2 - 1;
  strokeP(dc, polygon(arcPts(size / 2, size / 2, r, 0, 360, 3)), C("#FFFFFF", 0.22), lw);
  arcStroke(dc, size / 2, size / 2, r, clamp(frac, 0, 1) * 360, C("#FFFFFF", dim ? 0.55 : 1), lw);
  return dc.getImage();
}
function lockBar(frac, w, h, dim) {
  const dc = canvas(w, h);
  roundRect(dc, 0, 0, w, h, h / 2, C("#FFFFFF", 0.22));
  frac = clamp(frac, 0, 1);
  if (frac > 0) roundRect(dc, 0, 0, Math.max(h, w * frac), h, h / 2, C("#FFFFFF", dim ? 0.55 : 1));
  return dc.getImage();
}
function lockScreen(w, ctx) {
  const white = Color.white();
  const sl = statusLabel(ctx.st);
  const stale = !ctx.data || ctx.st.key === "expired" || ctx.st.key === "delayed";
  const fam = ctx.fam;
  if (fam === "accessoryCircular") {
    w.addAccessoryWidgetBackground = true;
    const q = ctx.p.limit === "week" ? ctx.q.week : ctx.q.session;
    const size = ctx.size.w;
    w.backgroundImage = lockRing(q.valid ? q.value / 100 : 0, size, stale);
    w.addSpacer();
    centerLine(w, q.kind === "week" ? "週" : "5h", Font.semiboldSystemFont(10), white, { opacity: 0.8 });
    centerLine(w, q.valid ? `${pctNum(q.value)}` : "—", Font.boldRoundedSystemFont(20), white, { scale: 0.6 });
    centerLine(w, !ctx.data ? "無資料" : stale ? "未更新" : q.valid && q.reset && q.reset.passed ? "待更新" : q.word, Font.mediumSystemFont(8), white, { opacity: 0.75 });
    w.addSpacer();
  } else if (fam === "accessoryInline") {
    const parts = [];
    [ctx.q.session, ctx.q.week].forEach((q) => { if (q.valid) parts.push(`${q.short} ${pctNum(q.value)}%`); });
    let tail = "";
    if (!ctx.data) tail = "無資料";
    else if (stale) tail = "未更新";
    else if (ctx.q.session.valid && ctx.q.session.reset && !ctx.q.session.reset.passed) tail = `${ctx.q.session.reset.relShort}後重置`;
    tx(w, `${ctx.display === "remaining" ? "剩餘" : "已用"} ${parts.join("・") || "Claude"}${tail ? "・" + tail : ""}`, Font.semiboldSystemFont(12), white);
  } else {
    const h = hs(w);
    tx(h, "Claude", Font.boldSystemFont(12), white);
    h.addSpacer(4);
    tx(h, ctx.display === "remaining" ? "剩餘" : "已用", Font.mediumSystemFont(9), white, { opacity: 0.7 });
    h.addSpacer();
    tx(h, sl.short, Font.mediumSystemFont(9), white, { opacity: sl.level === "ok" ? 0.7 : 1 });
    w.addSpacer(3);
    const barW = Math.round(ctx.size.w * 0.36);
    [ctx.q.session, ctx.q.week].forEach((q, i) => {
      const r = hs(w);
      tx(fixedW(r, 18), q.short, Font.semiboldSystemFont(10), white);
      im(r, lockBar(q.valid ? q.value / 100 : 0, barW, 6, stale), barW, 6);
      r.addSpacer(5);
      tx(fixedW(r, 30), q.valid ? `${pctNum(q.value)}%` : "—", Font.boldRoundedSystemFont(11), white);
      tx(r, resetLine(q, "short"), Font.mediumSystemFont(8.5), white, { opacity: 0.7, scale: 0.6 });
      r.addSpacer();
      if (!i) w.addSpacer(3);
    });
  }
}

// ============================================================
// 17. 組合小工具
// ============================================================
function buildCtx({ fam, params, res, now }) {
  now = now || new Date();
  const p = params;
  const theme = p.theme;
  const display = p.display === "auto" ? (theme === "pixel" ? "remaining" : "used") : p.display;
  const data = res.data;
  const st = statusOf(res, now);
  const q = { session: quotaOf(data, "session", now, display), week: quotaOf(data, "week", now, display) };
  const season = theme === "hand" || theme === "mochi" ? (p.season === "off" ? null : p.season === "auto" ? autoSeason(now) : p.season) : null;
  const ctx = { now, p, theme, display, res, data, st, q, fam, size: widgetSize(fam), season, compact: p.compact, showMascot: p.mascot !== "off" && !p.compact };
  ctx.mood = moodOf(ctx);
  return ctx;
}
function buildWidget(ctx) {
  const w = new ListWidget();
  const pad = (t, l, b, r) => { w.setPadding(t, l, b, r); ctx.inner = { w: ctx.size.w - l - r, h: ctx.size.h - t - b }; };
  w.url = TAP_URL;
  if (ctx.fam.startsWith("accessory")) {
    w.setPadding(0, 0, 0, 0);
    lockScreen(w, ctx);
  } else {
    const col = mkColor(ctx.p.mode);
    if (ctx.theme === "pixel") {
      const pal = pixelPal(ctx);
      const c = { fg: C(pal.fg), dim: C(pal.dim) };
      w.backgroundImage = pixelFrame(ctx, pal);
      pad(16, 16, 16, 16);
      (ctx.fam === "small" ? pixSmall : ctx.fam === "medium" ? pixMedium : pixLarge)(w, ctx, pal, c);
    } else if (ctx.theme === "glass") {
      const g = GLASS[ctx.p.palette] || (ctx.p.mode === "light" ? GLASS.frost : ctx.p.mode === "dark" ? GLASS.graphite : GLASS.aurora);
      ctx.glass = g;
      const ink = g.dark ? "#1C1C1E" : "#FFFFFF";
      const c = {
        label: C(ink), sec: C(ink, g.dark ? 0.6 : 0.72),
        glassGrad: [C("#FFFFFF", g.dark ? 0.62 : 0.24), C("#FFFFFF", g.dark ? 0.38 : 0.08)],
        border: C("#FFFFFF", g.dark ? 0.85 : 0.32),
      };
      w.backgroundImage = glassBg(ctx, g);
      pad(14, 14, 14, 14);
      (ctx.fam === "small" ? iosSmall : ctx.fam === "medium" ? iosMedium : iosLarge)(w, ctx, c, { a5: g.a5, aw: g.aw });
    } else if (ctx.theme === "ios") {
      const acc = IOS_ACCENTS[ctx.p.palette] || IOS_ACCENTS.default;
      const c = { label: col(...IOS.label), sec: col(...IOS.sec), card: col(...IOS.card) };
      w.backgroundColor = col(...IOS.bg);
      pad(14, 14, 14, 14);
      (ctx.fam === "small" ? iosSmall : ctx.fam === "medium" ? iosMedium : iosLarge)(w, ctx, c, acc);
    } else if (ctx.theme === "mochi") {
      const c = { ink: col(...MOCHI.ink), soft: col(...MOCHI.soft), warn: col(...MOCHI.warn), card: col(MOCHI.card[0], MOCHI.card[1], 0.82), chip: col("#F6E5B8", "#4A3F38", 0.7) };
      const g = new LinearGradient();
      g.colors = [col(...MOCHI.bgTop), col(...MOCHI.bgBot)];
      g.locations = [0, 1];
      w.backgroundGradient = g;
      pad(12, 14, 12, 14);
      (ctx.fam === "small" ? mochiSmall : ctx.fam === "medium" ? mochiMedium : mochiLarge)(w, ctx, c);
    } else {
      const c = { ink: col(...HAND.ink), soft: col(...HAND.soft), warn: col(...HAND.warn) };
      w.backgroundColor = col(...HAND.bg);
      w.backgroundImage = handPaper(ctx, { tape: ctx.fam !== "small" });
      const hp = ctx.fam === "small" ? 12 : 14;
      pad(12, hp, 12, hp);
      (ctx.fam === "small" ? handSmall : ctx.fam === "medium" ? handMedium : handLarge)(w, ctx, c);
    }
  }
  // 建議更新時間：一般 5 分鐘；接近重置時在重置後 1 分鐘（iOS 實際更新時機由系統決定）
  let next = Date.now() + REFRESH_MIN * MIN;
  [ctx.q.session, ctx.q.week].forEach((q) => { if (q.resetAt && q.resetAt - ctx.now > 0) next = Math.min(next, q.resetAt.getTime() + MIN); });
  w.refreshAfterDate = new Date(next);
  return w;
}

// ============================================================
// 18. 測試資料、預覽選單、更新、Siri
// ============================================================
function sampleRes(scn, now) {
  if (scn === "nodata") return { data: null, source: "none", issue: "missing" };
  const pct = { normal: [32, 18], low: [86, 64], full: [100, 91], stale: [41, 22], corrupt: [32, 18], syncfail: [32, 18], q25: [25, 10], q50: [50, 20], q75: [75, 30], q90: [90, 40], q99: [99, 50] }[scn] || [32, 18];
  const gen = new Date(now.getTime() - (scn === "stale" ? 5 * HOUR : 3 * MIN));
  const nextTue = new Date(now.getFullYear(), now.getMonth(), now.getDate() + ((9 - now.getDay()) % 7 || 7), 2, 0);
  const daily = [];
  for (let i = 29; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
    const v = i % 6 === 4 ? 0 : Math.round((Math.sin(i * 0.7) + 1.3) * 420000 + (i === 9 ? 1.4e6 : 0));
    daily.push({ date: ymd(d), tokens: v, output: Math.round(v * 0.012), replies: Math.round(v / 40000) });
  }
  const raw = {
    generated: gen.toISOString(),
    today: { input: 1200, output: 18400, cache_write: 210000, cache_read: 1350000, replies: 38, cost: 2.31 },
    last30: { input: 52000, output: 640000, cache_write: 4.2e6, cache_read: 2.9e7, replies: 1120, cost: 48.6 },
    daily, models: [{ name: "claude-opus-5-5", tokens: 2.4e7, cost: 40 }, { name: "claude-sonnet-5-5", tokens: 8e6, cost: 7 }, { name: "claude-haiku-5-5", tokens: 1.9e6, cost: 1.6 }],
    limits: [
      { kind: "week", percent: pct[1], resets_at: nextTue.toISOString() },
      { kind: "session", percent: pct[0], resets_at: new Date(now.getTime() + 2 * HOUR + 15 * MIN).toISOString() },
    ],
  };
  return { data: normalize(raw), source: "sample", issue: scn === "corrupt" ? "corrupt" : scn === "syncfail" ? "syncfail" : null };
}
const MENU = {
  theme: [["hand", "日系繪本手帳"], ["mochi", "奶油療癒"], ["pixel", "復古電子寵物"], ["ios", "原生極簡"], ["glass", "iOS 玻璃"]],
  palette: { pixel: [["gb", "經典綠"], ["cream", "奶油棕"], ["sakura", "櫻花粉"], ["midnight", "午夜紫"], ["glacier", "冰川藍"]], ios: [["default", "系統橘紫"], ["claude", "Claude 陶土"], ["ocean", "海洋藍"], ["mono", "單色"]], glass: [["aurora", "極光"], ["sunset", "夕陽"], ["ocean", "海洋"], ["graphite", "石墨"], ["frost", "霜白（淺色）"]] },
  fam: [["small", "小"], ["medium", "中"], ["large", "大"], ["accessoryCircular", "鎖定・圓形"], ["accessoryRectangular", "鎖定・長方形"], ["accessoryInline", "鎖定・單行"]],
  mode: [["auto", "跟隨系統"], ["light", "淺色"], ["dark", "深色"]],
  display: [["auto", "主題預設"], ["used", "已使用"], ["remaining", "剩餘"]],
  season: [["auto", "自動"], ["off", "關閉"], ["spring", "春"], ["summer", "夏"], ["autumn", "秋"], ["winter", "冬"], ["xmas", "聖誕"], ["newyear", "新年"]],
  chart: [["30d", "近 30 天"], ["7d", "近 7 天"], ["both", "兩者（大型手帳）"]],
  limit: [["5h", "5 小時"], ["week", "每週"]],
  data: [["real", "實際資料"], ["normal", "測試・正常"], ["q25", "測試・25%"], ["q50", "測試・50%"], ["q75", "測試・75%"], ["q90", "測試・90%"], ["q99", "測試・99%"], ["low", "測試・額度偏低"], ["full", "測試・額度用完"], ["stale", "測試・資料過期"], ["syncfail", "測試・iCloud 失敗"], ["corrupt", "測試・JSON 異常"], ["nodata", "測試・無資料"]],
};
const nameOf = (list, v) => ((list || []).find((x) => x[0] === v) || [v, v])[1];
async function choose(title, list) {
  const a = new Alert();
  a.title = title;
  list.forEach((x) => a.addAction(x[1]));
  a.addCancelAction("取消");
  const i = await a.presentSheet();
  return i >= 0 ? list[i][0] : null;
}
async function present(w, fam) {
  const fn = { small: "presentSmall", medium: "presentMedium", large: "presentLarge", accessoryCircular: "presentAccessoryCircular", accessoryRectangular: "presentAccessoryRectangular", accessoryInline: "presentAccessoryInline" }[fam];
  if (typeof w[fn] === "function") return w[fn]();
  const a = new Alert();
  a.title = "無法預覽";
  a.message = "目前的 Scriptable 版本不支援在 App 內預覽鎖定畫面小工具，請直接加到鎖定畫面查看。";
  a.addAction("好");
  await a.presentAlert();
}
async function checkUpdate() {
  let code = null, src = "";
  for (const url of UPDATE_URLS) {
    try {
      const r = new Request(url);
      r.timeoutInterval = 15;
      const t = await r.loadString();
      if (t && t.includes(SCRIPT_MARK) && r.response && r.response.statusCode === 200) { code = t; src = url; break; }
    } catch (e) {}
  }
  const a = new Alert();
  if (!code) { a.title = "更新失敗"; a.message = "無法下載最新版本，請確認網路後再試。"; a.addAction("好"); return a.presentAlert(); }
  const m = code.match(/const VERSION = "([^"]+)"/);
  const remote = m ? m[1] : "?";
  a.title = remote === VERSION ? "已是最新版本" : `發現新版本 ${remote}`;
  a.message = `目前版本 ${VERSION}${remote === VERSION ? "，仍可重新安裝。" : ""}\n來源：${src.includes("/main/") ? "main" : "開發分支"}`;
  a.addAction("下載並覆蓋");
  a.addCancelAction("取消");
  if ((await a.presentAlert()) !== 0) return;
  try {
    const fm = module.filename.includes("Mobile Documents") ? FileManager.iCloud() : FileManager.local();
    fm.writeString(module.filename, code);
    const ok = new Alert(); ok.title = "更新完成"; ok.message = "請關閉後重新執行，小工具會在下次刷新時套用。"; ok.addAction("好"); await ok.presentAlert();
  } catch (e) {
    const er = new Alert(); er.title = "寫入失敗"; er.message = String(e); er.addAction("好"); await er.presentAlert();
  }
}
async function runMenu(baseParams) {
  const s = { ...baseParams, fam: "medium", data: "real" };
  let real = null;
  while (true) {
    const a = new Alert();
    a.title = `Claude 用量小工具 v${VERSION}`;
    a.message = `Parameter：\n${paramString(s)}`;
    const items = [
      ["preview", "預覽"],
      ["theme", `主題：${nameOf(MENU.theme, s.theme)}`],
      ...(MENU.palette[s.theme] ? [["palette", `配色：${nameOf(MENU.palette[s.theme], s.palette === "default" && s.theme === "pixel" ? "gb" : s.palette)}`]] : []),
      ["fam", `尺寸：${nameOf(MENU.fam, s.fam)}`],
      ["mode", `外觀：${nameOf(MENU.mode, s.mode)}`],
      ["display", `額度顯示：${nameOf(MENU.display, s.display)}`],
      ["data", `資料：${nameOf(MENU.data, s.data)}`],
      ...(s.theme === "hand" || s.theme === "mochi" ? [["season", `季節裝飾：${nameOf(MENU.season, s.season)}`]] : []),
      ["chart", `大型圖表：${nameOf(MENU.chart, s.chart)}`],
      ["limit", `鎖定圓形：${nameOf(MENU.limit, s.limit)}`],
      ["mascot", `角色：${s.mascot === "off" ? "隱藏" : "顯示"}`],
      ["compact", `精簡模式：${s.compact ? "開" : "關"}`],
      ["copy", "複製 Parameter"],
      ["diag", "診斷（同步問題）"],
      ["update", "檢查更新"],
    ];
    items.forEach((x) => a.addAction(x[1]));
    a.addCancelAction("完成");
    const i = await a.presentSheet();
    if (i < 0) return;
    const key = items[i][0];
    if (key === "preview") {
      const now = new Date();
      let res;
      if (s.data === "real") res = real || (real = await loadData());
      else res = sampleRes(s.data, now);
      const ctx = buildCtx({ fam: s.fam, params: s, res, now });
      await present(buildWidget(ctx), s.fam);
    } else if (key === "copy") {
      Pasteboard.copyString(paramString(s));
      const ok = new Alert(); ok.title = "已複製"; ok.message = `${paramString(s)}\n\n貼到小工具的「Parameter」欄位即可。`; ok.addAction("好"); await ok.presentAlert();
    } else if (key === "update") await checkUpdate();
    else if (key === "diag") await showDiag();
    else if (key === "mascot") s.mascot = s.mascot === "off" ? "on" : "off";
    else if (key === "compact") s.compact = !s.compact;
    else {
      const list = key === "palette" ? MENU.palette[s.theme] : MENU[key];
      const v = await choose(items[i][1].split("：")[0], list);
      if (v !== null) { s[key] = v; if (key === "theme") s.palette = "default"; }
    }
  }
}
function siriSummary(ctx) {
  if (!ctx.data) return "目前還沒有 Claude 用量資料。";
  const parts = [];
  [ctx.q.session, ctx.q.week].forEach((q) => {
    if (!q.valid) return;
    let s = `${q.kind === "week" ? "每週" : "五小時"}額度已使用百分之${pctNum(q.used)}`;
    if (q.reset && !q.reset.passed) s += q.reset.diff < DAY ? `，${q.reset.rel}後重置` : `，${q.reset.abs}重置`;
    parts.push(s);
  });
  const n = ctx.data.today.tokens;
  const spoken = n >= 1e8 ? `${(n / 1e8).toFixed(1).replace(/\.0$/, "")} 億` : n >= 1e4 ? `${Math.round(n / 1e4)} 萬` : `${Math.round(n)}`;
  parts.push(`今天處理了 ${spoken} 個 token`);
  const sl = statusLabel(ctx.st);
  if (sl.level !== "ok") parts.push(`注意：${sl.long}`);
  return parts.join("。") + "。";
}

// ============================================================
// 19. 進入點
// ============================================================
async function main() {
  const params = parseParams(typeof args !== "undefined" ? args.widgetParameter : "");
  if (config.runsInApp && !config.runsInWidget) {
    await runMenu(params);
    return;
  }
  const res = await loadData();
  const fam = config.widgetFamily || "medium";
  let widget;
  try {
    widget = buildWidget(buildCtx({ fam, params, res }));
  } catch (e) {
    // 任何繪製錯誤都不讓小工具變空白
    widget = new ListWidget();
    widget.backgroundColor = Color.dynamic(new Color("#FAF7F0"), new Color("#25221E"));
    tx(widget, "Claude 用量", Font.semiboldSystemFont(13), Color.dynamic(new Color("#4A4540"), new Color("#EDE6DA")));
    tx(widget, `顯示錯誤：${String(e).slice(0, 80)}`, Font.systemFont(10), Color.gray(), { lines: 3 });
  }
  if (config.runsInWidget) Script.setWidget(widget);
  else if (config.runsWithSiri || config.runsInActionExtension) {
    const text = siriSummary(buildCtx({ fam: "medium", params, res }));
    Script.setShortcutOutput(text);
    if (config.runsWithSiri) Speech.speak(text);
  } else await widget.presentMedium();
}
await main();
Script.complete();
