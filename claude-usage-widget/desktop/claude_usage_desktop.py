#!/usr/bin/env python3
"""Claude 用量・電腦桌面版（Windows 為主，也可在 macOS / Linux 執行）

- 桌面寵物（預設）：會動的麻糬，表情與動作跟著用量變化；固定角落或自由拖曳；滑鼠移上去顯示剩餘量
- 提醒：定時提醒剩餘量、用量跨過門檻與額度恢復時提醒（寵物對話框＋Windows 通知）
- 其他樣式：透明圓環、玻璃卡片
- 系統匣圖示：圓環＋5 小時額度百分比，滑鼠移上去看詳細，左鍵開關，右鍵選單
- 資料：exporter/export_usage.py 產生的 claude-usage.json（優先讀本機副本，其次 iCloud）

需要：Python 3.8+、Pillow；系統匣需要 pystray（沒有也能只用小視窗）
"""
import json
import os
import socket
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFilter, ImageFont

VERSION = "1.2.0"
HOME = os.path.expanduser("~")
APP_DIR = os.path.join(HOME, ".claude", "token-usage")
SETTINGS_FILE = os.path.join(APP_DIR, "desktop-settings.json")
TAP_URL = "https://claude.ai/settings/usage"
IS_WIN = sys.platform.startswith("win")
LOCK_PORT = 47823
W, H = 340, 168  # 邏輯尺寸（會依螢幕 DPI 放大）

# ------------------------------------------------------------------ 資料
def machine_id():
    """與 exporter 相同的電腦名稱（iCloud 裡的檔名 claude-usage-<電腦>.json）"""
    import re
    raw = os.environ.get("CLAUDE_USAGE_MACHINE") or os.environ.get("COMPUTERNAME") or socket.gethostname() or "pc"
    return re.sub(r"[^A-Za-z0-9_.-]", "_", raw)[:40] or "pc"


def icloud_candidates():
    """這台電腦寫到 iCloud 的檔案可能的位置（新檔名優先，舊版單一檔次之）"""
    dirs = [os.path.join(b, n) for b in (os.path.join(HOME, "iCloudDrive"), os.path.join(HOME, "iCloud Drive"))
            for n in ("iCloud~dk~simonbs~Scriptable", "Scriptable")]
    dirs.append(os.path.join(HOME, "Library", "Mobile Documents", "iCloud~dk~simonbs~Scriptable", "Documents"))
    m = machine_id()
    return [os.path.join(d, f) for d in dirs for f in (f"claude-usage-{m}.json", f"claude-usage-{m}.b.json", "claude-usage.json")]


def data_candidates():
    c = [os.path.join(APP_DIR, "claude-usage.json")] + icloud_candidates()
    env = os.environ.get("CLAUDE_USAGE_JSON")
    return ([env] if env else []) + c


def parse_iso(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def num(v, d=0.0):
    try:
        f = float(v)
        return f if f == f and abs(f) != float("inf") else d
    except (TypeError, ValueError):
        return d


def load_data():
    """回傳 (data, path, error)。取最新的那一份；格式錯誤不會讓程式當掉。"""
    best, err = None, None
    for p in data_candidates():
        try:
            if not os.path.isfile(p):
                continue
            with open(p, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("not an object")
            gen = parse_iso(raw.get("generated"))
            if best is None or (gen and (best[1] is None or gen > best[1])):
                best = (raw, gen, p)
        except (OSError, ValueError) as e:
            err = f"{os.path.basename(p)}：{e}"
    if not best:
        return None, None, err
    raw, gen, path = best
    limits = {}
    for l in raw.get("limits") or []:
        if not isinstance(l, dict):
            continue
        k = str(l.get("kind", "")).lower()
        kind = "session" if ("session" in k or "5h" in k) else "week" if "week" in k else None
        if not kind or kind in limits:
            continue
        pct = l.get("percent")
        valid = isinstance(pct, (int, float)) or (isinstance(pct, str) and pct.strip() != "")
        p = num(pct, None) if valid else None
        limits[kind] = {
            "valid": p is not None, "used": None if p is None else max(0.0, min(100.0, p)),
            "reset_at": parse_iso(l.get("resets_at")), "reset_text": l.get("resets") or "",
        }
    t = raw.get("today") or {}
    data = {
        "generated": gen, "limits": limits, "limits_stale": bool(raw.get("limits_stale")),
        "today": {k: num(t.get(k)) for k in ("tokens", "output", "cache_read", "replies")},
        "daily": raw.get("daily") or [],
    }
    return data, path, None


# ------------------------------------------------------------------ 文字格式
WEEK = "一二三四五六日"


def fmt(n):
    n = num(n)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            x = n / div
            return (f"{x:.0f}" if x >= 100 else f"{x:.1f}".rstrip("0").rstrip(".")) + suf
    return str(int(round(n)))


def pct_num(v):
    if v is None:
        return None
    if v <= 0:
        return 0
    if v >= 100:
        return 100
    return max(1, min(99, round(v)))


def clock(d):
    h, m = d.hour, d.minute
    part = "凌晨" if h < 5 else "早上" if h < 11 else "中午" if h < 13 else "下午" if h < 18 else "晚上"
    return f"{part} {h % 12 or 12}:{m:02d}"


def dur(sec, live=False):
    sec = max(0, int(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if live and h < 24:
        return f"{h}:{m:02d}:{s:02d}"
    if h >= 24:
        d, hh = divmod(h, 24)
        return f"{d} 天 {hh} 小時" if hh else f"{d} 天"
    return f"{h} 小時 {m} 分" if h else f"{max(1, m)} 分鐘"


def reset_line(q, now, live=True):
    if not q or not q["valid"]:
        return "尚無額度資料"
    at = q["reset_at"]
    if not at:
        return f"重置：{q['reset_text']}" if q["reset_text"] else "重置時間不明"
    diff = (at - now).total_seconds()
    if diff <= 0:
        return "已到重置時間，等待更新"
    loc = at.astimezone()
    if diff < 86400:
        return f"{dur(diff, live)} 後重置"
    dd = (loc.date() - now.astimezone().date()).days
    day = "明天" if dd == 1 else f"{loc.month}/{loc.day}（{WEEK[loc.weekday()]}）"
    return f"{day} {clock(loc)} 重置"


def status_text(data, now, err=None):
    if not data:
        return ("資料格式異常" if err else "尚未取得資料"), "error"
    g = data["generated"]
    if not g:
        return "更新時間不明", "warn"
    m = (now - g).total_seconds() / 60
    ago = f"{max(1, round(m))} 分鐘" if m < 60 else f"{round(m / 60)} 小時" if m < 1440 else f"{round(m / 1440)} 天"
    if m < 2:
        txt, lv = "剛剛更新", "ok"
    elif m <= 30:
        txt, lv = f"{ago}前更新", "ok"
    elif m <= 120:
        txt, lv = f"已 {ago}未更新", "warn"
    else:
        txt, lv = f"資料已過期（{ago}前）", "error"
    if data["limits_stale"] and lv == "ok":
        txt, lv = txt + "・額度未更新", "warn"
    return txt, lv


# ------------------------------------------------------------------ 繪圖
FONT_CANDIDATES = {
    "text": ["msjh.ttc", "msjhl.ttc", "PingFang.ttc", "NotoSansCJK-Regular.ttc", "wqy-zenhei.ttc"],
    "bold": ["msjhbd.ttc", "PingFang.ttc", "NotoSansCJK-Bold.ttc", "wqy-zenhei.ttc"],
    "num": ["seguisb.ttf", "segoeuib.ttf", "SF-Pro-Rounded-Semibold.otf", "DejaVuSans-Bold.ttf"],
}
FONT_DIRS = [os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
             "/System/Library/Fonts", "/Library/Fonts", "/usr/share/fonts/truetype/wqy",
             "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/opentype/noto"]
_font_cache = {}


def font(kind, size):
    key = (kind, round(size, 1))
    if key in _font_cache:
        return _font_cache[key]
    f = None
    for name in FONT_CANDIDATES[kind] + FONT_CANDIDATES["text"]:
        for d in FONT_DIRS:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                try:
                    f = ImageFont.truetype(p, int(round(size)))
                    break
                except OSError:
                    continue
        if f:
            break
    if f is None:
        f = ImageFont.load_default()
    _font_cache[key] = f
    return f


THEMES = {
    "dark": {"stops": ["#101C3A", "#1E2F5C", "#2A2350"], "blobs": [("#7F5AF0", 150), ("#2CB1BC", 140), ("#FF6AC1", 100), ("#3A86FF", 130)],
             "ink": (255, 255, 255), "veil": (255, 255, 255, 12), "card": (255, 255, 255), "card_a": (58, 18), "border": (255, 255, 255, 80),
             "a5": "#FFB86B", "aw": "#9AD0FF", "track": (255, 255, 255, 46)},
    "light": {"stops": ["#E6ECF5", "#F3EFF7", "#E8F2EF"], "blobs": [("#AFC0FF", 150), ("#FFC2D9", 140), ("#B5DBFF", 140), ("#C8E8BA", 115)],
              "ink": (28, 28, 30), "veil": (255, 255, 255, 70), "card": (255, 255, 255), "card_a": (165, 100), "border": (255, 255, 255, 220),
              "a5": "#F08300", "aw": "#5856D6", "track": (0, 0, 0, 22)},
}
DANGER = "#FF453A"


def hexrgb(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


_bg_cache = {}


def glass_background(w, h, s, theme):
    key = (w, h, s, theme)
    if key in _bg_cache:
        return _bg_cache[key].copy()
    t = THEMES[theme]
    img = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(img)
    stops = [hexrgb(c) for c in t["stops"]]
    for y in range(h):
        f = y / max(1, h - 1) * (len(stops) - 1)
        i = min(len(stops) - 2, int(f))
        k = f - i
        col = tuple(int(stops[i][j] + (stops[i + 1][j] - stops[i][j]) * k) for j in range(3))
        d.line([(0, y), (w, y)], fill=col + (255,))
    blobs = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blobs)
    pos = [(0.12, 0.15, 0.62), (0.9, 0.2, 0.55), (0.3, 1.0, 0.7), (0.8, 0.92, 0.5)]
    for (hexc, a), (px, py, pr) in zip(t["blobs"], pos):
        r = max(w, h) * pr * 0.42
        bd.ellipse([px * w - r, py * h - r * 0.75, px * w + r, py * h + r * 0.75], fill=hexrgb(hexc, a))
    blobs = blobs.filter(ImageFilter.GaussianBlur(26 * s))
    img = Image.alpha_composite(img, blobs)
    over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    od.rectangle([0, 0, w, h], fill=t["veil"])
    od.polygon([(0, 0), (w * 0.5, 0), (w * 0.22, h), (0, h)], fill=(255, 255, 255, 14 if theme == "dark" else 30))
    img = Image.alpha_composite(img, over)
    _bg_cache[key] = img
    return img.copy()


def ring(draw, cx, cy, r, width, frac, color, track):
    box = [cx - r, cy - r, cx + r, cy + r]
    draw.ellipse(box, outline=track, width=int(width))
    if frac <= 0:
        return
    if frac >= 1:
        draw.ellipse(box, outline=color, width=int(width))
        return
    end = -90 + 360 * frac
    draw.arc(box, -90, end, fill=color, width=int(width))
    import math
    rr = r - width / 2
    for ang in (-90, end):  # 圓角端點
        x = cx + rr * math.cos(math.radians(ang))
        y = cy + rr * math.sin(math.radians(ang))
        draw.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=color)


def severity_color(used, base):
    return hexrgb(DANGER) if used is not None and used >= 90 else hexrgb(base)


def render_panel(data, now, s=1.0, theme="dark", err=None):
    """整個小視窗畫成一張圖（s = DPI 縮放）。"""
    t = THEMES[theme]
    ink = t["ink"]
    w, h = int(W * s), int(H * s)
    img = glass_background(w, h, s, theme)
    S = 3  # 圓環 3 倍超取樣，邊緣平滑
    d = ImageDraw.Draw(img)
    P = lambda v: v * s
    soft = ink + (178,)
    # 標題列
    cx_, cy_, r_ = P(20), P(19.5), P(6)  # 四角星（不依賴字型）
    q_ = r_ * 0.3
    d.polygon([(cx_, cy_ - r_), (cx_ + q_, cy_ - q_), (cx_ + r_, cy_), (cx_ + q_, cy_ + q_), (cx_, cy_ + r_),
               (cx_ - q_, cy_ + q_), (cx_ - r_, cy_), (cx_ - q_, cy_ - q_)], fill=hexrgb(t["a5"]))
    d.text((P(30), P(10)), "Claude", font=font("bold", P(15)), fill=ink + (255,))
    st, lv = status_text(data, now, err)
    col = soft if lv == "ok" else hexrgb("#FF9F0A" if lv == "warn" else DANGER)
    f = font("text", P(10.5))
    tw = d.textlength(st, font=f)
    d.text((w - P(34) - tw, P(13)), st, font=f, fill=col)
    d.text((w - P(24), P(9)), "–", font=font("bold", P(15)), fill=soft)  # 收起按鈕
    # 圓環
    q5 = data["limits"].get("session") if data else None
    qw = data["limits"].get("week") if data else None
    rs = 104
    ringimg = Image.new("RGBA", (int(P(rs) * S), int(P(rs) * S)), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ringimg)
    c = P(rs) * S / 2
    lw = P(rs) * S * 0.13
    for q, base, r in ((q5, t["a5"], c - lw / 2 - 2), (qw, t["aw"], c - lw * 1.5 - P(rs) * S * 0.03 - 2)):
        frac = (q["used"] / 100) if q and q["valid"] else 0
        ring(rd, c, c, r + lw / 2, lw, frac, severity_color(q["used"] if q else None, base), t["track"])
    ringimg = ringimg.resize((int(P(rs)), int(P(rs))), Image.LANCZOS)
    img.alpha_composite(ringimg, (int(P(14)), int(P(46))))
    # 玻璃卡片
    x0, y0, x1, y1 = P(134), P(42), w - P(14), h - P(12)
    card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    top_a, bot_a = t["card_a"]
    grad = Image.new("L", (1, 256))
    for i in range(256):
        grad.putpixel((0, i), int(top_a + (bot_a - top_a) * i / 255))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([x0, y0, x1, y1], radius=P(16), fill=255)
    fill = Image.new("RGBA", (w, h), t["card"] + (0,))
    fill.putalpha(Image.composite(grad.resize((w, h)), Image.new("L", (w, h), 0), mask))
    img = Image.alpha_composite(img, fill)
    cd.rounded_rectangle([x0, y0, x1, y1], radius=P(16), outline=t["border"], width=max(1, int(P(1))))
    img = Image.alpha_composite(img, card)
    d = ImageDraw.Draw(img)
    # 額度兩列
    ix, iw = x0 + P(12), (x1 - x0) - P(24)
    rows = ((q5, "5 小時", t["a5"]), (qw, "每週", t["aw"]))
    for i, (q, label, base) in enumerate(rows):
        ry = y0 + P(11) + i * P(37)
        d.ellipse([ix, ry + P(5), ix + P(8), ry + P(13)], fill=hexrgb(base))
        d.text((ix + P(14), ry), f"{label}・已用", font=font("bold", P(12)), fill=ink + (255,))
        used = q["used"] if q and q["valid"] else None
        pt = "—" if used is None else f"{pct_num(used)}%"
        fnum = font("num", P(24))
        pw = d.textlength(pt, font=fnum)
        ft = font("text", P(10.5))
        room = iw - P(14) - pw - P(8)
        rl = reset_line(q, now) if data else "—"
        if d.textlength(rl, font=ft) > room and q and q["reset_at"]:  # 太長就縮短
            loc = q["reset_at"].astimezone()
            for cand in (f"{loc.month}/{loc.day} {clock(loc).replace(' ', '')} 重置", f"{loc.month}/{loc.day} 重置"):
                rl = cand
                if d.textlength(rl, font=ft) <= room:
                    break
        passed = q and q["valid"] and q["reset_at"] and q["reset_at"] <= now
        if passed:
            rl = "等待更新"
        d.text((ix + P(14), ry + P(17)), rl, font=ft, fill=hexrgb("#FF9F0A") if passed else soft)
        d.text((ix + iw - pw, ry + P(2)), pt, font=fnum, fill=hexrgb(DANGER) if used is not None and used >= 90 else ink + (255,))
    td = data["today"] if data else {"tokens": 0, "output": 0, "replies": 0}
    d.text((ix, y1 - P(22)), f"今日 {fmt(td['tokens'])}・輸出 {fmt(td['output'])}・{int(td['replies'])} 則",
           font=font("text", P(10.5)), fill=soft)
    return img


# ---- 透明版（預設）：沒有底色，只有圓環、兩種額度與倒數，文字加柔和陰影 ----
CW, CH = 316, 124  # 透明版邏輯尺寸
CLEAN = {
    "light": {"ink": (255, 255, 255), "shadow": (0, 0, 0), "shadow_a": 0.75, "track": (255, 255, 255, 70),
              "a5": "#FFB340", "aw": "#6AC4FF", "warn": "#FFB340"},
    "dark": {"ink": (28, 28, 30), "shadow": (255, 255, 255), "shadow_a": 0.85, "track": (0, 0, 0, 40),
             "a5": "#E67700", "aw": "#3B5BDB", "warn": "#C2410C"},
}


def render_clean(data, now, s=1.0, text="light", err=None):
    """透明背景（alpha=1 讓整塊仍可拖曳）＋陰影，回傳 RGBA。text: light=白字（深色桌布）/ dark=黑字（淺色桌布）"""
    t = CLEAN[text]
    w, h = int(CW * s), int(CH * s)
    P = lambda v: v * s
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    ink = t["ink"]
    q5 = data["limits"].get("session") if data else None
    qw = data["limits"].get("week") if data else None
    st, lv = status_text(data, now, err)
    dim = lv == "error"
    # 圓環（3 倍超取樣）
    rs, S = 104, 3
    big = Image.new("RGBA", (int(P(rs) * S), int(P(rs) * S)), (0, 0, 0, 0))
    rd = ImageDraw.Draw(big)
    c = P(rs) * S / 2
    lw = P(rs) * S * 0.14
    for q, base, r in ((q5, t["a5"], c - 2), (qw, t["aw"], c - lw - P(rs) * S * 0.035 - 2)):
        used = q["used"] if q and q["valid"] else None
        col = hexrgb(DANGER) if used is not None and used >= 90 else hexrgb(base, 150 if dim else 255)
        ring(rd, c, c, r, lw, (used or 0) / 100, col, t["track"])
    layer.alpha_composite(big.resize((int(P(rs)), int(P(rs))), Image.LANCZOS), (int(P(4)), int(P(10))))
    # 兩列：標題用圓環同色、百分比大字、下方倒數／重置時間
    x0, x1 = P(124), w - P(6)
    flab, fpct, fsub = font("bold", P(16)), font("num", P(31)), font("bold", P(13.5))
    for i, (q, label, base) in enumerate(((q5, "5 小時", t["a5"]), (qw, "每週", t["aw"]))):
        y = P(8) + i * P(56)
        used = q["used"] if q and q["valid"] else None
        d.text((x0, y + P(4)), f"{label}・已用", font=flab, fill=hexrgb(base))
        pt = "—" if used is None else f"{pct_num(used)}%"
        pw = d.textlength(pt, font=fpct)
        d.text((x1 - pw, y - P(4)), pt, font=fpct, fill=hexrgb(DANGER) if used is not None and used >= 90 else ink + (255,))
        sub = reset_line(q, now) if data else "尚未取得資料"
        room = x1 - x0
        if d.textlength(sub, font=fsub) > room and q and q.get("reset_at"):
            loc = q["reset_at"].astimezone()
            sub = f"{loc.month}/{loc.day} {clock(loc).replace(' ', '')} 重置"
        passed = q and q["valid"] and q["reset_at"] and q["reset_at"] <= now
        d.text((x0, y + P(28)), sub, font=fsub, fill=hexrgb(t["warn"]) if passed else ink + (235,))
    if lv != "ok":  # 資料未更新／過期才顯示
        d.text((x0, P(110)), st, font=font("bold", P(10.5)), fill=hexrgb(t["warn"]))
    # 陰影：取內容 alpha 模糊後墊在下面
    a = layer.split()[3]
    sh = a.filter(ImageFilter.GaussianBlur(P(2.2))).point(lambda v: int(min(255, v * t["shadow_a"] * 1.6)))
    shadow = Image.new("RGBA", (w, h), t["shadow"] + (0,))
    shadow.putalpha(sh)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 1))  # alpha 1：肉眼看不見，但整塊都能拖曳／右鍵
    out.alpha_composite(shadow, (0, int(P(1))))
    out.alpha_composite(layer)
    return out


# ---- Windows 逐像素透明（UpdateLayeredWindow）----
def _win_api():
    import ctypes
    from ctypes import wintypes as wt
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    u.GetParent.restype = wt.HWND; u.GetParent.argtypes = [wt.HWND]
    u.GetWindowLongW.restype = ctypes.c_long; u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    u.SetWindowLongW.restype = ctypes.c_long; u.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
    u.GetDC.restype = wt.HDC; u.GetDC.argtypes = [wt.HWND]
    u.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    g.CreateCompatibleDC.restype = wt.HDC; g.CreateCompatibleDC.argtypes = [wt.HDC]
    g.CreateDIBSection.restype = wt.HBITMAP
    g.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
    g.SelectObject.restype = wt.HGDIOBJ; g.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    g.DeleteObject.argtypes = [wt.HGDIOBJ]; g.DeleteDC.argtypes = [wt.HDC]
    u.UpdateLayeredWindow.restype = wt.BOOL
    u.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.c_void_p, ctypes.c_void_p, wt.HDC, ctypes.c_void_p,
                                      wt.DWORD, ctypes.c_void_p, wt.DWORD]
    return ctypes, wt, u, g


def win_hwnd(root):
    ctypes, wt, u, g = _win_api()
    return u.GetParent(root.winfo_id()) or root.winfo_id()


def win_set_layered(root, on):
    ctypes, wt, u, g = _win_api()
    hwnd = win_hwnd(root)
    ex = u.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
    ex = (ex | 0x80000 | 0x80) if on else (ex & ~0x80000)  # WS_EX_LAYERED | WS_EX_TOOLWINDOW
    u.SetWindowLongW(hwnd, -20, ex)


# ------------------------------------------------------------------ 桌面寵物（麻糬）
import math

PET_LOOP = 40      # 每個動作循環的影格數（10 fps → 4 秒）
PET_FPS = 10


def mood_of(data, now):
    """與 iPhone 版相同的門檻：依最受限制的額度決定狀態。"""
    if not data:
        return "nodata", None
    _, lv = status_text(data, now)
    if lv == "error":
        return "stale", None
    qs = [(k, q) for k, q in data["limits"].items() if q and q["valid"]]
    if not qs:
        return "working", None
    kind, q = max(qs, key=lambda kq: kq[1]["used"])
    if q["reset_at"] and q["reset_at"] <= now:
        return "stale", kind
    u = q["used"]
    st = "sleep" if u >= 100 else "waiting" if u >= 90 else "tired" if u >= 75 else "tea" if u >= 50 else "working" if u >= 25 else "energetic"
    return st, kind


def _bez(p0, p1, p2, n=12):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def _rot(pts, cx, cy, deg):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca) for x, y in pts]


COCOA = (89, 72, 63)
CREAM = (255, 246, 236)
PEACH = (243, 181, 165)
SAGE = (168, 197, 173)
LAVENDER = (216, 201, 232)
BUTTER = (246, 217, 142)


class _Blend:
    """ImageDraw 的替身：每次繪製都畫在小圖層再 alpha 合成，半透明顏色才會正確混色。"""

    def __init__(self, img):
        self.img = img

    def _go(self, pts, pad, fn):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, y0 = int(max(0, min(xs) - pad - 2)), int(max(0, min(ys) - pad - 2))
        x1, y1 = int(min(self.img.width, max(xs) + pad + 3)), int(min(self.img.height, max(ys) + pad + 3))
        if x1 <= x0 or y1 <= y0:
            return
        layer = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        fn(ImageDraw.Draw(layer), lambda q: [(x - x0, y - y0) for x, y in q])
        self.img.alpha_composite(layer, (x0, y0))

    def ellipse(self, box, fill):
        pts = [(box[0], box[1]), (box[2], box[3])]
        self._go(pts, 0, lambda d, sh: d.ellipse([c for p in sh(pts) for c in p], fill=fill))

    def polygon(self, pts, fill):
        self._go(pts, 0, lambda d, sh: d.polygon(sh(pts), fill=fill))

    def line(self, pts, fill, width=1, joint=None):
        self._go(pts, width, lambda d, sh: d.line(sh(pts), fill=fill, width=width, joint=joint))

    def text(self, xy, txt, font, fill):
        bb = ImageDraw.Draw(self.img).textbbox(xy, txt, font=font)
        pts = [(bb[0], bb[1]), (bb[2], bb[3])]
        self._go(pts, 2, lambda d, sh: d.text(sh([xy])[0], txt, font=font, fill=fill))


def render_pet(state, frame, px):
    """畫一格寵物動畫（RGBA，透明背景）。100×100 單位座標，4 倍超取樣。"""
    SS = 4
    k = px * SS / 100.0
    img = Image.new("RGBA", (px * SS, px * SS), (0, 0, 0, 0))
    d = _Blend(img)
    t = frame / PET_LOOP                      # 0..1
    wave = math.sin(2 * math.pi * t)
    blink = frame in (33, 34) and state in ("working", "tea", "stale", "nodata", "energetic")
    # 姿勢：彈跳、呼吸、趴下
    lying = state in ("waiting", "sleep")
    jump = max(0.0, math.sin(4 * math.pi * t)) * 7 if state == "energetic" else 0.0
    breathe = 1 + 0.025 * wave
    sx, sy = ((1.18, 0.64) if state == "waiting" else (1.1, 0.86)) if lying else (1 / breathe, breathe)
    if state == "tired":
        sx, sy = 1.04, 0.95
    sway = 4 * math.sin(2 * math.pi * t) if state == "tired" else 0
    ground = 90

    def T(x, y):
        return ((50 + (x - 50) * sx + sway * (ground - y) / 60) * k, (ground - (ground - y) * sy - jump) * k)

    def L(pts, col, w):
        d.line([T(x, y) for x, y in pts], fill=col, width=max(1, int(w * k)), joint="curve")

    def E(x, y, rw, rh, col):
        cx, cy = T(x, y)
        d.ellipse([cx - rw * k / 2, cy - rh * k / 2, cx + rw * k / 2, cy + rh * k / 2], fill=col)

    def poly(pts, col):
        d.polygon([T(x, y) for x, y in pts], fill=col)

    # 地面陰影（跳起來時變小）
    sh = 1 - jump / 14
    d.ellipse([(50 - 30 * sh) * k, (ground - 3) * k, (50 + 30 * sh) * k, (ground + 4) * k], fill=COCOA + (40,))
    # 身體（上圓下扁的麻糬形）
    body = []
    for i in range(56):
        a = i / 56 * 2 * math.pi
        c, s = math.cos(a), math.sin(a)
        x = 50 + 38 * math.copysign(abs(c) ** 0.82, c)
        y = 64 + (28 if s < 0 else 22) * math.copysign(abs(s) ** (0.95 if s < 0 else 0.7), s)
        body.append((x, y))
    bpts = [T(x, y) for x, y in body]
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon(bpts, fill=255)
    base = Image.new("RGBA", img.size, CREAM + (255,))
    shade = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    cx, cy = T(54, 80)
    sd.ellipse([cx - 34 * k, cy - 14 * k, cx + 34 * k, cy + 14 * k], fill=PEACH + (60,))
    hx, hy = T(33, 47)
    sd.ellipse([hx - 10 * k, hy - 6 * k, hx + 10 * k, hy + 6 * k], fill=(255, 255, 255, 230))
    base = Image.alpha_composite(base, shade)
    img.paste(base, (0, 0), mask)
    d = _Blend(img)
    d.line(bpts + [bpts[0]], fill=COCOA + (120,), width=max(1, int(1.6 * k)), joint="curve")
    # 嫩芽（葉子隨時間擺動；趴著時不畫）
    if not lying:
        top = (51, 19)
        L(_bez((50, 37), (48.5, 28), top), (134, 173, 142, 255), 2.2)
        sw = 7 * wave
        left = _bez(top, (42, 21), (37, 13)) + _bez((37, 13), (44, 8), top)
        right = _bez(top, (58, 17), (66, 9)) + _bez((66, 9), (57, 8), top)
        poly(_rot(left, *top, -sw), SAGE + (255,))
        poly(_rot(right, *top, sw * 0.8), SAGE + (255,))
    # 臉
    fy = 64 if not lying else 66
    ex1, ex2, mx = 40, 60, 50
    for cxh in (30, 70):
        E(cxh, fy + 6, 12, 7, PEACH + (120,))
    ink = COCOA + (255,)

    def eye_open(x, y, look=0.0):
        E(x + look, y, 5.6, 6.6, ink)
        E(x + look - 1.2, y - 1.6, 2, 2, (255, 255, 255, 255))

    def arc(x, y, up=True):
        L(_bez((x - 4.5, y + (2 if up else -1)), (x, y + (-5 if up else 4)), (x + 4.5, y + (2 if up else -1))), ink, 2.2)

    if blink:
        for x in (ex1, ex2):
            L([(x - 4.5, fy), (x + 4.5, fy)], ink, 2)
    elif state == "energetic":
        arc(ex1, fy - 1); arc(ex2, fy - 1)
    elif state in ("tea", "sleep"):
        arc(ex1, fy, up=False); arc(ex2, fy, up=False)
    elif state == "tired":
        for x in (ex1, ex2):
            L([(x - 5, fy - 1), (x + 5, fy - 1)], ink, 2)
            E(x, fy + 1.5, 5, 3, ink)
    elif state == "waiting":
        for x in (ex1, ex2):
            L([(x - 4.5, fy + 1), (x + 4.5, fy + 1)], ink, 2)
    elif state == "stale":
        look = 2.2 * math.sin(2 * math.pi * t * 2)
        eye_open(ex1, fy - 1, look); eye_open(ex2, fy - 1, look)
    else:
        eye_open(ex1, fy); eye_open(ex2, fy)
    my = fy + 6
    if state == "energetic":
        poly([(mx - 4.5, my - 1), (mx + 4.5, my - 1), (mx + 3, my + 3.4), (mx, my + 4.6), (mx - 3, my + 3.4)], ink)
        E(mx, my + 2.6, 4, 2.2, (243, 160, 160, 255))
    elif state == "tired":
        L([(mx - 4, my + 1), (mx - 1.4, my - 0.4), (mx + 1.4, my + 1), (mx + 4, my - 0.4)], ink, 1.6)
    elif state in ("sleep", "stale"):
        E(mx, my + 1, 3.4, 3.2, ink)
    elif state == "waiting":
        L([(mx - 2.5, my + 1), (mx + 2.5, my + 1)], ink, 1.6)
    else:
        L(_bez((mx - 3.4, my), (mx, my + 3.4), (mx + 3.4, my)), ink, 1.8)

    def hand(x, y):
        E(x, y, 8, 8, COCOA + (130,))
        E(x, y, 6.4, 6.4, CREAM + (255,))

    # 各狀態的動作與道具
    if state == "energetic":
        a = 18 * math.sin(4 * math.pi * t)
        for side, sgn in ((14, -1), (86, 1)):
            tip = _rot([(side + sgn * 8, 50)], side, 66, a * sgn)[0]
            L([(side, 64), tip], COCOA + (200,), 1.8)
            hand(*tip)
        for i, (x, y, r) in enumerate(((10, 22, 5), (90, 18, 4), (92, 36, 2.6))):
            rr = r * (0.6 + 0.4 * abs(math.sin(2 * math.pi * t + i)))
            q = rr * 0.3
            poly([(x, y - rr), (x + q, y - q), (x + rr, y), (x + q, y + q), (x, y + rr), (x - q, y + q), (x - rr, y), (x - q, y - q)], BUTTER + (255,))
    elif state == "working":
        a = 10 * math.sin(4 * math.pi * t)
        p1, p2 = _rot([(84, 74), (96, 58)], 84, 74, a)
        L([p1, p2], BUTTER + (255,), 5)
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        n = math.hypot(dx, dy) or 1
        tip = (p2[0] + dx / n * 4.5, p2[1] + dy / n * 4.5)
        L([p2, tip], (234, 217, 188, 255), 4)
        E(tip[0] + dx / n * 1.5, tip[1] + dy / n * 1.5, 2.2, 2.2, ink)
        hand(84, 74)
    elif state == "tea":
        cx0, cy0 = 84, 88
        poly([(cx0 - 8, cy0 - 11), (cx0 + 8, cy0 - 11), (cx0 + 6.4, cy0), (cx0 - 6.4, cy0)], LAVENDER + (255,))
        L([(cx0 - 8, cy0 - 11), (cx0 + 8, cy0 - 11), (cx0 + 6.4, cy0), (cx0 - 6.4, cy0), (cx0 - 8, cy0 - 11)], COCOA + (170,), 1.1)
        for j in range(2):  # 熱氣往上飄
            ph = (t + j * 0.5) % 1
            yb = cy0 - 14 - ph * 10
            a_ = int(160 * (1 - ph))
            L(_bez((cx0 - 3 + j * 5, yb), (cx0 - 6 + j * 5, yb - 5), (cx0 - 2 + j * 5, yb - 10)), (160, 150, 145, a_), 1.3)
        hand(cx0 - 9, cy0 - 6)
    elif state == "tired":
        ph = t % 1
        yy = 30 + ph * 14
        poly([(82, yy - 5.5), (85.4, yy + 1.4), (82, yy + 4.2), (78.6, yy + 1.4)], (139, 169, 201, int(220 * (1 - ph * 0.6))))
    elif state == "waiting":
        flip = (frame // 20) % 2
        hx0, hy0 = 80, 76
        L([(hx0 - 7, hy0 - 10), (hx0 + 7, hy0 - 10)], ink, 1.6)
        L([(hx0 - 7, hy0 + 10), (hx0 + 7, hy0 + 10)], ink, 1.6)
        L([(hx0 - 5.5, hy0 - 9.5), (hx0 + 5.5, hy0 - 9.5), (hx0, hy0), (hx0 + 5.5, hy0 + 9.5), (hx0 - 5.5, hy0 + 9.5), (hx0, hy0), (hx0 - 5.5, hy0 - 9.5)], COCOA + (200,), 1.1)
        sand = PEACH + (255,)
        if flip:
            poly([(hx0 - 3, hy0 - 5.5), (hx0 + 3, hy0 - 5.5), (hx0, hy0 - 1.5)], sand)
        else:
            poly([(hx0, hy0 + 3), (hx0 + 4.2, hy0 + 9), (hx0 - 4.2, hy0 + 9)], sand)
        for j in range(3):  # 「…」依序出現
            if frame % 30 >= j * 8:
                E(64 + j * 6, 40, 3, 3, COCOA + (140,))
    elif state == "sleep":
        # 被子蓋到下巴以下（直接用畫布座標，臉露在外面）
        edge = [(6, 82), (20, 78), (35, 81.5), (50, 78), (65, 81.5), (80, 78), (94, 82)]
        d.polygon([(x * k, y * k) for x, y in [(4, 93)] + edge + [(96, 93)]], fill=LAVENDER + (250,))
        for yy in range(84, 92, 6):
            for xx in range(10 + (yy // 6 % 2) * 6, 92, 12):
                d.ellipse([(xx - 1.2) * k, (yy - 1.2) * k, (xx + 1.2) * k, (yy + 1.2) * k], fill=(255, 255, 255, 170))
        d.line([(x * k, y * k) for x, y in edge], fill=COCOA + (90,), width=max(1, int(1.1 * k)), joint="curve")
        for j in range(2):  # zZ 往上飄
            ph = (t + j * 0.5) % 1
            f = font("num", (11 + 4 * j) * k)
            d.text(((72 + j * 8 + 4 * ph) * k, (30 - j * 6 - ph * 18) * k), "z", font=f, fill=(150, 130, 200, int(230 * (1 - ph))))
    elif state == "stale":
        L([(86, 30), (90, 30)], ink, 1.4)
        f = font("num", 14 * k)
        d.text((82 * k, (10 + 2 * wave) * k), "?", font=f, fill=(150, 130, 200, 230))
    elif state == "nodata":
        f = font("num", 18 * k)
        d.text((74 * k, (4 + 3 * wave) * k), "?", font=f, fill=(150, 130, 200, 240))
    return img.resize((px, px), Image.LANCZOS)


def remain_text(q):
    if not q or not q["valid"]:
        return "無資料"
    return f"剩 {pct_num(100 - q['used'])}%"


def render_card(data, now, s=1.0, err=None, message=None, dark=True):
    """滑鼠移到寵物上顯示的資訊卡；message 不為空時當作提醒對話框。"""
    w = int(264 * s)
    P = lambda v: v * s
    bg = (30, 30, 34, 238) if dark else (255, 255, 255, 245)
    ink = (255, 255, 255) if dark else (28, 28, 30)
    soft = ink + (170,)
    lines_h = P(158) if not message else P(64 + 20 * max(0, len(_wrap(message, 17)) - 1))
    h = int(lines_h)
    img = Image.new("RGBA", (w + int(P(16)), h + int(P(16))), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([P(8), P(10), P(8) + w, P(10) + h], radius=P(16), fill=(0, 0, 0, 90))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(P(5))))
    d = ImageDraw.Draw(img)
    x0, y0 = P(8), P(6)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=P(16), fill=bg, outline=(255, 255, 255, 40) if dark else (0, 0, 0, 25), width=1)
    if message:
        d.text((x0 + P(14), y0 + P(12)), "麻糬提醒你", font=font("bold", P(12)), fill=hexrgb("#FFB340" if dark else "#E67700"))
        for i, ln in enumerate(_wrap(message, 17)):
            d.text((x0 + P(14), y0 + P(32) + i * P(20)), ln, font=font("bold", P(14)), fill=ink + (255,))
        return img
    st, lv = status_text(data, now, err)
    d.text((x0 + P(14), y0 + P(10)), "Claude 用量", font=font("bold", P(13)), fill=ink + (255,))
    f = font("text", P(10.5))
    tw = d.textlength(st, font=f)
    d.text((x0 + w - P(14) - tw, y0 + P(12)), st, font=f, fill=soft if lv == "ok" else hexrgb("#FF9F0A"))
    rows = ((data["limits"].get("session") if data else None, "5 小時", "#FFB340"),
            (data["limits"].get("week") if data else None, "每週", "#6AC4FF"))
    for i, (q, label, col) in enumerate(rows):
        y = y0 + P(36) + i * P(44)
        used = q["used"] if q and q["valid"] else None
        d.text((x0 + P(14), y), label, font=font("bold", P(13)), fill=hexrgb(col))
        right = "—" if used is None else f"剩 {pct_num(100 - used)}%　已用 {pct_num(used)}%"
        fr = font("bold", P(13))
        d.text((x0 + w - P(14) - d.textlength(right, font=fr), y), right, font=fr, fill=ink + (255,))
        bx0, bx1, by = x0 + P(14), x0 + w - P(14), y + P(20)
        d.rounded_rectangle([bx0, by, bx1, by + P(5)], radius=P(3), fill=ink + (40,))
        if used:
            d.rounded_rectangle([bx0, by, bx0 + (bx1 - bx0) * min(1, used / 100), by + P(5)], radius=P(3),
                                fill=hexrgb(DANGER) if used >= 90 else hexrgb(col))
        d.text((x0 + P(14), by + P(8)), reset_line(q, now) if data else "尚未取得資料", font=font("text", P(10.5)), fill=soft)
    td = data["today"] if data else {"tokens": 0, "output": 0, "replies": 0}
    d.text((x0 + P(14), y0 + h - P(22)), f"今日 {fmt(td['tokens'])} tokens・輸出 {fmt(td['output'])}・{int(td['replies'])} 則",
           font=font("text", P(10.5)), fill=soft)
    return img


def _wrap(text, n):
    out, cur = [], ""
    for ch in text:
        cur += ch
        if len(cur) >= n or ch == "\n":
            out.append(cur.strip("\n"))
            cur = ""
    if cur:
        out.append(cur)
    return out or [""]


# ------------------------------------------------------------------ 提醒
def _read_generated(path):
    try:
        with open(path, encoding="utf-8") as f:
            return parse_iso(json.load(f).get("generated"))
    except (OSError, ValueError, AttributeError):
        return None


def icloud_running():
    """Windows：iCloud for Windows 有沒有在執行（看有沒有 iCloud 開頭的程序）。其他系統回傳 None（不檢查）。"""
    if not IS_WIN:
        return None
    import subprocess
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=15,
                             creationflags=0x08000000, errors="ignore").stdout
    except (OSError, subprocess.SubprocessError):
        return None
    names = [ln.split(",")[0].strip('"').lower() for ln in out.splitlines() if ln.strip()]
    return any(n.startswith("icloud") for n in names)


def icloud_status():
    """檢查手機能不能收到新資料。回傳 {"ok", "reason", "running", "lag_min"}。
    1) iCloud 程式沒在跑 → 電腦 iCloud 資料夾的檔案雖然會更新，但傳不上雲端
    2) iCloud 資料夾的檔案比本機副本舊 30 分鐘以上 → 寫入 iCloud 資料夾失敗"""
    local = _read_generated(os.path.join(APP_DIR, "claude-usage.json"))
    cloud_files = [p for p in icloud_candidates() if os.path.isfile(p)]
    cloud_path = cloud_files[0] if cloud_files else None
    gens = [g for g in (_read_generated(p) for p in cloud_files) if g]   # 輪流寫的兩個檔案取最新
    cloud = max(gens) if gens else None
    running = icloud_running()
    lag = (local - cloud).total_seconds() / 60 if local and cloud else None
    if running is False:
        return {"ok": False, "reason": "iCloud 沒有在執行", "running": running, "lag_min": lag}
    if cloud_path is None and IS_WIN:
        return {"ok": False, "reason": "找不到 iCloud 裡的 Scriptable 資料夾", "running": running, "lag_min": lag}
    if lag is not None and lag > 30:
        return {"ok": False, "reason": f"iCloud 資料夾的資料比電腦舊 {round(lag)} 分鐘", "running": running, "lag_min": lag}
    return {"ok": True, "reason": "", "running": running, "lag_min": lag}


EXPORT_TASK = "ClaudeUsageWidgetExport"


def trigger_export():
    """立刻請匯出程式向 Claude 查詢一次（不用等每 5 分鐘的排程）。成功送出回傳 True。
    Windows：執行工作排程器的 ClaudeUsageWidgetExport；其他系統或失敗時直接執行 export_usage.py。"""
    import subprocess
    flags = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW
    if IS_WIN:
        try:
            r = subprocess.run(["schtasks", "/Run", "/TN", EXPORT_TASK], capture_output=True, timeout=15, creationflags=flags)
            if r.returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    script = os.path.join(APP_DIR, "export_usage.py")
    if not os.path.isfile(script):
        return False
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    try:
        subprocess.Popen([w if os.path.isfile(w) else exe, script], cwd=APP_DIR, creationflags=flags,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def summary_message(data, now):
    if not data:
        return "還沒有收到用量資料喔"
    parts = []
    for kind, label in (("session", "5 小時"), ("week", "每週")):
        q = data["limits"].get(kind)
        if q and q["valid"]:
            parts.append(f"{label}剩 {pct_num(100 - q['used'])}%（{reset_line(q, now, live=False)}）")
    return "，".join(parts) if parts else "目前讀不到額度資料"


def check_alerts(data, now, st):
    """回傳要提醒的訊息清單，並更新 st['alerts']（記錄每個重置週期已提醒到哪個門檻）。"""
    msgs = []
    if not data:
        return msgs
    _, lv = status_text(data, now)
    if lv == "error":
        return msgs
    al = st.setdefault("alerts", {})
    rules = {"session": ("5 小時", (50, 75, 90, 100)), "week": ("每週", (75, 90, 100))}
    for kind, (label, ths) in rules.items():
        q = data["limits"].get(kind)
        if not q or not q["valid"]:
            continue
        key = q["reset_at"].isoformat() if q["reset_at"] else "?"
        used = q["used"]
        prev = al.get(kind) or {}
        level = max([th for th in ths if used >= th] or [0])
        if prev.get("key") and prev.get("key") != key and prev.get("used", 0) - used >= 20:
            msgs.append(f"{label}額度已恢復！現在剩 {pct_num(100 - used)}%")
            prev = {}
        if st.get("threshold_alerts", True) and level > prev.get("level", 0) and prev.get("key", key) == key:
            if level >= 100:
                msgs.append(f"{label}額度用完了，{reset_line(q, now, live=False)}")
            else:
                msgs.append(f"{label}額度已用 {level}%，剩 {pct_num(100 - used)}%")
        if prev.get("key") != key or level > prev.get("level", 0):
            al[kind] = {"key": key, "level": max(level, prev.get("level", 0) if prev.get("key") == key else level), "used": used}
        else:
            al[kind]["used"] = used
    interval = st.get("remind_min", 60)
    last = st.get("last_remind", 0)
    if interval and time.time() - last >= interval * 60:
        if last:  # 第一次啟動不立刻提醒
            msgs.append(summary_message(data, now))
        st["last_remind"] = time.time()
    return msgs


def render_tray(data, now, size=64):
    """系統匣圖示：5 小時額度圓環＋數字。資料過期或缺少時顯示灰色。"""
    S = 4
    big = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    q = data["limits"].get("session") if data else None
    _, lv = status_text(data, now)
    used = q["used"] if q and q["valid"] else None
    if used is None or lv == "error":
        col = (142, 142, 147, 255)
    else:
        col = hexrgb("#34C759" if used < 50 else "#FFCC00" if used < 75 else "#FF9500" if used < 90 else "#FF3B30")
    lw = size * S * 0.16
    c = size * S / 2
    ring(d, c, c, c - 2, lw, (used or 0) / 100, col, (128, 128, 128, 110))
    txt = "!" if lv == "error" else ("—" if used is None else str(pct_num(used)))
    f = font("num", size * S * (0.42 if len(txt) < 3 else 0.33))
    tw = d.textlength(txt, font=f)
    bbox = d.textbbox((0, 0), txt, font=f)
    th = bbox[3] - bbox[1]
    d.text((c - tw / 2, c - th / 2 - bbox[1]), txt, font=f, fill=(255, 255, 255, 255),
           stroke_width=int(size * S * 0.04), stroke_fill=(0, 0, 0, 200))
    return big.resize((size, size), Image.LANCZOS)


def tooltip(data, now, err=None):
    if not data:
        return "Claude 用量：" + (status_text(data, now, err)[0])
    parts = ["Claude 用量"]
    for kind, label in (("session", "5 小時"), ("week", "每週")):
        q = data["limits"].get(kind)
        if q and q["valid"]:
            parts.append(f"{label} 已用 {pct_num(q['used'])}%・{reset_line(q, now, live=False)}")
    parts.append(f"今日 {fmt(data['today']['tokens'])} tokens・{status_text(data, now)[0]}")
    return "\n".join(parts)[:127]  # Windows 系統匣提示上限


# ------------------------------------------------------------------ 設定與開機啟動
def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            s = json.load(f)
            return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(s):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)
    except OSError:
        pass


def startup_path():
    if not IS_WIN:
        return None
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "ClaudeUsageDesktop.vbs")


def autostart_enabled():
    p = startup_path()
    return bool(p and os.path.isfile(p))


def set_autostart(on):
    p = startup_path()
    if not p:
        return
    if not on:
        try:
            os.remove(p)
        except OSError:
            pass
        return
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    exe = w if os.path.isfile(w) else exe
    script = os.path.abspath(__file__)
    line = 'CreateObject("WScript.Shell").Run """' + exe + '"" ""' + script + '""", 0, False'
    with open(p, "w", encoding="utf-16") as f:
        f.write(line)


# ------------------------------------------------------------------ 主程式（tkinter + pystray）
def to_bgra(img):
    """RGBA → 預乘 alpha 的 BGRA bytes（UpdateLayeredWindow 用）。"""
    from PIL import ImageChops
    img = img.convert("RGBA")
    r, g, b, a = img.split()
    pm = Image.merge("RGBA", (ImageChops.multiply(b, a), ImageChops.multiply(g, a), ImageChops.multiply(r, a), a))
    return img.size[0], img.size[1], pm.tobytes()


def win_blit(win, w, h, raw):
    ctypes, wt, u, g = _win_api()

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                    ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                    ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", wt.LONG), ("cy", wt.LONG)]

    class POINT(ctypes.Structure):
        _fields_ = [("x", wt.LONG), ("y", wt.LONG)]

    class BLEND(ctypes.Structure):
        _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]

    hwnd = win_hwnd(win)
    screen = u.GetDC(None)
    mem = g.CreateCompatibleDC(screen)
    bih = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    bmp = g.CreateDIBSection(screen, ctypes.byref(bih), 0, ctypes.byref(bits), None, 0)
    ok = False
    if bmp and bits:
        ctypes.memmove(bits, raw, len(raw))
        old = g.SelectObject(mem, bmp)
        ok = bool(u.UpdateLayeredWindow(hwnd, screen, None, ctypes.byref(SIZE(w, h)), mem, ctypes.byref(POINT(0, 0)),
                                        0, ctypes.byref(BLEND(0, 0, 255, 1)), 2))
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
    g.DeleteDC(mem)
    u.ReleaseDC(None, screen)
    return ok


def work_area(root):
    """可用桌面範圍（扣掉工作列）。"""
    if IS_WIN:
        try:
            import ctypes
            from ctypes import wintypes as wt
            r = wt.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 48


def main():
    try:
        lock = socket.socket()
        lock.bind(("127.0.0.1", LOCK_PORT))  # 只允許執行一個
    except OSError:
        print("已經在執行中")
        return
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
    import tkinter as tk
    from PIL import ImageTk

    st = load_settings()
    st.setdefault("style", "pet")
    root = tk.Tk()
    root.title("Claude 用量")
    root.overrideredirect(True)
    scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
    label = tk.Label(root, bd=0, highlightthickness=0, cursor="hand2", bg="#202124")
    label.pack(fill="both", expand=True)
    # 資訊卡／提醒對話框視窗
    card = tk.Toplevel(root)
    card.overrideredirect(True)
    card.attributes("-topmost", True)
    card_label = tk.Label(card, bd=0, highlightthickness=0, bg="#202124")
    card_label.pack(fill="both", expand=True)
    card.withdraw()

    S = {"data": None, "err": None, "photo": None, "cphoto": None, "visible": st.get("visible", True), "icon": None,
         "drag": None, "layered": {}, "frame": 0, "mood": ("nodata", None), "cache": {}, "card": None,
         "card_until": 0, "hover": False, "hide_job": None, "show_job": None, "queue": []}

    def style():
        return st.get("style", "pet")

    def pet_px():
        return int(st.get("pet_size", 128) * scale)

    def size():
        if style() == "pet":
            return pet_px(), pet_px()
        lw, lh = (CW, CH) if style() == "clean" else (W, H)
        return int(lw * scale), int(lh * scale)

    def layered(win, on):
        if not IS_WIN:
            return False
        key = str(win)
        if S["layered"].get(key) != on:
            try:
                win_set_layered(win, on)
                S["layered"][key] = on
            except Exception:
                S["layered"][key] = False
        return S["layered"].get(key, False)

    def place():
        pw, ph = size()
        l, t, r, b = work_area(root)
        m = int(8 * scale)
        if style() == "pet" and st.get("anchor", "br") != "free":
            a = st.get("anchor", "br")
            x = l + m if "l" in a else r - pw - m
            y = t + m if "t" in a else b - ph - m
        elif style() == "pet":
            x, y = st.get("pet_x", r - pw - m), st.get("pet_y", b - ph - m)
        else:
            x, y = st.get("x", r - pw - int(24 * scale)), st.get("y", t + int(60 * scale))
        x, y = max(l, min(r - pw, x)), max(t, min(b - ph, y))
        root.geometry(f"{pw}x{ph}+{x}+{y}")

    def apply_style():
        place()
        root.update_idletasks()
        layered(root, style() in ("pet", "clean"))
        S["cache"].clear()
        if IS_WIN and style() == "glass":
            try:
                import ctypes
                pref = ctypes.c_int(2)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(win_hwnd(root), 33, ctypes.byref(pref), ctypes.sizeof(pref))
            except Exception:
                pass

    def show_image(win, lab, img, key):
        """有分層視窗就逐像素透明；否則鋪深灰底（非 Windows 測試用）。"""
        if S["layered"].get(str(win)):
            try:
                if win_blit(win, *to_bgra(img)):
                    return
            except Exception:
                pass
            layered(win, False)
        bg = Image.new("RGBA", img.size, (32, 33, 36, 255))
        bg.alpha_composite(img)
        ph = ImageTk.PhotoImage(bg)
        S[key] = ph
        lab.configure(image=ph)

    def notify(msg):
        S["queue"].append(msg)
        if st.get("notify", True) and S["icon"]:
            try:
                S["icon"].notify(msg, "Claude 用量提醒")
            except Exception:
                pass

    def reload():
        data, path, err = load_data()
        S["data"], S["err"] = data, err
        now = datetime.now(timezone.utc)
        mood = mood_of(data, now)
        if mood != S["mood"]:
            S["mood"] = mood
            S["cache"].clear()
        if S["icon"]:
            try:
                S["icon"].icon = render_tray(data, now)
                S["icon"].title = tooltip(data, now, err)
            except Exception:
                pass
        msgs = check_alerts(data, now, st)
        save_settings(st)
        for m in msgs:
            notify(m)

    # ---- 繪製 ----
    def draw_main():
        if not S["visible"]:
            return
        now = datetime.now(timezone.utc)
        if style() == "pet":
            px = pet_px()
            key = (S["mood"][0], S["frame"], px)
            if key not in S["cache"]:
                img = render_pet(S["mood"][0], S["frame"], px)
                S["cache"][key] = to_bgra(img) if S["layered"].get(str(root)) else img
            item = S["cache"][key]
            if isinstance(item, tuple):
                try:
                    if win_blit(root, *item):
                        return
                except Exception:
                    pass
                layered(root, False)
                S["cache"].clear()
                return
            show_image(root, label, item, "photo")
        elif style() == "clean":
            show_image(root, label, render_clean(S["data"], now, scale, st.get("text", "light"), S["err"]), "photo")
        else:
            img = render_panel(S["data"], now, scale, st.get("theme", "dark"), S["err"])
            S["photo"] = ImageTk.PhotoImage(img)
            label.configure(image=S["photo"])

    def place_card(cw, ch):
        l, t, r, b = work_area(root)
        rx, ry = root.winfo_x(), root.winfo_y()
        pw, ph = size()
        x = rx + pw // 2 - cw // 2
        y = ry - ch + int(6 * scale)
        if y < t:
            y = ry + ph
        x = max(l, min(r - cw, x))
        card.geometry(f"{cw}x{ch}+{x}+{y}")

    def draw_card():
        now = datetime.now(timezone.utc)
        msg = S["card"] if S["card"] not in (None, "info") else None  # "info" = 用量資訊卡，其餘字串 = 提醒訊息
        img = render_card(S["data"], now, scale, S["err"], message=msg, dark=st.get("card_dark", True))
        card.deiconify()
        place_card(*img.size)
        card.update_idletasks()
        layered(card, True)
        show_image(card, card_label, img, "cphoto")

    def open_card(kind, seconds=0):
        S["card"] = kind
        S["card_until"] = time.time() + seconds if seconds else 0
        draw_card()

    def close_card():
        S["card"] = None
        card.withdraw()

    # ---- 計時器 ----
    def anim():
        if style() == "pet" and S["visible"]:
            S["frame"] = (S["frame"] + 1) % PET_LOOP
            draw_main()
        root.after(int(1000 / PET_FPS), anim)

    def tick():
        if style() != "pet":
            draw_main()
        if S["card"] is not None:
            if S["card_until"] and time.time() > S["card_until"] and not S["hover"]:
                close_card()
            else:
                draw_card()
        if S["card"] is None and S["queue"] and S["visible"] and style() == "pet":
            open_card(S["queue"].pop(0), 8)
        root.after(1000, tick)

    def poll():
        reload()
        root.after(30000, poll)

    # ---- 操作 ----
    def show(v=None):
        S["visible"] = (not S["visible"]) if v is None else v
        st["visible"] = S["visible"]
        save_settings(st)
        if S["visible"]:
            root.deiconify()
            apply_style()
            draw_main()
        else:
            root.withdraw()
            close_card()

    def set_opt(key, value):
        st[key] = value
        save_settings(st)
        apply_style()
        draw_main()

    def toggle(key, default=True):
        set_opt(key, not st.get(key, default))
        if key == "topmost":
            root.attributes("-topmost", st["topmost"])

    def quit_app():
        if S["icon"]:
            try:
                S["icon"].stop()
            except Exception:
                pass
        root.destroy()

    def press(e):
        S["drag"] = (e.x_root, e.y_root, root.winfo_x(), root.winfo_y(), False)

    def motion(e):
        if not S["drag"]:
            return
        sx, sy, wx, wy, _ = S["drag"]
        dx, dy = e.x_root - sx, e.y_root - sy
        if abs(dx) + abs(dy) > 3:
            S["drag"] = (sx, sy, wx, wy, True)
            root.geometry(f"+{wx + dx}+{wy + dy}")
            if S["card"] is not None:
                close_card()

    def release(e):
        if S["drag"] and S["drag"][4]:
            sx, sy, wx, wy, _ = S["drag"]
            nx, ny = wx + e.x_root - sx, wy + e.y_root - sy
            root.geometry(f"+{nx}+{ny}")
            if style() == "pet":
                st["anchor"], st["pet_x"], st["pet_y"] = "free", nx, ny
            else:
                st["x"], st["y"] = nx, ny
            save_settings(st)
        elif style() == "pet":
            open_card("info", 6)
        elif style() == "glass" and e.x > size()[0] - 30 * scale and e.y < 32 * scale:
            show(False)
        S["drag"] = None

    def enter(e):
        S["hover"] = True
        if style() != "pet":
            return
        if S["hide_job"]:
            root.after_cancel(S["hide_job"]); S["hide_job"] = None
        if S["card"] is None:
            S["show_job"] = root.after(250, lambda: S["hover"] and open_card("info"))

    def leave(e):
        S["hover"] = False
        if S["show_job"]:
            root.after_cancel(S["show_job"]); S["show_job"] = None
        if S["card"] == "info" and not S["card_until"]:
            S["hide_job"] = root.after(300, close_card)

    OPTS = {
        "style": [("pet", "桌面寵物"), ("clean", "透明圓環"), ("glass", "玻璃卡片")],
        "anchor": [("br", "右下角"), ("bl", "左下角"), ("tr", "右上角"), ("tl", "左上角"), ("free", "自由移動（拖曳）")],
        "pet_size": [(96, "小"), (128, "中"), (160, "大")],
        "remind_min": [(0, "關閉"), (30, "每 30 分鐘"), (60, "每 1 小時"), (120, "每 2 小時")],
    }
    DEFAULT = {"style": "pet", "anchor": "br", "pet_size": 128, "remind_min": 60}

    def popup(e):
        m = tk.Menu(root, tearoff=0)
        m.add_command(label="立即重新整理", command=lambda: (reload(), draw_main()))
        m.add_command(label="現在提醒我剩餘量", command=lambda: notify(summary_message(S["data"], datetime.now(timezone.utc))))
        m.add_command(label="開啟 claude.ai 用量頁面", command=lambda: webbrowser.open(TAP_URL))
        m.add_separator()
        for key, title in (("style", "樣式"), ("anchor", "寵物位置"), ("pet_size", "寵物大小"), ("remind_min", "定時提醒")):
            sub = tk.Menu(m, tearoff=0)
            for val, name in OPTS[key]:
                mark = "● " if st.get(key, DEFAULT[key]) == val else "　 "
                sub.add_command(label=mark + name, command=lambda k=key, v=val: set_opt(k, v))
            m.add_cascade(label=title, menu=sub)
        sub = tk.Menu(m, tearoff=0)
        for k, name, dflt in (("threshold_alerts", "用量到 50/75/90/100% 時提醒", True), ("notify", "同時發 Windows 通知", True),
                              ("topmost", "視窗置頂", True), ("card_dark", "資訊卡深色", True)):
            sub.add_command(label=("✓ " if st.get(k, dflt) else "　 ") + name, command=lambda k=k, d=dflt: toggle(k, d))
        if style() == "clean":
            sub.add_command(label=("✓ " if st.get("text", "light") == "light" else "　 ") + "透明圓環用白字",
                            command=lambda: set_opt("text", "dark" if st.get("text", "light") == "light" else "light"))
        if style() == "glass":
            sub.add_command(label=("✓ " if st.get("theme", "dark") == "dark" else "　 ") + "玻璃卡片深色",
                            command=lambda: set_opt("theme", "light" if st.get("theme", "dark") == "dark" else "dark"))
        if IS_WIN:
            sub.add_command(label=("✓ " if autostart_enabled() else "　 ") + "開機自動啟動", command=lambda: set_autostart(not autostart_enabled()))
        m.add_cascade(label="設定", menu=sub)
        m.add_separator()
        m.add_command(label="收起", command=lambda: show(False))
        m.add_command(label="結束", command=quit_app)
        m.tk_popup(e.x_root, e.y_root)

    label.bind("<ButtonPress-1>", press)
    label.bind("<B1-Motion>", motion)
    label.bind("<ButtonRelease-1>", release)
    label.bind("<Double-Button-1>", lambda e: webbrowser.open(TAP_URL))
    label.bind("<Button-3>", popup)
    label.bind("<Enter>", enter)
    label.bind("<Leave>", leave)
    card_label.bind("<Enter>", lambda e: (S.__setitem__("hover", True), S["hide_job"] and root.after_cancel(S["hide_job"])))
    card_label.bind("<Leave>", leave)
    card_label.bind("<Button-1>", lambda e: close_card())

    # 系統匣
    try:
        import pystray

        def item(text, fn, **kw):
            return pystray.MenuItem(text, lambda: root.after(0, fn), **kw)

        def radio(key, val, name):
            return item(name, lambda: set_opt(key, val), checked=lambda i: st.get(key, DEFAULT[key]) == val, radio=True)

        def sub(key):
            return pystray.Menu(*[radio(key, v, n) for v, n in OPTS[key]])

        tray_menu = pystray.Menu(
            item("顯示／收起", show, default=True),
            item("現在提醒我剩餘量", lambda: notify(summary_message(S["data"], datetime.now(timezone.utc)))),
            item("立即重新整理", lambda: (reload(), draw_main())),
            pystray.MenuItem("開啟 claude.ai 用量頁面", lambda: webbrowser.open(TAP_URL)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("樣式", sub("style")),
            pystray.MenuItem("寵物位置", sub("anchor")),
            pystray.MenuItem("寵物大小", sub("pet_size")),
            pystray.MenuItem("定時提醒", sub("remind_min")),
            item("用量門檻提醒", lambda: toggle("threshold_alerts"), checked=lambda i: st.get("threshold_alerts", True)),
            item("Windows 通知", lambda: toggle("notify"), checked=lambda i: st.get("notify", True)),
            item("視窗置頂", lambda: toggle("topmost"), checked=lambda i: st.get("topmost", True)),
            pystray.MenuItem("開機自動啟動", lambda: set_autostart(not autostart_enabled()),
                             checked=lambda i: autostart_enabled(), visible=IS_WIN),
            pystray.Menu.SEPARATOR,
            item("結束", quit_app),
        )
        icon = pystray.Icon("claude-usage", render_tray(None, datetime.now(timezone.utc)), "Claude 用量", tray_menu)
        S["icon"] = icon
        icon.run_detached()
    except Exception:
        S["visible"] = True  # 沒有系統匣就一定要顯示

    root.attributes("-topmost", bool(st.get("topmost", True)))
    reload()
    if S["visible"]:
        root.update_idletasks()
        apply_style()
        draw_main()
    else:
        root.withdraw()
    root.after(int(1000 / PET_FPS), anim)
    root.after(1000, tick)
    root.after(30000, poll)
    root.mainloop()


if __name__ == "__main__":
    if "--render" in sys.argv:  # 測試用：輸出預覽圖
        out = sys.argv[sys.argv.index("--render") + 1]
        data, _, err = load_data()
        now = datetime.now(timezone.utc)
        for th in ("dark", "light"):
            render_panel(data, now, 2.0, th, err).save(out.replace(".png", f"-{th}.png"))
            render_clean(data, now, 2.0, th, err).save(out.replace(".png", f"-clean-{th}.png"))
        render_pet(mood_of(data, now)[0], 10, 256).save(out.replace(".png", "-pet.png"))
        render_card(data, now, 2.0, err).save(out.replace(".png", "-card.png"))
        render_tray(data, now, 64).save(out.replace(".png", "-tray.png"))
        print(tooltip(data, now, err))
    else:
        try:
            main()
        except Exception:  # pythonw 沒有主控台，錯誤寫進記錄檔
            import traceback
            os.makedirs(APP_DIR, exist_ok=True)
            with open(os.path.join(APP_DIR, "desktop-error.log"), "a", encoding="utf-8") as f:
                f.write(f"{datetime.now().isoformat()}\n{traceback.format_exc()}\n")
            raise
