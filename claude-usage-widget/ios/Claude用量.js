// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: pink; icon-glyph: pencil-alt;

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

// ======================================================================
// 像素遊戲風（預設）：復古液晶配色、像素角色、HP/MP、RPG 對話框
// ======================================================================
const G = {
  l0: new Color("#E0F8D0"), // lightest (screen)
  l1: new Color("#88C070"),
  l2: new Color("#346856"),
  l3: new Color("#081820"), // darkest (ink)
};
const mono = (size, bold = true) =>
  bold ? Font.boldMonospacedSystemFont(size) : Font.regularMonospacedSystemFont(size);

function gText(stack, s, size, color = G.l3, bold = true) {
  const t = stack.addText(s);
  t.font = mono(size, bold);
  t.textColor = color;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  return t;
}

function pixelCanvas(cols, rows, px) {
  const dc = canvas(cols * px, rows * px);
  const put = (x, y, color) => {
    dc.setFillColor(color);
    dc.fillRect(new Rect(x * px, y * px, px, px));
  };
  return { dc, put };
}

// Original 16x16 pixel mochi sprite (hand-drawn).
const SPRITE = [
  "......gg.g......",
  ".......gg.......",
  "........s.......",
  "....kkkkkkkk....",
  "...kwwwwwwwwk...",
  "..kwhhwwwwwwwk..",
  ".kwhwwwwwwwwwwk.",
  ".kwwwwwwwwwwwwk.",
  ".kwwwwwwwwwwwwk.",
  ".kwwwwwwwwwwwwk.",
  ".kwccwwwwwwccwk.",
  ".kwwwwwwwwwwwwk.",
  "..kwwwwwwwwwwk..",
  "...kkkkkkkkkk...",
  "...kkk....kkk...",
  "................",
];
const FACES = {
  happy: [[4, 9], [5, 8], [6, 9], [9, 9], [10, 8], [11, 9], [6, 10], [7, 11], [8, 11], [9, 10]],
  ok: [[5, 8], [5, 9], [10, 8], [10, 9], [7, 11], [8, 11]],
  tired: [[4, 7], [5, 8], [4, 9], [11, 7], [10, 8], [11, 9], [7, 11], [8, 11], [7, 12], [8, 12]],
  sleep: [[4, 9], [5, 9], [6, 9], [9, 9], [10, 9], [11, 9], [7, 11], [8, 11],
          [13, 0], [14, 0], [15, 0], [14, 1], [13, 2], [14, 2], [15, 2]],
};
function sprite(mood, size) {
  const px = Math.max(1, Math.floor(size / 16));
  const { dc, put } = pixelCanvas(16, 16, px);
  const pal = { k: G.l3, w: G.l1, h: G.l0, c: G.l2, g: G.l1, s: G.l2 };
  SPRITE.forEach((row, y) => [...row].forEach((ch, x) => { if (pal[ch]) put(x, y, pal[ch]); }));
  FACES[mood].forEach(([x, y]) => put(x, y, G.l3));
  if (mood === "tired") [[14, 4], [14, 5], [13, 5]].forEach(([x, y]) => put(x, y, G.l2));
  return dc.getImage();
}

const HEART = [".XX.XX.", "XXXXXXX", "XXXXXXX", ".XXXXX.", "..XXX..", "...X..."];
function hearts(remain, n = 5, px = 2) {
  const full = Math.round((remain / 100) * n);
  const cols = n * 8 - 1;
  const { dc, put } = pixelCanvas(cols, 6, px);
  for (let i = 0; i < n; i++)
    HEART.forEach((row, y) => [...row].forEach((c, x) => {
      if (c === "X") put(i * 8 + x, y, i < full ? G.l3 : G.l1);
    }));
  return dc.getImage();
}

function segBar(remain, width, height = 8) {
  const segs = 10, gap = 2;
  const dc = canvas(width, height);
  const sw = (width - gap * (segs - 1)) / segs;
  const full = Math.round(remain / 10);
  for (let i = 0; i < segs; i++) {
    dc.setFillColor(i < full ? (remain <= 20 ? G.l2 : G.l3) : G.l1);
    dc.fillRect(new Rect(i * (sw + gap), 0, sw, height));
  }
  return dc.getImage();
}

function pixelBars(values, w, h) {
  const dc = canvas(w, h);
  const max = Math.max(1, ...values);
  const gap = 2, step = 4;
  const bw = Math.floor((w - gap * (values.length - 1)) / values.length);
  values.forEach((v, i) => {
    const blocks = v > 0 ? Math.max(1, Math.round(((v / max) * h) / step)) : 0;
    const x = i * (bw + gap);
    if (!blocks) { dc.setFillColor(G.l1); dc.fillRect(new Rect(x, h - 2, bw, 2)); return; }
    for (let b = 0; b < blocks; b++) {
      dc.setFillColor(i === values.length - 1 ? G.l3 : G.l2);
      dc.fillRect(new Rect(x, h - (b + 1) * step + 1, bw, step - 1));
    }
  });
  return dc.getImage();
}

const G_LINES = {
  happy: ["體力滿滿！出發冒險吧！", "今天也要打倒很多 bug！", "勇者狀態絕佳 ★"],
  ok: ["HP 剩一半，記得補血～", "找個存檔點休息一下吧", "穩穩前進，不要硬闖！"],
  tired: ["HP 快歸零了！快撤退！", "等重置回滿血再出發", "先回村莊休息吧…"],
  sleep: ["勇者正在休息中… zZ", "主機待機中，稍後再來"],
};
const gLine = (mood) => G_LINES[mood][new Date().getHours() % G_LINES[mood].length];

const limitOf = (data, kind) => (data.limits || []).find((l) => l.kind === kind);

function gHeader(w, data, title = "★ CLAUDE 冒險中") {
  const h = w.addStack();
  h.centerAlignContent();
  gText(h, title, 12);
  h.addSpacer();
  gText(h, ago(data.generated), 9, G.l2, false);
}

function gStat(stack, tag, lim, barW) {
  const col = stack.addStack();
  col.layoutVertically();
  const r = col.addStack();
  r.size = new Size(barW, 0);
  r.centerAlignContent();
  const remain = 100 - lim.percent;
  gText(r, tag, 11);
  r.addSpacer(4);
  gText(r, `${remain}/100`, 11, G.l3, false);
  r.addSpacer();
  gText(r, `⟳${prettyReset(lim.resets, lim.kind === "week")}`, 8, G.l2, false);
  col.addSpacer(2);
  col.addImage(segBar(remain, barW)).imageSize = new Size(barW, 8);
}

function dialog(w, msg) {
  const box = w.addStack();
  box.backgroundColor = Color.white();
  box.borderColor = G.l3;
  box.borderWidth = 2;
  box.cornerRadius = 4;
  box.setPadding(4, 8, 4, 8);
  gText(box, `▶ ${msg}`, 10, G.l3, true);
  box.addSpacer();
}

function gSmall(w, data) {
  gHeader(w, data, "★ CLAUDE");
  w.addSpacer();
  const m = w.addStack();
  m.addSpacer();
  m.addImage(sprite(moodOf(data), 64)).imageSize = new Size(64, 64);
  m.addSpacer();
  w.addSpacer(4);
  const rows = [["HP", limitOf(data, "session")], ["MP", limitOf(data, "week")]].filter((r) => r[1]);
  if (!rows.length) gText(w, `EXP +${fmt(data.today.tokens)}`, 12).centerAlignText();
  rows.forEach(([tag, lim]) => {
    const r = w.addStack();
    r.centerAlignContent();
    r.addSpacer();
    gText(r, tag, 10);
    r.addSpacer(5);
    r.addImage(hearts(100 - lim.percent)).imageSize = new Size(78, 12);
    r.addSpacer();
    w.addSpacer(2);
  });
  w.addSpacer();
}

function gMedium(w, data) {
  gHeader(w, data);
  w.addSpacer(6);
  const row = w.addStack();
  row.centerAlignContent();
  row.addImage(sprite(moodOf(data), 64)).imageSize = new Size(64, 64);
  row.addSpacer(10);
  const col = row.addStack();
  col.layoutVertically();
  const hp = limitOf(data, "session"), mp = limitOf(data, "week");
  if (hp) { gStat(col, "HP", hp, 200); col.addSpacer(5); }
  if (mp) { gStat(col, "MP", mp, 200); col.addSpacer(5); }
  const e = col.addStack();
  e.size = new Size(200, 0);
  gText(e, `EXP +${fmt(data.today.tokens)}`, hp || mp ? 10 : 18);
  e.addSpacer();
  gText(e, `⚔${data.today.replies}回`, 10, G.l2, false);
  row.addSpacer();
  w.addSpacer(6);
  dialog(w, gLine(moodOf(data)));
}

function gBox(stack, label, value) {
  const b = stack.addStack();
  b.layoutVertically();
  b.borderColor = G.l3;
  b.borderWidth = 2;
  b.cornerRadius = 3;
  b.setPadding(4, 6, 4, 6);
  gText(b, label, 8, G.l2, false);
  gText(b, value, 13);
}

function gLarge(w, data) {
  gMedium(w, data);
  w.addSpacer(10);
  gText(w, "◆ 冒險紀錄・30 天", 10);
  w.addSpacer(4);
  const r = w.addStack();
  const cache = data.last30.tokens ? Math.round((data.last30.cache_read / data.last30.tokens) * 100) : 0;
  gBox(r, "總EXP", fmt(data.last30.tokens)); r.addSpacer();
  gBox(r, "戰鬥", `${data.last30.replies}回`); r.addSpacer();
  gBox(r, "金幣", `$${data.last30.cost}`); r.addSpacer();
  gBox(r, "快取", `${cache}%`);
  w.addSpacer(8);
  w.addImage(pixelBars(data.daily.map((d) => d.tokens), 310, 44));
  w.addSpacer(8);
  gText(w, "◆ 隊伍", 10);
  w.addSpacer(2);
  (data.models || []).slice(0, 3).forEach((m) => {
    const x = w.addStack();
    gText(x, `▸ ${m.name.replace(/^claude-/, "").toUpperCase()}`, 10, G.l3, false);
    x.addSpacer();
    gText(x, `${fmt(m.tokens)} · $${m.cost}`, 10, G.l2, false);
  });
  w.addSpacer();
}

function gAccessory(w, data) {
  const hp = limitOf(data, "session"), mp = limitOf(data, "week");
  const fam = config.widgetFamily;
  if (fam === "accessoryCircular") {
    w.addSpacer();
    gText(w, "HP", 10, Color.white()).centerAlignText();
    gText(w, hp ? `${100 - hp.percent}` : fmt(data.today.tokens), 16, Color.white()).centerAlignText();
    w.addSpacer();
  } else if (fam === "accessoryInline") {
    gText(w, `★ HP ${hp ? 100 - hp.percent : "-"} MP ${mp ? 100 - mp.percent : "-"}`, 12, Color.white());
  } else {
    gText(w, "★ CLAUDE", 12, Color.white());
    if (hp) gText(w, `HP ${100 - hp.percent}/100`, 12, Color.white(), false);
    if (mp) gText(w, `MP ${100 - mp.percent}/100`, 12, Color.white(), false);
    gText(w, `EXP +${fmt(data.today.tokens)}`, 12, Color.white(), false);
  }
}

// ======================================================================
// 日系手繪風（預設）：和紙方眼背景、手繪飯糰、水彩圓環、日期印章、便利貼
// ======================================================================
const H = {
  paper: "#FBF6EC", ink: "#3E3A39", inkSoft: "#8A817C",
  sakura: "#E8A0A8", matcha: "#9DB57A", yamabuki: "#E6B422", ai: "#5B7DA8", shu: "#C8443C",
  nori: "#2F3A33", rice: "#FFFDF8",
};
const hc = (hex, a = 1) => new Color(hex, a);
const hFont = (size) => new Font("HiraMaruProN-W4", size);
const nFont = (size) => new Font("Noteworthy-Bold", size);

function rng(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hText(stack, s, size, color = H.ink, kind = "hand") {
  const t = stack.addText(s);
  t.font = kind === "num" ? nFont(size) : hFont(size);
  t.textColor = hc(color);
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  return t;
}

function stroke(dc, path, color, width) {
  dc.addPath(path);
  dc.setStrokeColor(color);
  dc.setLineWidth(width);
  dc.strokePath();
}

// A slightly uneven circle / arc, like a pencil line.
function wobblyArc(dc, cx, cy, r, color, width, seed, from = 0, to = 360) {
  const R = rng(seed);
  const p1 = R() * 6.28, p2 = R() * 6.28, amp = r * 0.01 + 0.35;
  const p = new Path();
  const steps = Math.max(6, Math.round((to - from) / 4));
  for (let i = 0; i <= steps; i++) {
    const a = ((from + ((to - from) * i) / steps - 90) * Math.PI) / 180;
    const rr = r + amp * Math.sin(a * 3 + p1) + amp * 0.6 * Math.sin(a * 5 + p2);
    const pt = new Point(cx + rr * Math.cos(a), cy + rr * Math.sin(a));
    if (i) p.addLine(pt); else p.move(pt);
  }
  stroke(dc, p, color, width);
}

const hPctColor = (pct) => (pct >= 80 ? H.sakura : pct >= 50 ? H.yamabuki : H.matcha);

function hRing(pct, size) {
  const dc = canvas(size, size);
  const c = size / 2, r = size / 2 - 6;
  // watercolor progress: a few translucent layers
  const end = Math.min(100, Math.max(0, pct)) * 3.6;
  if (pct > 0) {
    for (let k = 0; k < 3; k++)
      wobblyArc(dc, c, c, r + (k - 1) * 1.6, hc(hPctColor(pct), 0.38), 5, 20 + k, 0, Math.max(end, 6));
  }
  // pencil outline (double line)
  wobblyArc(dc, c, c, r + 4, hc(H.ink, 0.6), 1.1, 1);
  wobblyArc(dc, c, c, r + 4.6, hc(H.ink, 0.25), 0.8, 2);
  return dc.getImage();
}

// Original hand-drawn onigiri mascot.
function onigiri(mood, S = 100) {
  const dc = canvas(S, S);
  const u = S / 100;
  const P = (x, y) => new Point(x * u, y * u);
  const tri = (dx = 0, dy = 0) => {
    const A = [50 + dx, 8 + dy], B = [8 + dx, 88 + dy], C = [92 + dx, 88 + dy];
    const m = (a, b) => P((a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
    const p = new Path();
    p.move(m(A, B));
    p.addQuadCurve(m(B, C), P(...B));
    p.addQuadCurve(m(C, A), P(...C));
    p.addQuadCurve(m(A, B), P(...A));
    return p;
  };
  dc.addPath(tri()); dc.setFillColor(hc(H.rice)); dc.fillPath();
  // nori
  const n = new Path();
  n.move(P(35, 62)); n.addLine(P(65, 61)); n.addLine(P(66, 88)); n.addLine(P(34, 88)); n.addLine(P(35, 62));
  dc.addPath(n); dc.setFillColor(hc(H.nori)); dc.fillPath();
  stroke(dc, tri(), hc(H.ink, 0.85), 2.2 * u);
  stroke(dc, tri(0.8, 0.6), hc(H.ink, 0.3), 1.2 * u);
  // cheeks
  fillEllipse(dc, 25 * u, 47 * u, 12 * u, 7 * u, hc(H.sakura, 0.6));
  fillEllipse(dc, 63 * u, 47 * u, 12 * u, 7 * u, hc(H.sakura, 0.6));
  const ink = hc(H.ink);
  const curve = (a, c, b, w = 2.4) => {
    const p = new Path(); p.move(P(...a)); p.addQuadCurve(P(...b), P(...c)); stroke(dc, p, ink, w * u);
  };
  if (mood === "happy") {
    curve([33, 43], [38, 35], [43, 43]);
    curve([57, 43], [62, 35], [67, 43]);
    curve([44, 50], [47, 55], [50, 50], 2); curve([50, 50], [53, 55], [56, 50], 2);
  } else if (mood === "ok") {
    fillEllipse(dc, 35 * u, 37 * u, 6 * u, 7 * u, ink);
    fillEllipse(dc, 59 * u, 37 * u, 6 * u, 7 * u, ink);
    curve([45, 51], [50, 56], [55, 51], 2);
  } else if (mood === "tired") {
    const v = (pts) => { const p = new Path(); p.move(P(...pts[0])); p.addLine(P(...pts[1])); p.addLine(P(...pts[2])); stroke(dc, p, ink, 2.4 * u); };
    v([[33, 35], [41, 40], [33, 45]]);
    v([[67, 35], [59, 40], [67, 45]]);
    fillEllipse(dc, 46 * u, 49 * u, 8 * u, 7 * u, ink);
    const d = new Path();
    d.move(P(80, 22)); d.addQuadCurve(P(80, 36), P(73, 33)); d.addQuadCurve(P(80, 22), P(87, 33));
    dc.addPath(d); dc.setFillColor(hc(H.ai, 0.6)); dc.fillPath();
  } else {
    curve([33, 40], [38, 45], [43, 40]);
    curve([57, 40], [62, 45], [67, 40]);
    curve([46, 52], [50, 53], [54, 52], 2);
    dc.setFont(nFont(16 * u)); dc.setTextColor(hc(H.ai));
    dc.drawText("z", P(74, 4));
    dc.setFont(nFont(11 * u)); dc.drawText("z", P(86, -2));
  }
  return dc.getImage();
}

function dateStamp(size) {
  const dc = canvas(size, size);
  const c = size / 2;
  wobblyArc(dc, c, c, c - 2, hc(H.shu, 0.85), 1.8, 7);
  wobblyArc(dc, c, c, c - 4.5, hc(H.shu, 0.5), 0.8, 8);
  const d = new Date();
  dc.setFont(nFont(size * 0.3));
  dc.setTextColor(hc(H.shu, 0.9));
  dc.setTextAlignedCenter();
  dc.drawTextInRect(`${d.getMonth() + 1}/${d.getDate()}`, new Rect(0, size * 0.3, size, size * 0.45));
  return dc.getImage();
}

const FAMILY_SIZE = { small: [170, 170], medium: [364, 170], large: [364, 382], extraLarge: [715, 382] };

function paperBg(fam) {
  const [W, Hh] = FAMILY_SIZE[fam] || FAMILY_SIZE.medium;
  const dc = canvas(W, Hh);
  dc.setFillColor(hc(H.paper));
  dc.fillRect(new Rect(0, 0, W, Hh));
  // 方眼 dot grid
  for (let x = 10; x < W; x += 14)
    for (let y = 10; y < Hh; y += 14) fillEllipse(dc, x, y, 1.2, 1.2, hc(H.inkSoft, 0.14));
  // washi fibers
  const R = rng(42);
  for (let i = 0; i < 90; i++) {
    const x = R() * W, y = R() * Hh, len = 2 + R() * 6, a = R() * Math.PI;
    const p = new Path();
    p.move(new Point(x, y));
    p.addLine(new Point(x + Math.cos(a) * len, y + Math.sin(a) * len));
    stroke(dc, p, hc("#B8A890", 0.12 + R() * 0.1), 0.6);
  }
  // masking tape, bottom-right corner
  const t = new Path();
  t.move(new Point(W - 64, Hh + 4)); t.addLine(new Point(W + 4, Hh - 52));
  t.addLine(new Point(W + 4, Hh - 30)); t.addLine(new Point(W - 38, Hh + 4)); t.addLine(new Point(W - 64, Hh + 4));
  dc.addPath(t); dc.setFillColor(hc(H.sakura, 0.45)); dc.fillPath();
  for (let k = 0; k < 6; k++) fillEllipse(dc, W - 50 + k * 9, Hh - 4 - k * 7.5, 3, 3, hc("#FFFFFF", 0.7));
  return dc.getImage();
}

function wavyLine(width) {
  const dc = canvas(width, 6);
  const p = new Path();
  for (let x = 0; x <= width; x += 2) {
    const pt = new Point(x, 3 + Math.sin(x / 5) * 1.6);
    if (x) p.addLine(pt); else p.move(pt);
  }
  stroke(dc, p, hc(H.sakura, 0.85), 1.4);
  return dc.getImage();
}

function hatchBars(values, w, h) {
  const dc = canvas(w, h);
  const max = Math.max(1, ...values);
  const gap = 3;
  const bw = (w - gap * (values.length - 1)) / values.length;
  values.forEach((v, i) => {
    const x = i * (bw + gap);
    if (v <= 0) { fillEllipse(dc, x + bw / 2 - 1, h - 3, 2, 2, hc(H.ink, 0.3)); return; }
    const bh = Math.max(4, (v / max) * (h - 2));
    const y = h - bh;
    const col = i === values.length - 1 ? H.sakura : H.matcha;
    for (let s = 3; s < bw + bh; s += 3.5) {
      const p1 = s <= bh ? new Point(x, y + bh - s) : new Point(x + s - bh, y);
      const p2 = s <= bw ? new Point(x + s, y + bh) : new Point(x + bw, y + bh - (s - bw));
      const p = new Path(); p.move(p1); p.addLine(p2);
      stroke(dc, p, hc(col, 0.9), 1);
    }
    const o = new Path();
    o.move(new Point(x, h)); o.addLine(new Point(x + 0.4, y)); o.addLine(new Point(x + bw, y + 0.5)); o.addLine(new Point(x + bw - 0.3, h));
    stroke(dc, o, hc(H.ink, 0.6), 0.9);
  });
  return dc.getImage();
}

const H_LINES = {
  happy: ["今天也辛苦了 🍵", "額度還很多，慢慢寫吧 🌸", "一起悠閒地前進吧 🍡"],
  ok: ["用了一半囉，喝口茶吧 🍵", "休息一下也沒關係 ☁️", "步調剛剛好 🌿"],
  tired: ["額度快用完了，休息吧 🌙", "等重置後再繼續 🍙", "今天就到這裡吧 ☕"],
  sleep: ["電腦在睡覺中… 🌙", "晚點再來看看吧 ⭐"],
};
const hLine = (mood) => H_LINES[mood][new Date().getHours() % H_LINES[mood].length];

function hHeader(w, data, title = "✎ Claude 用量手帳", stamp = 28) {
  const h = w.addStack();
  h.centerAlignContent();
  hText(h, title, 13);
  h.addSpacer();
  hText(h, ago(data.generated), 9, H.inkSoft);
  h.addSpacer(6);
  h.addImage(dateStamp(stamp)).imageSize = new Size(stamp, stamp);
}

function hLimit(stack, lim, size) {
  const col = stack.addStack();
  col.layoutVertically();
  const z = col.addStack();
  z.size = new Size(size, size);
  z.backgroundImage = hRing(lim.percent, size);
  z.centerAlignContent();
  hText(z, `${lim.percent}%`, size * 0.28, H.ink, "num");
  col.addSpacer(1);
  const lr = col.addStack();
  lr.size = new Size(size + 16, 0);
  lr.layoutVertically();
  const isWeek = lim.kind === "week";
  hText(lr, isWeek ? "每週" : "5 小時", 10).centerAlignText();
  const rs = prettyReset(lim.resets, isWeek);
  if (rs) hText(lr, rs, 8, H.inkSoft).centerAlignText();
}

function hSmall(w, data) {
  hHeader(w, data, "✎ Claude", 24);
  w.addSpacer();
  const row = w.addStack();
  row.centerAlignContent();
  row.addImage(onigiri(moodOf(data), 60)).imageSize = new Size(60, 60);
  row.addSpacer(8);
  const col = row.addStack();
  col.layoutVertically();
  const s = limitOf(data, "session"), wk = limitOf(data, "week");
  if (s) { hText(col, "5 小時", 9, H.inkSoft); hText(col, `${s.percent}%`, 22, H.ink, "num"); }
  else { hText(col, "今日", 9, H.inkSoft); hText(col, fmt(data.today.tokens), 18, H.ink, "num"); }
  if (wk) hText(col, `每週 ${wk.percent}%`, 10, H.inkSoft);
  w.addSpacer();
  const b = w.addStack();
  b.addSpacer();
  hText(b, hLine(moodOf(data)), 9, H.inkSoft);
  b.addSpacer();
}

function hMedium(w, data) {
  hHeader(w, data);
  w.addSpacer(2);
  const row = w.addStack();
  row.centerAlignContent();
  row.addImage(onigiri(moodOf(data), 62)).imageSize = new Size(62, 62);
  row.addSpacer(8);
  (data.limits || []).slice(0, 2).forEach((lim) => { hLimit(row, lim, 54); row.addSpacer(4); });
  row.addSpacer();
  const right = row.addStack();
  right.layoutVertically();
  hText(right, "今日", 10, H.inkSoft);
  hText(right, fmt(data.today.tokens), 22, H.ink, "num");
  hText(right, `${data.today.replies} 則`, 10, H.inkSoft);
  w.addSpacer(4);
  const b = w.addStack();
  b.addSpacer();
  const col = b.addStack();
  col.layoutVertically();
  const msg = hLine(moodOf(data));
  hText(col, msg, 11).centerAlignText();
  col.addImage(wavyLine(Math.min(220, msg.length * 11 + 10)));
  b.addSpacer();
}

function sticky(stack, color, label, value) {
  const n = stack.addStack();
  n.layoutVertically();
  n.backgroundColor = hc(color, 0.35);
  n.cornerRadius = 2;
  n.setPadding(5, 8, 5, 8);
  hText(n, label, 8, H.inkSoft);
  hText(n, value, 15, H.ink, "num");
}

function hLarge(w, data) {
  hMedium(w, data);
  w.addSpacer(10);
  hText(w, "📒 這 30 天", 11);
  w.addSpacer(4);
  const r = w.addStack();
  const cache = data.last30.tokens ? Math.round((data.last30.cache_read / data.last30.tokens) * 100) : 0;
  sticky(r, H.sakura, "tokens", fmt(data.last30.tokens)); r.addSpacer();
  sticky(r, H.matcha, "回覆", String(data.last30.replies)); r.addSpacer();
  sticky(r, H.yamabuki, "API 等值", `$${data.last30.cost}`); r.addSpacer();
  sticky(r, H.ai, "快取", `${cache}%`);
  w.addSpacer(8);
  w.addImage(hatchBars(data.daily.map((d) => d.tokens), 310, 46));
  w.addSpacer(8);
  hText(w, "🍡 模型", 11);
  w.addSpacer(2);
  (data.models || []).slice(0, 3).forEach((m) => {
    const x = w.addStack();
    hText(x, `・${m.name.replace(/^claude-/, "")}`, 10);
    x.addSpacer();
    hText(x, `${fmt(m.tokens)} · $${m.cost}`, 10, H.inkSoft, "num");
  });
  w.addSpacer();
}

// ======================================================================
// 鎖定畫面（所有風格共用）：iOS 會轉成單色，所以只用白色＋透明度區分
// ======================================================================
function lockRing(pct, size, width) {
  const dc = canvas(size, size);
  const r = size / 2 - width / 2, c = size / 2;
  const dot = (deg, a) => {
    const t = ((deg - 90) * Math.PI) / 180;
    fillEllipse(dc, c + r * Math.cos(t) - width / 2, c + r * Math.sin(t) - width / 2, width, width, new Color("#FFFFFF", a));
  };
  for (let d = 0; d < 360; d += 2) dot(d, 0.25);
  const end = Math.min(100, Math.max(0, pct)) * 3.6;
  for (let d = 0; d <= end; d += 1.5) dot(d, 1);
  return dc.getImage();
}

function lockBar(pct, w, h = 6) {
  const dc = canvas(w, h);
  const bar = (x, width, a) => {
    const p = new Path();
    p.addRoundedRect(new Rect(x, 0, width, h), h / 2, h / 2);
    dc.addPath(p); dc.setFillColor(new Color("#FFFFFF", a)); dc.fillPath();
  };
  bar(0, w, 0.25);
  if (pct > 0) bar(0, Math.max(h, (w * Math.min(100, pct)) / 100), 1);
  return dc.getImage();
}

function lockText(stack, s, size, weight = "bold", alpha = 1) {
  const t = stack.addText(s);
  t.font = round(size, weight);
  t.textColor = new Color("#FFFFFF", alpha);
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  return t;
}

function lockScreen(w, data) {
  const s = limitOf(data, "session"), wk = limitOf(data, "week");
  const fam = config.widgetFamily;
  if (fam === "accessoryCircular") {
    if (s) {
      w.backgroundImage = lockRing(s.percent, 76, 7);
      w.addSpacer();
      lockText(w, "5h", 9, "medium", 0.8).centerAlignText();
      lockText(w, `${s.percent}%`, 15).centerAlignText();
      w.addSpacer();
    } else {
      w.addSpacer();
      lockText(w, "今日", 9, "medium", 0.8).centerAlignText();
      lockText(w, fmt(data.today.tokens), 13).centerAlignText();
      w.addSpacer();
    }
  } else if (fam === "accessoryInline") {
    const parts = [];
    if (s) parts.push(`5h ${s.percent}%`);
    if (wk) parts.push(`週 ${wk.percent}%`);
    if (!parts.length) parts.push(`今日 ${fmt(data.today.tokens)}`);
    lockText(w, `✎ ${parts.join(" · ")}`, 12);
  } else {
    // accessoryRectangular
    lockText(w, `✎ Claude · 今日 ${fmt(data.today.tokens)}`, 11, "bold");
    w.addSpacer(4);
    [[s, "5h"], [wk, "週"]].forEach(([lim, tag]) => {
      if (!lim) return;
      const r = w.addStack();
      r.centerAlignContent();
      const tg = r.addStack();
      tg.size = new Size(18, 0);
      lockText(tg, tag, 10, "bold", 0.85);
      tg.addSpacer();
      r.addSpacer(2);
      r.addImage(lockBar(lim.percent, 64)).imageSize = new Size(64, 6);
      r.addSpacer(5);
      lockText(r, `${lim.percent}%`, 11);
      r.addSpacer(4);
      lockText(r, prettyReset(lim.resets, tag === "週"), 8, "medium", 0.7);
      r.addSpacer();
      w.addSpacer(3);
    });
  }
}

// ---------- main ----------
const data = await loadData();
// 小工具設定的 Parameter：填「可愛」→ 可愛版，「像素」→ 像素遊戲版；空白 → 日系手繪風
const param = (typeof args !== "undefined" && args.widgetParameter) || "";
const theme = /可愛|cute/i.test(param) ? "cute" : /像素|pixel|game/i.test(param) ? "game" : "hand";
const family = config.widgetFamily || "medium";
const w = new ListWidget();
const isLock = family.startsWith("accessory");
if (isLock) {
  // lock screen: no background, no padding (iOS draws its own)
} else if (theme === "cute") {
  const g = new LinearGradient();
  g.colors = [C.bgTop, C.bgBottom];
  g.locations = [0, 1];
  w.backgroundGradient = g;
} else if (theme === "game") {
  w.backgroundColor = G.l0;
} else {
  w.backgroundImage = paperBg(family);
}
if (isLock) w.setPadding(0, 0, 0, 0);
else w.setPadding(12, 14, 12, 14);

if (!data && isLock) {
  lockText(w, "✎ 還沒有資料", 11);
} else if (!data) {
  const s = w.addStack();
  s.addSpacer();
  s.addImage(theme === "cute" ? mascot("sleep", 60) : theme === "game" ? sprite("sleep", 64) : onigiri("sleep", 60)).imageSize = new Size(60, 60);
  s.addSpacer();
  w.addSpacer(6);
  text(w, "還沒有資料喔 🌙", 12, theme === "cute" ? C.fg : G.l3, "bold").centerAlignText();
  text(w, "請先在電腦執行 windows\\install.ps1", 10, theme === "cute" ? C.dim : G.l2).centerAlignText();
} else {
  const fam = config.widgetFamily || "medium";
  const L = theme === "cute" ? { accessory, small, medium, large }
    : theme === "game" ? { accessory: gAccessory, small: gSmall, medium: gMedium, large: gLarge }
    : { accessory, small: hSmall, medium: hMedium, large: hLarge };
  if (fam.startsWith("accessory")) lockScreen(w, data);
  else if (fam === "small") L.small(w, data);
  else if (fam === "large" || fam === "extraLarge") L.large(w, data);
  else L.medium(w, data);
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
