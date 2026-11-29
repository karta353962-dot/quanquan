// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: orange; icon-glyph: heart;

// Claude 用量小工具（可愛版）— reads claude-usage.json written by exporter/export_usage.py
// Widget sizes: small / medium / large, plus lock-screen accessories.

const FILE = "claude-usage.json";
const D = (light, dark) => Color.dynamic(new Color(light), new Color(dark));
const C = {
  bgTop: D("#FFF6EE", "#2E2440"),
  bgBottom: D("#FFE6EC", "#1F1B2E"),
  fg: D("#5B4636", "#F7EDE4"),
  dim: D("#B39383", "#A99BB8"),
  title: D("#E07A5F", "#FFB59E"),
  track: D("#F6E2D8", "#3D3352"),
  bubble: D("#FFFFFF", "#3A3050"),
  mint: new Color("#7FD4B0"),
  peach: new Color("#FFB37E"),
  pink: new Color("#FF8FA3"),
  body: new Color("#FFC29B"),
  bodyShade: new Color("#F7A983"),
  cheek: new Color("#FF8FA3", 0.55),
  eye: new Color("#4A3426"),
  sweat: new Color("#8FD3FF"),
};
const round = (size, weight = "bold") =>
  weight === "bold" ? Font.boldRoundedSystemFont(size)
  : weight === "medium" ? Font.mediumRoundedSystemFont(size)
  : Font.regularRoundedSystemFont(size);

// ---------- data ----------
async function loadData() {
  const fm = FileManager.iCloud();
  const path = fm.joinPath(fm.documentsDirectory(), FILE);
  const local = FileManager.local();
  const cache = local.joinPath(local.documentsDirectory(), FILE);
  try {
    if (!fm.fileExists(path)) throw new Error("missing");
    await fm.downloadFileFromiCloud(path);
    const txt = fm.readString(path);
    const data = JSON.parse(txt);
    local.writeString(cache, txt);
    return data;
  } catch (e) {
    if (local.fileExists(cache)) return JSON.parse(local.readString(cache));
    return null;
  }
}

const fmt = (n) =>
  n >= 1e9 ? (n / 1e9).toFixed(1) + "B" :
  n >= 1e6 ? (n / 1e6).toFixed(1) + "M" :
  n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : String(n);

const minutesOld = (iso) => (Date.now() - new Date(iso).getTime()) / 60000;

function ago(iso) {
  const m = Math.round(minutesOld(iso));
  if (m < 1) return "剛剛";
  if (m < 60) return `${m} 分鐘前`;
  if (m < 60 * 24) return `${Math.round(m / 60)} 小時前`;
  return `${Math.round(m / 1440)} 天前`;
}

// "Nov 29, 4:50pm (Etc/GMT-8)" -> "下午 4:50" ; "Dec 2, 2am" -> "12/2 凌晨 2:00"
const MONTHS = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
function prettyReset(s, withDate) {
  if (!s) return "";
  s = s.replace(/\s*\(.*?\)/, "").trim();
  let out = "";
  const d = s.match(/([A-Za-z]{3})[a-z]*\s+(\d{1,2})/);
  if (withDate && d && MONTHS[d[1].toLowerCase()]) out += `${MONTHS[d[1].toLowerCase()]}/${d[2]} `;
  const t = s.match(/(\d{1,2})(?::(\d{2}))?\s*(am|pm)/i);
  if (t) {
    let h = parseInt(t[1], 10) % 12;
    const pm = t[3].toLowerCase() === "pm";
    const h24 = h + (pm ? 12 : 0);
    const part = h24 < 6 ? "凌晨" : h24 < 12 ? "上午" : h24 < 13 ? "中午" : h24 < 18 ? "下午" : "晚上";
    out += `${part} ${h === 0 ? 12 : h}:${t[2] || "00"}`;
  }
  return out || s;
}

// ---------- mood ----------
function moodOf(data) {
  if (minutesOld(data.generated) > 60) return "sleep";
  const pct = Math.max(0, ...(data.limits || []).map((l) => l.percent));
  if (pct >= 80) return "tired";
  if (pct >= 50) return "ok";
  return "happy";
}

const LINES = {
  happy: ["額度還很多，衝吧！✨", "今天也一起加油 ♡", "狀態滿分 (๑•̀ㅂ•́)و✧", "想寫什麼都可以喔 🌱"],
  ok: ["用了一半囉，慢慢來～", "休息一下喝口水 🍵", "穩穩的，繼續前進 🐾"],
  tired: ["額度快見底了 (｡>﹏<｡)", "等重置再繼續吧 💤", "先休息一下好不好 🥺"],
  sleep: ["電腦睡著了… zZ", "等電腦醒來再更新喔 🌙"],
};
const lineFor = (mood) => {
  const arr = LINES[mood];
  return arr[new Date().getHours() % arr.length];
};

// ---------- drawing ----------
function canvas(w, h) {
  const dc = new DrawContext();
  dc.size = new Size(w, h);
  dc.opaque = false;
  dc.respectScreenScale = true;
  return dc;
}

function fillEllipse(dc, x, y, w, h, color) {
  dc.setFillColor(color);
  dc.fillEllipse(new Rect(x, y, w, h));
}

function strokeCurve(dc, pts, color, width) {
  const p = new Path();
  p.move(pts[0]);
  p.addQuadCurve(pts[2], pts[1]);
  dc.addPath(p);
  dc.setStrokeColor(color);
  dc.setLineWidth(width);
  dc.strokePath();
}

// Original mascot: a little mochi with a sprout.
function mascot(mood, S = 120) {
  const dc = canvas(S, S);
  const u = S / 100;
  // sprout
  const stem = new Path();
  stem.move(new Point(50 * u, 22 * u));
  stem.addQuadCurve(new Point(52 * u, 8 * u), new Point(47 * u, 14 * u));
  dc.addPath(stem);
  dc.setStrokeColor(new Color("#6CC59A"));
  dc.setLineWidth(3 * u);
  dc.strokePath();
  fillEllipse(dc, 52 * u, 3 * u, 14 * u, 9 * u, new Color("#7FD4B0"));
  fillEllipse(dc, 38 * u, 6 * u, 12 * u, 8 * u, new Color("#9BE0C0"));
  // feet + body
  fillEllipse(dc, 26 * u, 80 * u, 18 * u, 12 * u, C.bodyShade);
  fillEllipse(dc, 56 * u, 80 * u, 18 * u, 12 * u, C.bodyShade);
  fillEllipse(dc, 10 * u, 20 * u, 80 * u, 68 * u, C.body);
  fillEllipse(dc, 22 * u, 26 * u, 22 * u, 12 * u, new Color("#FFFFFF", 0.45)); // shine
  // cheeks
  fillEllipse(dc, 18 * u, 56 * u, 15 * u, 9 * u, C.cheek);
  fillEllipse(dc, 67 * u, 56 * u, 15 * u, 9 * u, C.cheek);
  // eyes
  const lw = 3.2 * u;
  if (mood === "happy") {
    strokeCurve(dc, [new Point(30 * u, 52 * u), new Point(36 * u, 42 * u), new Point(42 * u, 52 * u)], C.eye, lw);
    strokeCurve(dc, [new Point(58 * u, 52 * u), new Point(64 * u, 42 * u), new Point(70 * u, 52 * u)], C.eye, lw);
  } else if (mood === "ok") {
    fillEllipse(dc, 31 * u, 43 * u, 10 * u, 11 * u, C.eye);
    fillEllipse(dc, 59 * u, 43 * u, 10 * u, 11 * u, C.eye);
    fillEllipse(dc, 34 * u, 45 * u, 4 * u, 4 * u, Color.white());
    fillEllipse(dc, 62 * u, 45 * u, 4 * u, 4 * u, Color.white());
  } else if (mood === "tired") {
    // > <
    const x = (a, b, c) => {
      const p = new Path();
      p.move(a); p.addLine(b); p.addLine(c);
      dc.addPath(p); dc.setStrokeColor(C.eye); dc.setLineWidth(lw); dc.strokePath();
    };
    x(new Point(31 * u, 42 * u), new Point(40 * u, 48 * u), new Point(31 * u, 54 * u));
    x(new Point(69 * u, 42 * u), new Point(60 * u, 48 * u), new Point(69 * u, 54 * u));
    // sweat drop
    const d = new Path();
    d.move(new Point(80 * u, 26 * u));
    d.addQuadCurve(new Point(80 * u, 42 * u), new Point(72 * u, 38 * u));
    d.addQuadCurve(new Point(80 * u, 26 * u), new Point(88 * u, 38 * u));
    dc.addPath(d); dc.setFillColor(C.sweat); dc.fillPath();
  } else {
    // sleeping: closed eyes + zZ
    strokeCurve(dc, [new Point(30 * u, 48 * u), new Point(36 * u, 54 * u), new Point(42 * u, 48 * u)], C.eye, lw);
    strokeCurve(dc, [new Point(58 * u, 48 * u), new Point(64 * u, 54 * u), new Point(70 * u, 48 * u)], C.eye, lw);
    dc.setFont(Font.boldRoundedSystemFont(14 * u));
    dc.setTextColor(new Color("#9B8FD9"));
    dc.drawText("z", new Point(78 * u, 18 * u));
    dc.setFont(Font.boldRoundedSystemFont(10 * u));
    dc.drawText("z", new Point(88 * u, 8 * u));
  }
  // mouth
  if (mood === "tired") {
    fillEllipse(dc, 45 * u, 60 * u, 10 * u, 8 * u, C.eye);
  } else if (mood === "sleep") {
    fillEllipse(dc, 47 * u, 61 * u, 6 * u, 5 * u, new Color("#C9785C"));
  } else {
    // "w" mouth
    const m = new Path();
    m.move(new Point(42 * u, 58 * u));
    m.addQuadCurve(new Point(50 * u, 59 * u), new Point(46 * u, 64 * u));
    m.addQuadCurve(new Point(58 * u, 58 * u), new Point(54 * u, 64 * u));
    dc.addPath(m); dc.setStrokeColor(C.eye); dc.setLineWidth(2.6 * u); dc.strokePath();
  }
  return dc.getImage();
}

const pctColor = (pct) => (pct >= 80 ? C.pink : pct >= 50 ? C.peach : C.mint);

function ring(pct, size, width) {
  const dc = canvas(size, size);
  const r = size / 2 - width / 2;
  const c = size / 2;
  const dot = (deg, color) => {
    const a = ((deg - 90) * Math.PI) / 180;
    fillEllipse(dc, c + r * Math.cos(a) - width / 2, c + r * Math.sin(a) - width / 2, width, width, color);
  };
  for (let d = 0; d < 360; d += 2) dot(d, C.track);
  const end = Math.min(100, Math.max(0, pct)) * 3.6;
  const color = pctColor(pct);
  for (let d = 0; d <= end; d += 1.5) dot(d, color);
  return dc.getImage();
}

function bars(values, w, h) {
  const dc = canvas(w, h);
  const max = Math.max(1, ...values);
  const gap = values.length > 20 ? 3 : 4;
  const bw = (w - gap * (values.length - 1)) / values.length;
  values.forEach((v, i) => {
    const x = i * (bw + gap);
    if (v <= 0) {
      fillEllipse(dc, x + bw / 2 - 2, h - 4, 4, 4, C.track);
      return;
    }
    const bh = Math.max(bw, (v / max) * h);
    const p = new Path();
    p.addRoundedRect(new Rect(x, h - bh, bw, bh), bw / 2, bw / 2);
    dc.addPath(p);
    dc.setFillColor(i === values.length - 1 ? C.pink : C.peach);
    dc.fillPath();
  });
  return dc.getImage();
}

// ---------- building blocks ----------
function text(stack, s, size, color = C.fg, weight = "regular") {
  const t = stack.addText(s);
  t.font = round(size, weight);
  t.textColor = color;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  return t;
}

function header(w, data, title = "✿ Claude 用量") {
  const h = w.addStack();
  h.centerAlignContent();
  text(h, title, 13, C.title, "bold");
  h.addSpacer();
  text(h, ago(data.generated), 10, C.dim, "medium");
}

function bubble(stack, s, size = 11) {
  const b = stack.addStack();
  b.backgroundColor = C.bubble;
  b.cornerRadius = 10;
  b.setPadding(4, 10, 4, 10);
  text(b, s, size, C.fg, "medium");
  return b;
}

function limitBlock(stack, lim, size) {
  const col = stack.addStack();
  col.layoutVertically();
  const z = col.addStack();
  z.size = new Size(size, size);
  z.backgroundImage = ring(lim.percent, size, Math.max(7, size * 0.15));
  z.centerAlignContent();
  text(z, `${lim.percent}%`, size * 0.25, C.fg, "bold");
  col.addSpacer(3);
  const lr = col.addStack();
  lr.size = new Size(size + 14, 0);
  lr.layoutVertically();
  const isWeek = lim.kind === "week";
  text(lr, isWeek ? "📅 每週" : "⏰ 5 小時", 10, C.fg, "medium").centerAlignText();
  const rs = prettyReset(lim.resets, isWeek);
  if (rs) text(lr, rs, 9, C.dim).centerAlignText();
  return col;
}

function mascotView(stack, data, size) {
  const img = stack.addImage(mascot(moodOf(data), size));
  img.imageSize = new Size(size, size);
  return img;
}

function statPill(stack, emoji, label, value) {
  const p = stack.addStack();
  p.layoutVertically();
  p.backgroundColor = C.bubble;
  p.cornerRadius = 12;
  p.setPadding(6, 8, 6, 8);
  text(p, `${emoji} ${label}`, 9, C.dim, "medium");
  text(p, value, 14, C.fg, "bold");
  return p;
}

// ---------- layouts ----------
function small(w, data) {
  header(w, data, "✿ Claude");
  w.addSpacer();
  const mid = w.addStack();
  mid.addSpacer();
  mascotView(mid, data, 66);
  mid.addSpacer();
  w.addSpacer(4);
  const row = w.addStack();
  row.addSpacer();
  const lims = data.limits || [];
  if (lims.length) {
    lims.slice(0, 2).forEach((l, i) => {
      if (i) row.addSpacer(6);
      const pill = row.addStack();
      pill.backgroundColor = C.bubble;
      pill.cornerRadius = 9;
      pill.setPadding(3, 7, 3, 7);
      text(pill, `${l.kind === "week" ? "📅" : "⏰"} ${l.percent}%`, 12, pctColor(l.percent), "bold");
    });
  } else {
    bubble(row, `🍪 今日 ${fmt(data.today.tokens)}`, 12);
  }
  row.addSpacer();
  w.addSpacer();
}

function medium(w, data) {
  header(w, data);
  w.addSpacer(6);
  const row = w.addStack();
  row.centerAlignContent();
  mascotView(row, data, 64);
  row.addSpacer(8);
  const lims = (data.limits || []).slice(0, 2);
  lims.forEach((lim) => {
    limitBlock(row, lim, 54);
    row.addSpacer(4);
  });
  row.addSpacer();
  const right = row.addStack();
  right.layoutVertically();
  text(right, "🍪 今日", 10, C.dim, "medium");
  text(right, fmt(data.today.tokens), 20, C.fg, "bold");
  text(right, `💬 ${data.today.replies} 則`, 10, C.dim, "medium");
  w.addSpacer(6);
  const b = w.addStack();
  b.addSpacer();
  bubble(b, lineFor(moodOf(data)));
  b.addSpacer();
}

function large(w, data) {
  medium(w, data);
  w.addSpacer(12);
  const pills = w.addStack();
  const cacheShare = data.last30.tokens ? Math.round((data.last30.cache_read / data.last30.tokens) * 100) : 0;
  statPill(pills, "🍪", "30 天", fmt(data.last30.tokens));
  pills.addSpacer();
  statPill(pills, "💬", "回覆", String(data.last30.replies));
  pills.addSpacer();
  statPill(pills, "💰", "API 等值", `$${data.last30.cost}`);
  pills.addSpacer();
  statPill(pills, "⚡", "快取", `${cacheShare}%`);
  w.addSpacer(12);
  text(w, "🌸 近 30 天", 11, C.dim, "medium");
  w.addSpacer(4);
  w.addImage(bars(data.daily.map((d) => d.tokens), 310, 52));
  w.addSpacer(10);
  text(w, "🧸 模型", 11, C.dim, "medium");
  w.addSpacer(2);
  (data.models || []).slice(0, 3).forEach((m) => {
    const r = w.addStack();
    text(r, "• " + m.name.replace(/^claude-/, ""), 11, C.fg, "medium");
    r.addSpacer();
    text(r, `${fmt(m.tokens)} · $${m.cost}`, 11, C.dim);
  });
  w.addSpacer();
}

function accessory(w, data) {
  const lim = (data.limits || [])[0];
  const fam = config.widgetFamily;
  if (fam === "accessoryCircular") {
    if (lim) {
      w.backgroundImage = ring(lim.percent, 60, 6);
      w.addSpacer();
      const t = text(w, `${lim.percent}`, 16, Color.white(), "bold");
      t.centerAlignText();
      w.addSpacer();
    } else {
      text(w, fmt(data.today.tokens), 12, Color.white(), "bold");
    }
  } else if (fam === "accessoryInline") {
    text(w, lim ? `✿ Claude ${lim.percent}% · ${fmt(data.today.tokens)}` : `✿ Claude ${fmt(data.today.tokens)}`, 12);
  } else {
    text(w, "✿ Claude 用量", 12, Color.white(), "bold");
    (data.limits || []).forEach((l) =>
      text(w, `${l.kind === "week" ? "📅 每週" : "⏰ 5 小時"} ${l.percent}%`, 12, Color.white()));
    text(w, `🍪 今日 ${fmt(data.today.tokens)}`, 12, Color.white());
  }
}

// ---------- main ----------
const data = await loadData();
const w = new ListWidget();
const g = new LinearGradient();
g.colors = [C.bgTop, C.bgBottom];
g.locations = [0, 1];
w.backgroundGradient = g;
w.setPadding(12, 14, 12, 14);

if (!data) {
  const s = w.addStack();
  s.addSpacer();
  s.addImage(mascot("sleep", 60)).imageSize = new Size(60, 60);
  s.addSpacer();
  w.addSpacer(6);
  text(w, "還沒有資料喔 🌙", 12, C.fg, "bold").centerAlignText();
  text(w, "請先在電腦執行 windows\\install.ps1", 10, C.dim).centerAlignText();
} else {
  const fam = config.widgetFamily || "medium";
  if (fam.startsWith("accessory")) accessory(w, data);
  else if (fam === "small") small(w, data);
  else if (fam === "large" || fam === "extraLarge") large(w, data);
  else medium(w, data);
  w.refreshAfterDate = new Date(Date.now() + 5 * 60 * 1000);
}

if (config.runsInWidget) {
  Script.setWidget(w);
} else if (config.runsWithSiri && data) {
  const lim = (data.limits || []).map((l) => `${l.kind === "week" ? "每週" : "五小時"}額度用了 ${l.percent}%`).join("，");
  Speech.speak(`今天用了 ${fmt(data.today.tokens)} 個 token。${lim}`);
} else {
  await w.presentMedium();
}
Script.complete();
