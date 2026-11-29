#!/usr/bin/env python3
"""Claude 用量・電腦桌面版（Windows 為主，也可在 macOS / Linux 執行）

- 系統匣圖示：圓環＋5 小時額度百分比，滑鼠移上去看詳細，左鍵開關小視窗，右鍵選單
- 桌面小視窗：iOS 玻璃風，可拖曳、置頂、深淺色，重置倒數每秒更新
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

VERSION = "1.1.0"
HOME = os.path.expanduser("~")
APP_DIR = os.path.join(HOME, ".claude", "token-usage")
SETTINGS_FILE = os.path.join(APP_DIR, "desktop-settings.json")
TAP_URL = "https://claude.ai/settings/usage"
IS_WIN = sys.platform.startswith("win")
LOCK_PORT = 47823
W, H = 340, 168  # 邏輯尺寸（會依螢幕 DPI 放大）

# ------------------------------------------------------------------ 資料
def data_candidates():
    c = [os.path.join(APP_DIR, "claude-usage.json")]
    for base in (os.path.join(HOME, "iCloudDrive"), os.path.join(HOME, "iCloud Drive")):
        for name in ("iCloud~dk~simonbs~Scriptable", "Scriptable"):
            c.append(os.path.join(base, name, "claude-usage.json"))
    c.append(os.path.join(HOME, "Library", "Mobile Documents", "iCloud~dk~simonbs~Scriptable", "Documents", "claude-usage.json"))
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


def win_update_layered(root, img):
    """把 RGBA 圖片直接貼成視窗內容（預乘 alpha）。成功回傳 True。"""
    ctypes, wt, u, g = _win_api()
    from PIL import ImageChops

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

    img = img.convert("RGBA")
    r, gch, b, a = img.split()
    pm = Image.merge("RGBA", (ImageChops.multiply(b, a), ImageChops.multiply(gch, a), ImageChops.multiply(r, a), a))
    raw = pm.tobytes()
    w, h = img.size
    hwnd = win_hwnd(root)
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
                                        0, ctypes.byref(BLEND(0, 0, 255, 1)), 2))  # AC_SRC_ALPHA, ULW_ALPHA
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
    g.DeleteDC(mem)
    u.ReleaseDC(None, screen)
    return ok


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
    root = tk.Tk()
    root.title("Claude 用量")
    root.overrideredirect(True)
    scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    label = tk.Label(root, bd=0, highlightthickness=0, cursor="hand2", bg="#202124")
    label.pack(fill="both", expand=True)
    state = {"data": None, "err": None, "photo": None, "visible": st.get("visible", True), "icon": None,
             "drag": None, "layered": False, "size": None}

    def style():
        return st.get("style", "clean")  # clean = 透明；glass = 玻璃卡片

    def size():
        lw, lh = (CW, CH) if style() == "clean" else (W, H)
        return int(lw * scale), int(lh * scale)

    def place(first=False):
        pw, ph = size()
        x = st.get("x", sw - pw - int(24 * scale))
        y = st.get("y", int(60 * scale))
        x, y = max(0, min(sw - pw, x)), max(0, min(sh - ph, y))
        root.geometry(f"{pw}x{ph}+{x}+{y}")
        state["size"] = (pw, ph)

    def apply_style():
        place()
        root.update_idletasks()
        want = IS_WIN and style() == "clean"
        if want != state["layered"] and IS_WIN:
            try:
                win_set_layered(root, want)
                state["layered"] = want
            except Exception:
                state["layered"] = False
        if IS_WIN and style() == "glass":
            try:  # Windows 11 圓角
                import ctypes
                pref = ctypes.c_int(2)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(win_hwnd(root), 33, ctypes.byref(pref), ctypes.sizeof(pref))
            except Exception:
                pass

    place(True)
    root.attributes("-topmost", bool(st.get("topmost", True)))

    def reload():
        data, path, err = load_data()
        state["data"], state["err"] = data, err
        if state["icon"]:
            now = datetime.now(timezone.utc)
            try:
                state["icon"].icon = render_tray(data, now)
                state["icon"].title = tooltip(data, now, err)
            except Exception:
                pass

    def redraw():
        if not state["visible"]:
            return
        now = datetime.now(timezone.utc)
        if style() == "clean":
            img = render_clean(state["data"], now, scale, st.get("text", "light"), state["err"])
            if state["layered"]:
                try:
                    if win_update_layered(root, img):
                        return
                except Exception:
                    pass
                state["layered"] = False
                try:
                    win_set_layered(root, False)
                except Exception:
                    pass
            # 非 Windows 或分層視窗失敗：鋪在深灰底上顯示
            bg = Image.new("RGBA", img.size, (32, 33, 36, 255))
            bg.alpha_composite(img)
            img = bg
        else:
            img = render_panel(state["data"], now, scale, st.get("theme", "dark"), state["err"])
        state["photo"] = ImageTk.PhotoImage(img)
        label.configure(image=state["photo"])

    def tick():
        redraw()
        root.after(1000, tick)

    def poll():
        reload()
        root.after(30000, poll)

    def show(v=None):
        state["visible"] = (not state["visible"]) if v is None else v
        st["visible"] = state["visible"]
        save_settings(st)
        if state["visible"]:
            root.deiconify()
            apply_style()
            redraw()
        else:
            root.withdraw()

    def toggle_topmost():
        st["topmost"] = not st.get("topmost", True)
        root.attributes("-topmost", st["topmost"])
        save_settings(st)

    def set_opt(key, value):
        st[key] = value
        save_settings(st)
        apply_style()
        redraw()

    def quit_app():
        if state["icon"]:
            try:
                state["icon"].stop()
            except Exception:
                pass
        root.destroy()

    # 拖曳；玻璃版右上「–」收起；雙擊開啟 claude.ai
    def press(e):
        state["drag"] = (e.x_root, e.y_root, root.winfo_x(), root.winfo_y(), False)

    def motion(e):
        if not state["drag"]:
            return
        sx, sy, wx, wy, _ = state["drag"]
        dx, dy = e.x_root - sx, e.y_root - sy
        if abs(dx) + abs(dy) > 3:
            state["drag"] = (sx, sy, wx, wy, True)
            root.geometry(f"+{wx + dx}+{wy + dy}")

    def release(e):
        if state["drag"] and state["drag"][4]:
            sx, sy, wx, wy, _ = state["drag"]
            st["x"], st["y"] = wx + e.x_root - sx, wy + e.y_root - sy
            root.geometry(f"+{st['x']}+{st['y']}")
            save_settings(st)
        elif style() == "glass" and e.x > state["size"][0] - 30 * scale and e.y < 32 * scale:
            show(False)
        state["drag"] = None

    menu = tk.Menu(root, tearoff=0)
    menu.add_command(label="立即重新整理", command=lambda: (reload(), redraw()))
    menu.add_command(label="開啟 claude.ai 用量頁面", command=lambda: webbrowser.open(TAP_URL))
    menu.add_separator()
    menu.add_command(label="樣式：透明（無底色）", command=lambda: set_opt("style", "clean"))
    menu.add_command(label="樣式：玻璃卡片", command=lambda: set_opt("style", "glass"))
    menu.add_command(label="透明版：白字（深色桌布）", command=lambda: set_opt("text", "light"))
    menu.add_command(label="透明版：黑字（淺色桌布）", command=lambda: set_opt("text", "dark"))
    menu.add_command(label="玻璃版：深色", command=lambda: set_opt("theme", "dark"))
    menu.add_command(label="玻璃版：淺色", command=lambda: set_opt("theme", "light"))
    menu.add_separator()
    menu.add_command(label="切換置頂", command=toggle_topmost)
    if IS_WIN:
        menu.add_command(label="切換開機自動啟動", command=lambda: set_autostart(not autostart_enabled()))
    menu.add_command(label="收起視窗", command=lambda: show(False))
    menu.add_command(label="結束", command=quit_app)

    label.bind("<ButtonPress-1>", press)
    label.bind("<B1-Motion>", motion)
    label.bind("<ButtonRelease-1>", release)
    label.bind("<Double-Button-1>", lambda e: webbrowser.open(TAP_URL))
    label.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))

    # 系統匣（需要 pystray；沒有就只用小視窗）
    try:
        import pystray

        def item(text, fn, **kw):
            return pystray.MenuItem(text, lambda: root.after(0, fn), **kw)

        tray_menu = pystray.Menu(
            item("顯示／收起小視窗", show, default=True),
            item("立即重新整理", lambda: (reload(), redraw())),
            pystray.MenuItem("開啟 claude.ai 用量頁面", lambda: webbrowser.open(TAP_URL)),
            pystray.Menu.SEPARATOR,
            item("樣式：透明（無底色）", lambda: set_opt("style", "clean"), checked=lambda i: style() == "clean", radio=True),
            item("樣式：玻璃卡片", lambda: set_opt("style", "glass"), checked=lambda i: style() == "glass", radio=True),
            item("白字（深色桌布）", lambda: set_opt("text", "light"), checked=lambda i: st.get("text", "light") == "light",
                 visible=lambda i: style() == "clean"),
            item("黑字（淺色桌布）", lambda: set_opt("text", "dark"), checked=lambda i: st.get("text", "light") == "dark",
                 visible=lambda i: style() == "clean"),
            item("深色外觀", lambda: set_opt("theme", "dark"), checked=lambda i: st.get("theme", "dark") == "dark",
                 visible=lambda i: style() == "glass"),
            item("淺色外觀", lambda: set_opt("theme", "light"), checked=lambda i: st.get("theme", "dark") == "light",
                 visible=lambda i: style() == "glass"),
            pystray.Menu.SEPARATOR,
            item("視窗置頂", toggle_topmost, checked=lambda i: st.get("topmost", True)),
            pystray.MenuItem("開機自動啟動", lambda: set_autostart(not autostart_enabled()),
                             checked=lambda i: autostart_enabled(), visible=IS_WIN),
            pystray.Menu.SEPARATOR,
            item("結束", quit_app),
        )
        icon = pystray.Icon("claude-usage", render_tray(None, datetime.now(timezone.utc)), "Claude 用量", tray_menu)
        state["icon"] = icon
        icon.run_detached()
    except Exception:
        state["visible"] = True  # 沒有系統匣就一定要顯示視窗

    reload()
    if state["visible"]:
        root.update_idletasks()
        apply_style()
        redraw()
    else:
        root.withdraw()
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
