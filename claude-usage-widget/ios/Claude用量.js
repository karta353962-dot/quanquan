// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: deep-brown; icon-glyph: chart-bar;

// Claude 用量小工具 — reads claude-usage.json written by mac/export_usage.py
// Widget sizes: small / medium / large, plus lock-screen accessories.

const FILE = "claude-usage.json";
const C = {
  bg: Color.dynamic(new Color("#faf9f5"), new Color("#1f1e1d")),
  fg: Color.dynamic(new Color("#1f1e1d"), new Color("#f5f4ee")),
  dim: Color.dynamic(new Color("#87867f"), new Color("#9c9a92")),
  accent: new Color("#d97757"),
  track: Color.dynamic(new Color("#e8e6dc"), new Color("#3a3937")),
  warn: new Color("#c0392b"),
};

// ---------- data ----------
async function loadData() {
  const fm = FileManager.iCloud();
  const path = fm.joinPath(fm.documentsDirectory(), FILE);
  const cache = FileManager.local().joinPath(FileManager.local().documentsDirectory(), FILE);
  try {
    if (!fm.fileExists(path)) throw new Error("missing");
    await fm.downloadFileFromiCloud(path);
    const txt = fm.readString(path);
    const data = JSON.parse(txt);
    FileManager.local().writeString(cache, txt);
    return data;
  } catch (e) {
    if (FileManager.local().fileExists(cache)) {
      return JSON.parse(FileManager.local().readString(cache));
    }
    return null;
  }
}

const fmt = (n) =>
  n >= 1e9 ? (n / 1e9).toFixed(1) + "B" :
  n >= 1e6 ? (n / 1e6).toFixed(1) + "M" :
  n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : String(n);

function ago(iso) {
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return "剛剛";
  if (m < 60) return `${m} 分鐘前`;
  return `${Math.round(m / 60)} 小時前`;
}

// ---------- drawing ----------
function ring(pct, size = 120, width = 12) {
  const dc = new DrawContext();
  dc.size = new Size(size, size);
  dc.opaque = false;
  dc.respectScreenScale = true;
  const r = size / 2 - width / 2;
  const cx = size / 2, cy = size / 2;
  const dot = (deg, color) => {
    const a = (deg - 90) * Math.PI / 180;
    const x = cx + r * Math.cos(a), y = cy + r * Math.sin(a);
    dc.setFillColor(color);
    dc.fillEllipse(new Rect(x - width / 2, y - width / 2, width, width));
  };
  for (let d = 0; d < 360; d += 2) dot(d, C.track);
  const end = Math.min(100, Math.max(0, pct)) * 3.6;
  const color = pct >= 90 ? C.warn : C.accent;
  for (let d = 0; d <= end; d += 1.5) dot(d, color);
  return dc.getImage();
}

function bars(values, w = 300, h = 60) {
  const dc = new DrawContext();
  dc.size = new Size(w, h);
  dc.opaque = false;
  dc.respectScreenScale = true;
  const max = Math.max(1, ...values);
  const gap = 3;
  const bw = (w - gap * (values.length - 1)) / values.length;
  values.forEach((v, i) => {
    const bh = Math.max(2, (v / max) * h);
    const p = new Path();
    p.addRoundedRect(new Rect(i * (bw + gap), h - bh, bw, bh), 2, 2);
    dc.addPath(p);
    dc.setFillColor(i === values.length - 1 ? C.accent : C.dim);
    dc.fillPath();
  });
  return dc.getImage();
}

function text(stack, s, size, color = C.fg, weight = "regular") {
  const t = stack.addText(s);
  t.font = weight === "bold" ? Font.boldRoundedSystemFont(size) : Font.systemFont(size);
  t.textColor = color;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  return t;
}

function limitBlock(stack, lim, size) {
  const col = stack.addStack();
  col.layoutVertically();
  col.centerAlignContent();
  const z = col.addStack();
  z.size = new Size(size, size);
  z.backgroundImage = ring(lim.percent);
  z.centerAlignContent();
  text(z, `${lim.percent}%`, size * 0.24, C.fg, "bold");
  col.addSpacer(4);
  text(col, lim.label, 11, C.dim);
  if (lim.resets) {
    text(col, `重置 ${lim.resets.replace(/\s*\(.*\)/, "")}`, 9, C.dim);
  }
  return col;
}

// ---------- layouts ----------
function header(w, data) {
  const h = w.addStack();
  h.centerAlignContent();
  text(h, "✳︎ Claude", 13, C.accent, "bold");
  h.addSpacer();
  text(h, ago(data.generated), 10, C.dim);
}

function small(w, data) {
  header(w, data);
  w.addSpacer();
  const lim = (data.limits || [])[0];
  if (lim) {
    const s = w.addStack();
    s.addSpacer();
    limitBlock(s, lim, 70);
    s.addSpacer();
  } else {
    text(w, "今日", 11, C.dim);
    text(w, fmt(data.today.tokens), 30, C.fg, "bold");
    text(w, `${data.today.replies} 則回覆 · $${data.today.cost}`, 10, C.dim);
  }
  w.addSpacer();
}

function medium(w, data) {
  header(w, data);
  w.addSpacer(6);
  const row = w.addStack();
  const limits = data.limits || [];
  limits.slice(0, 2).forEach((lim) => {
    limitBlock(row, lim, 64);
    row.addSpacer(12);
  });
  const right = row.addStack();
  right.layoutVertically();
  text(right, "今日 tokens", 10, C.dim);
  text(right, fmt(data.today.tokens), 22, C.fg, "bold");
  right.addSpacer(2);
  text(right, `輸出 ${fmt(data.today.output)} · ${data.today.replies} 則`, 10, C.dim);
  right.addSpacer(6);
  right.addImage(bars(data.daily.slice(-14).map((d) => d.tokens), 200, 34));
  text(right, "近 14 天", 9, C.dim);
}

function large(w, data) {
  medium(w, data);
  w.addSpacer(12);
  const t = w.addStack();
  t.layoutVertically();
  text(t, "近 30 天", 12, C.dim);
  t.addSpacer(4);
  const nums = t.addStack();
  const stat = (label, v) => {
    const s = nums.addStack();
    s.layoutVertically();
    text(s, label, 10, C.dim);
    text(s, v, 16, C.fg, "bold");
    nums.addSpacer();
  };
  stat("Tokens", fmt(data.last30.tokens));
  stat("回覆", String(data.last30.replies));
  stat("API 等值", `$${data.last30.cost}`);
  const cacheShare = data.last30.tokens ? Math.round((data.last30.cache_read / data.last30.tokens) * 100) : 0;
  stat("快取命中", `${cacheShare}%`);
  t.addSpacer(8);
  t.addImage(bars(data.daily.map((d) => d.tokens), 320, 50));
  t.addSpacer(10);
  text(t, "模型", 12, C.dim);
  (data.models || []).slice(0, 3).forEach((m) => {
    const r = t.addStack();
    text(r, m.name.replace(/^claude-/, ""), 11);
    r.addSpacer();
    text(r, `${fmt(m.tokens)} · $${m.cost}`, 11, C.dim);
  });
  w.addSpacer();
}

function accessory(w, data) {
  const lim = (data.limits || [])[0];
  if (config.widgetFamily === "accessoryCircular") {
    if (lim) {
      w.backgroundImage = ring(lim.percent, 60, 6);
      w.addSpacer();
      text(w, `${lim.percent}`, 16, Color.white(), "bold").centerAlignText();
      w.addSpacer();
    } else {
      text(w, fmt(data.today.tokens), 12, Color.white(), "bold");
    }
  } else if (config.widgetFamily === "accessoryInline") {
    text(w, lim ? `Claude ${lim.percent}% · ${fmt(data.today.tokens)}` : `Claude ${fmt(data.today.tokens)}`, 12);
  } else {
    text(w, "Claude 用量", 12, Color.white(), "bold");
    (data.limits || []).forEach((l) => text(w, `${l.label} ${l.percent}%`, 12, Color.white()));
    text(w, `今日 ${fmt(data.today.tokens)}`, 12, Color.white());
  }
}

// ---------- main ----------
const data = await loadData();
const w = new ListWidget();
w.backgroundColor = C.bg;
w.setPadding(12, 14, 12, 14);

if (!data) {
  text(w, "找不到 claude-usage.json", 12, C.fg, "bold");
  text(w, "請先在電腦執行 windows\\install.ps1", 10, C.dim);
  text(w, "（Mac 為 install.sh）", 10, C.dim);
} else {
  const fam = config.widgetFamily || "large";
  if (fam.startsWith("accessory")) accessory(w, data);
  else if (fam === "small") small(w, data);
  else if (fam === "medium") medium(w, data);
  else large(w, data);
  // Refresh roughly every 5 min (iOS decides the real timing).
  w.refreshAfterDate = new Date(Date.now() + 5 * 60 * 1000);
}

if (config.runsInWidget) {
  Script.setWidget(w);
} else if (config.runsWithSiri && data) {
  const lim = (data.limits || []).map((l) => `${l.label}額度用了 ${l.percent}%`).join("，");
  Speech.speak(`今天用了 ${fmt(data.today.tokens)} 個 token。${lim}`);
} else {
  await w.presentLarge();
}
Script.complete();
