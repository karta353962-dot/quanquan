"""
desktop_pets.py — 雙人桌面寵物：QQ（棕色毛衣）& 哆哆（深藍唐裝）

特色
  * 無邊框、背景完全透明、永遠置頂，覆蓋整個螢幕的可用區域（不含工作列）
  * 滑鼠點擊穿透：只有點到狗狗本體才會被攔截，其他地方照常點桌面圖示
  * 兩隻狗各自散步 / 跑步 / 發呆 / 坐下 / 打盹 / 打滾，偶爾會跑去黏在一起
  * 左鍵按住可抓起來拖曳（懸空掙扎），放開會掉下來（可以「丟」出去）
  * 右鍵選單：餵食（掉出狗碗）、摸摸頭（冒愛心）、全部去睡覺、退出程式
  * 系統匣圖示：叫醒大家、把狗狗叫回來、開機自動啟動、退出
  * 圖片：sprites/<lefty|righty>/<動作>_<編號>.png；找不到圖片時自動用 QPainter 畫

執行
  pip install PySide6
  python desktop_pets.py               # 有 sprites 資料夾就用圖片，沒有就用內建畫的狗
  python desktop_pets.py --drawn       # 強制使用 QPainter 內建畫的狗
  python desktop_pets.py --scale 1.3   # 狗狗放大 1.3 倍
  python desktop_pets.py --autostart on|off   # 設定 / 取消開機自動啟動

Claude 用量整合（claude_pets_usage.py + claude_usage_desktop.py 放在同一個資料夾）
  * 狗狗的行為跟著 Claude 用量變化，滑鼠停在狗狗身上顯示用量資訊卡
  * 定時提醒剩餘量、用量跨過門檻與額度恢復時提醒（對話泡泡＋Windows 通知）
"""
from __future__ import annotations

import argparse
import math
import os
import random
import re
import sys
import time
from collections import deque

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSettings, Qt, QTimer, QElapsedTimer
from PySide6.QtGui import (QAction, QColor, QCursor, QFont, QFontMetricsF, QIcon, QPainter,
                           QPainterPath, QPen, QPixmap, QRegion)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

# ═══════════════════════════════════════════════════════════════════════════
# 設定區（想調整手感改這裡就好）
# ═══════════════════════════════════════════════════════════════════════════
if getattr(sys, "frozen", False):           # 用 PyInstaller 打包成 exe 時
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SPRITE_DIR = os.path.join(BASE_DIR, "sprites")

# Claude 用量整合：claude_pets_usage.py 放在同一個資料夾就會自動啟用；沒有或載入失敗就照原本執行
try:
    sys.path.insert(0, BASE_DIR)
    from claude_pets_usage import UsageLink
except Exception as _usage_err:  # noqa: F841
    UsageLink = None

FPS = 30                 # 畫面更新率（30 已經很順，省電）
SPRITE_SCALE = 0.62      # 圖片縮放（你那張精靈圖每格約 140px 高 → 約 87px）
DRAWN_SCALE = 0.95       # 內建畫的狗縮放
WALK_SPEED = 55          # px/秒
RUN_SPEED = 160
GRAVITY = 2400           # 放開後掉落的重力
FLOOR_PAD = 2            # 狗腳離工作列上緣的距離
ON_TOP_DEFAULT = False   # False = 只在桌面上（被網頁/其他視窗蓋住）；True = 永遠在最上層
DROP_MODE = "fall"       # "fall" = 放開會掉回工作列上；"stay" = 放在哪就待在哪（之後會自己跳下來）
ICON_PLAY = True         # 會去咬 / 坐在 / 掛在桌面圖示上（只支援 Windows）
SNUGGLE_GAP = 0.55       # 黏在一起時的距離（以狗寬度為單位）

# 每個動作的動畫速度（張/秒）
ANIM_FPS = {"chew": 6, "idle": 1.6, "walk": 7, "run": 10, "sleep": 0.8, "roll": 3, "eat": 3,
            "happy": 3, "pet": 3, "drag": 8}

# 狀態 → 要播放的圖片動作
STATE_ANIM = {"idle": "idle", "sit": "idle", "walk": "walk", "run": "run", "sleep": "sleep",
              "roll": "roll", "eat": "eat", "happy": "happy", "pet": "pet", "drag": "drag",
              "fall": "drag", "snuggle": "idle", "waitfood": "idle",
              "jump": "run", "hang": "drag", "chew": "chew", "tailchase": "run", "chase": "run",
              "perch": "idle"}

# 某隻狗缺某個動作的圖片時，依序改用哪個動作
ANIM_FALLBACK = {"walk": ["run"], "run": ["walk"], "sleep": ["roll", "idle"], "roll": ["sleep", "idle"],
                 "eat": ["happy", "idle"], "happy": ["pet", "idle"], "pet": ["happy", "idle"],
                 "drag": ["idle"], "chew": ["happy", "idle"]}

# 內建畫狗的配色
STYLES = {
    "lefty": dict(kind="sweater", fur="#EECDA3", fur_dark="#D6A877", muzzle="#F8E6CC",
                  outline="#6E4528", cloth="#8C7457", cloth_dark="#5A4731",
                  collar="#F1DCA4", collar_dark="#CDB070"),
    "righty": dict(kind="tang", fur="#D19A6B", fur_dark="#B07848", muzzle="#EBC49D",
                   outline="#55311B", cloth="#1F2C5C", cloth_dark="#141D42", gold="#D8B04C"),
}
NAMES = {"lefty": "QQ", "righty": "哆哆"}     # lefty = 穿毛衣、righty = 穿唐裝；想對調就交換這兩個名字

# ═══════════════════════════════════════════════════════════════════════════
# 小工具
# ═══════════════════════════════════════════════════════════════════════════
def C(hexstr: str, a: int = 255) -> QColor:
    c = QColor(hexstr)
    c.setAlpha(a)
    return c


def solid(path: QPainterPath) -> QPainterPath:
    """把重疊的形狀合併成一整塊（Winding 規則，重疊處不會被挖空）"""
    path.setFillRule(Qt.FillRule.WindingFill)
    return path.simplified()


def fluff(cx, cy, rx, ry, bumps=10, k=0.32) -> QPainterPath:
    """毛茸茸的貴賓狗捲毛形狀：橢圓 + 外圍一圈小圓"""
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), rx, ry)
    r = min(rx, ry) * k
    for i in range(bumps):
        a = 2 * math.pi * i / bumps + 0.3
        path.addEllipse(QPointF(cx + math.cos(a) * rx * 0.9, cy + math.sin(a) * ry * 0.9), r, r)
    return solid(path)


def heart_path(cx, cy, s) -> QPainterPath:
    p = QPainterPath()
    p.moveTo(cx, cy + s * 0.75)
    p.cubicTo(cx - s * 1.25, cy - s * 0.05, cx - s * 0.6, cy - s * 1.05, cx, cy - s * 0.4)
    p.cubicTo(cx + s * 0.6, cy - s * 1.05, cx + s * 1.25, cy - s * 0.05, cx, cy + s * 0.75)
    return p


# ═══════════════════════════════════════════════════════════════════════════
# 內建 QPainter 畫狗（朝右畫，往左走時外面會水平翻轉）
# 座標原點 = 腳底中心，y 往上是負的
# ═══════════════════════════════════════════════════════════════════════════
DRAWN_BOUNDS = {
    "upright": QRectF(-52, -100, 112, 100),
    "sit": QRectF(-46, -96, 90, 96),
    "sleep": QRectF(-46, -50, 104, 50),
    "roll": QRectF(-48, -64, 106, 64),
}
DRAWN_HEAD = {"upright": (25, -62), "sit": (14, -66), "sleep": (30, -21), "roll": (32, -18)}


def pose_family(pose: str) -> str:
    if pose in ("sit", "snuggle"):
        return "sit"
    if pose in ("sleep", "roll"):
        return pose
    return "upright"


def draw_dog(p: QPainter, st: dict, pose: str, t: float):
    ol = QPen(C(st["outline"]), 2.2)
    ol.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    ol.setCapStyle(Qt.PenCapStyle.RoundCap)
    fam = pose_family(pose)
    if fam == "sleep":
        _draw_sleep(p, st, ol, t)
    elif fam == "roll":
        _draw_roll(p, st, ol, t)
    elif fam == "sit":
        _draw_sit(p, st, ol, t, happy=(pose == "snuggle"))
    else:
        _draw_upright(p, st, ol, pose, t)


def _blink(t):
    return "closed" if (t % 4.1) < 0.13 else "open"


def _draw_upright(p, st, ol, pose, t):
    bob, swing, hdx, hdy = 0.0, [0.0] * 4, 0.0, 0.0
    wag, eyes, mouth = math.sin(t * 5) * 0.35, _blink(t), "smile"
    if pose == "walk":
        ph = t * 9
        bob = -abs(math.sin(ph)) * 2
        a = math.sin(ph) * 22
        swing = [a, -a, -a, a]
    elif pose == "run":
        ph = t * 15
        bob = -abs(math.sin(ph)) * 6
        f, b = math.sin(ph) * 38, math.sin(ph + math.pi) * 38
        swing = [b * 0.85, f * 0.85, b, f]
        wag = math.sin(t * 14) * 0.5
    elif pose == "dangle":
        ph = t * 17
        swing = [math.sin(ph + i * 1.7) * 26 for i in range(4)]
        eyes, mouth, wag = "worried", "o", math.sin(t * 20) * 0.6
    elif pose == "eat":
        hdx, hdy, eyes, mouth = 9, 22, "closed", "chew"
        wag = math.sin(t * 12) * 0.6
    elif pose == "happy":
        bob = -abs(math.sin(t * 9)) * 7
        eyes, mouth, wag = "happy", "tongue", math.sin(t * 18) * 0.7

    by = -34 + bob
    hips = [(-13, -18 + bob), (21, -18 + bob), (-21, -17 + bob), (13, -17 + bob)]
    _tail(p, st, ol, -25, by - 9, wag)
    for i in (0, 1):
        _leg(p, st, ol, *hips[i], swing[i], 14, dark=True)
    body = fluff(0, by, 29, 19, bumps=12, k=0.3)
    p.setPen(ol)
    p.setBrush(C(st["fur"]))
    p.drawPath(body)
    _clothes(p, st, ol, body, QRectF(-15, by - 30, 60, 60))
    for i in (2, 3):
        _leg(p, st, ol, *hips[i], swing[i], 14, dark=False)
    _collar(p, st, ol, 17, by - 13)
    _head(p, st, ol, 25 + hdx, by - 28 + hdy, eyes, mouth, t)


def _draw_sit(p, st, ol, t, happy=False):
    br = math.sin(t * 2.5) * 0.6
    eyes = "happy" if happy and (t % 3) < 1.6 else _blink(t)
    _tail(p, st, ol, -18, -10, math.sin(t * 4) * 0.4, low=True)
    _leg(p, st, ol, 7, -24, 0, 20, dark=True)
    body = fluff(-2, -30 + br, 22, 21, 12, 0.3).united(fluff(-11, -13, 15, 12, 9, 0.33))
    p.setPen(ol)
    p.setBrush(C(st["fur"]))
    p.drawPath(body)
    _clothes(p, st, ol, body, QRectF(-30, -62, 72, 38))
    p.setPen(ol)
    p.setBrush(C(st["fur"]))
    p.drawPath(fluff(0, -4, 9, 4.5, 6, 0.4))              # 後腳掌
    _leg(p, st, ol, 13, -24, -3, 20, dark=False)
    _collar(p, st, ol, 10, -46 + br)
    _head(p, st, ol, 14, -66 + br, eyes, "tongue" if happy else "smile", t)


def _draw_sleep(p, st, ol, t):
    br = math.sin(t * 2) * 1.2
    _tail(p, st, ol, -28, -10, 0.1, low=True)
    body = fluff(-2, -15, 33, 13 + br * 0.5, 13, 0.28)
    p.setPen(ol)
    p.setBrush(C(st["fur"]))
    p.drawPath(body)
    _clothes(p, st, ol, body, QRectF(-20, -40, 60, 32))
    _collar(p, st, ol, 15, -20)
    _head(p, st, ol, 30, -21 + br * 0.3, "closed", "smile", t)
    p.setPen(ol)
    p.setBrush(C(st["fur"]))
    p.drawPath(fluff(41, -3.5, 8, 4, 6, 0.4))
    p.drawPath(fluff(30, -3, 8, 4, 6, 0.4))


def _draw_roll(p, st, ol, t):
    wig = math.sin(t * 7)
    p.save()
    p.translate(0, -16)
    p.rotate(wig * 6)
    p.translate(0, 16)
    _tail(p, st, ol, -28, -12, wig * 0.5, low=True)
    for i, (lx, base) in enumerate(((-15, 165), (-5, 190), (9, 170), (19, 195))):
        _leg(p, st, ol, lx, -26, base + wig * 15 * (1 if i % 2 else -1), 15, dark=(i % 2 == 1))
    body = fluff(0, -16, 30, 15, 12, 0.3)
    p.setPen(ol)
    p.setBrush(C(st["fur"]))
    p.drawPath(body)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(C(st["muzzle"]))
    p.drawEllipse(QPointF(2, -23), 17, 6)                  # 肚肚
    _clothes(p, st, ol, body, QRectF(-14, -16, 60, 30))
    _head(p, st, ol, 32, -18, "happy", "tongue", t)
    p.restore()


def _leg(p, st, ol, hx, hy, ang, length, dark):
    p.save()
    p.translate(hx, hy)
    p.rotate(ang)
    path = QPainterPath()
    path.addRoundedRect(QRectF(-5, -4, 10, length + 2), 5, 5)
    path.addEllipse(QPointF(0.5, length - 1), 6.5, 5)
    p.setPen(ol)
    p.setBrush(C(st["fur_dark"] if dark else st["fur"]))
    p.drawPath(solid(path))
    p.restore()


def _tail(p, st, ol, bx, by, wag, low=False):
    tx = bx - 10 + wag * 7
    ty = by + (2 if low else -14) - abs(wag) * 2
    for w, col in ((7.5, C(st["outline"])), (4.2, C(st["fur"]))):
        pen = QPen(col, w)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(bx, by), QPointF(tx, ty))
    p.setPen(ol)
    p.setBrush(C(st["fur"]))
    p.drawPath(fluff(tx, ty, 8.5, 8.5, 8, 0.38))


def _clothes(p, st, ol, body, rect):
    rp = QPainterPath()
    rp.addRect(rect)
    cl = body.intersected(rp)
    p.setPen(ol)
    p.setBrush(C(st["cloth"]))
    p.drawPath(cl)
    p.save()
    p.setClipPath(cl)
    l, tp, r, b = int(rect.left()), int(rect.top()), int(rect.right()), int(rect.bottom())
    if st["kind"] == "sweater":                               # 毛衣：V 字針織紋
        p.setPen(QPen(C(st["cloth_dark"]), 1.5))
        for yy in range(tp, b + 6, 5):
            for xx in range(l, r + 6, 6):
                p.drawLine(QPointF(xx, yy), QPointF(xx + 3, yy + 3))
                p.drawLine(QPointF(xx + 3, yy + 3), QPointF(xx + 6, yy))
    else:                                                     # 唐裝：金色團花
        p.setPen(QPen(C(st["gold"]), 0.9))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for row, yy in enumerate(range(tp, b + 10, 9)):
            for xx in range(l + (row % 2) * 6, r + 12, 12):
                p.drawEllipse(QPointF(xx, yy), 1.9, 1.9)
                p.drawPoint(QPointF(xx, yy))
    p.restore()
    if st["kind"] == "tang":                                  # 金色滾邊
        p.setPen(QPen(C(st["gold"]), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(cl)


def _collar(p, st, ol, nx, ny):
    p.save()
    p.translate(nx, ny)
    p.rotate(-15)
    if st["kind"] == "sweater":                               # 高領（米黃色羅紋）
        p.setPen(ol)
        p.setBrush(C(st["collar"]))
        p.drawRoundedRect(QRectF(-8, -11, 17, 22), 7, 7)
        p.setPen(QPen(C(st["collar_dark"]), 1.2))
        for x in (-3.5, 0.5, 4.5):
            p.drawLine(QPointF(x, -7), QPointF(x, 7))
    else:                                                     # 立領 + 盤扣
        p.setPen(ol)
        p.setBrush(C(st["cloth"]))
        p.drawRoundedRect(QRectF(-7, -9, 14, 17), 5, 5)
        p.setPen(QPen(C(st["gold"]), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(-4.5, -6.5, 9, 12), 3, 3)
        for dy in (10, 17):
            p.drawEllipse(QPointF(6, dy), 2.8, 1.6)
            p.drawEllipse(QPointF(11.5, dy), 2.8, 1.6)
            p.setBrush(C(st["gold"]))
            p.drawEllipse(QPointF(8.8, dy), 1.3, 1.3)
            p.setBrush(Qt.BrushStyle.NoBrush)
    p.restore()


def _eye(p, ex, ey, sc, kind, dark):
    if kind in ("open", "worried"):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dark)
        p.drawEllipse(QPointF(ex, ey), 3.2 * sc, 3.8 * sc)
        p.setBrush(QColor(255, 255, 255, 235))
        p.drawEllipse(QPointF(ex - 1.0 * sc, ey - 1.4 * sc), 1.25 * sc, 1.25 * sc)
        return
    pen = QPen(dark, 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath()
    if kind == "closed":
        path.moveTo(ex - 3, ey)
        path.quadTo(ex, ey + 2.6, ex + 3, ey)
    else:  # happy ^ ^
        path.moveTo(ex - 3, ey + 1.2)
        path.quadTo(ex, ey - 3, ex + 3, ey + 1.2)
    p.drawPath(path)


def _head(p, st, ol, hx, hy, eyes, mouth, t):
    fur, fd, dark = C(st["fur"]), C(st["fur_dark"]), C("#2B1A12")
    p.setPen(ol)
    p.setBrush(fd)
    p.drawPath(fluff(hx + 15, hy + 7, 7, 12, 7, 0.35))       # 遠側耳朵
    head = fluff(hx, hy, 21, 19.5, 12, 0.3).united(fluff(hx - 3, hy - 17, 12, 8, 8, 0.4))
    p.setBrush(fur)
    p.drawPath(head)
    sway = math.sin(t * 3) * 1.2
    p.setBrush(fd)
    p.drawPath(fluff(hx - 10 + sway, hy + 7, 8.5, 15, 8, 0.36))  # 近側耳朵
    p.setPen(QPen(C(st["outline"], 140), 1.4))
    p.setBrush(C(st["muzzle"]))
    p.drawPath(fluff(hx + 11, hy + 8, 10.5, 8, 8, 0.3))      # 嘴套
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 140, 150, 110))
    p.drawEllipse(QPointF(hx + 1, hy + 8), 4.2, 2.6)         # 腮紅
    p.setBrush(C("#3A2419"))
    p.drawEllipse(QPointF(hx + 19, hy + 3.5), 4.2, 3.4)      # 鼻子
    p.setBrush(QColor(255, 255, 255, 200))
    p.drawEllipse(QPointF(hx + 17.8, hy + 2.4), 1.2, 0.9)
    for ex, ey, sc in ((hx + 3, hy - 2, 1.0), (hx + 14, hy - 3, 0.85)):
        _eye(p, ex, ey, sc, eyes, dark)
    if eyes == "worried":                                      # 冒冷汗
        p.setPen(QPen(C("#3C78C8"), 1.2))
        p.setBrush(C("#9CD0FF"))
        drop = QPainterPath()
        drop.moveTo(hx - 16, hy - 20)
        drop.quadTo(hx - 21, hy - 11, hx - 16, hy - 10)
        drop.quadTo(hx - 11, hy - 11, hx - 16, hy - 20)
        p.drawPath(drop)
    # 嘴巴
    if mouth == "tongue":
        p.setPen(QPen(C(st["outline"]), 1.2))
        p.setBrush(C("#F27C8A"))
        p.drawEllipse(QPointF(hx + 19, hy + 14), 3, 3.8)
    if mouth == "o" or (mouth == "chew" and math.sin(t * 14) > 0):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dark)
        p.drawEllipse(QPointF(hx + 18.5, hy + 12.5), 2, 2.4)
    else:
        pen = QPen(dark, 1.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        m = QPainterPath()
        m.moveTo(hx + 14, hy + 10)
        m.quadTo(hx + 16.5, hy + 13, hx + 19, hy + 10.5)
        m.quadTo(hx + 21.5, hy + 13, hx + 24, hy + 10)
        p.drawPath(m)


def draw_hand(p: QPainter, x, y):
    """摸摸頭的手（給沒有內建摸頭圖的狗用）"""
    p.setPen(QPen(C("#B07A5A"), 1.8))
    p.setBrush(C("#F8D2B4"))
    path = QPainterPath()
    path.addRoundedRect(QRectF(x - 14, y - 8, 30, 15), 7, 7)
    for i in range(4):
        path.addRoundedRect(QRectF(x - 20 + i * 2, y - 2 + i * 3.2, 14, 6), 3, 3)
    path.addRoundedRect(QRectF(x + 10, y - 12, 26, 12), 6, 6)   # 手腕
    p.drawPath(solid(path))


# ═══════════════════════════════════════════════════════════════════════════
# 圖片讀取（透明 PNG 資料夾 / 規則網格的精靈圖）
# ═══════════════════════════════════════════════════════════════════════════
class SpriteSet:
    """讀取 sprites/<寵物>/<動作>_<編號>.png，例如 sprites/lefty/walk_0.png"""

    FILE_RE = re.compile(r"^([a-zA-Z]+)_(\d+)\.png$")

    def __init__(self, folder: str, scale: float):
        self.frames: dict[str, list[QPixmap]] = {}
        if not os.path.isdir(folder):
            return
        groups: dict[str, list] = {}
        for fn in os.listdir(folder):
            m = self.FILE_RE.match(fn)
            if m:
                groups.setdefault(m.group(1).lower(), []).append((int(m.group(2)), fn))
        for action, items in groups.items():
            pms = []
            for _, fn in sorted(items):
                pm = QPixmap(os.path.join(folder, fn))
                if pm.isNull():
                    continue
                if scale != 1:
                    pm = pm.scaled(max(1, round(pm.width() * scale)), max(1, round(pm.height() * scale)),
                                   Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
                pms.append(pm)
            if pms:
                self.frames[action] = pms

    def __bool__(self):
        return bool(self.frames)

    def has(self, action):
        return action in self.frames

    def get(self, action):
        """回傳 (實際使用的動作, 圖片清單)。走路/跑步至少要 2 張才算動畫。"""
        chain = [action] + ANIM_FALLBACK.get(action, []) + ["idle"]
        need = 2 if action in ("walk", "run") else 1
        for a in chain:
            if len(self.frames.get(a, [])) >= need:
                return a, self.frames[a]
        for a in chain:
            if a in self.frames:
                return a, self.frames[a]
        a = next(iter(self.frames))
        return a, self.frames[a]


def load_grid_sheet(path: str, cols: int, rows: int, row: int, count: int | None = None) -> list[QPixmap]:
    """（備用）如果之後拿到「每格大小一樣、背景已經透明」的精靈圖，可以這樣切：
        frames = load_grid_sheet("lefty_walk.png", cols=4, rows=1, row=0)
    """
    sheet = QPixmap(path)
    fw, fh = sheet.width() // cols, sheet.height() // rows
    return [sheet.copy(QRect(c * fw, row * fh, fw, fh)) for c in range(count or cols)]


# ═══════════════════════════════════════════════════════════════════════════
# 特效：愛心、Zzz、狗碗
# ═══════════════════════════════════════════════════════════════════════════
class Heart:
    def __init__(self, x, y, big=False):
        self.x, self.y = x + random.uniform(-10, 10), y
        self.vy = random.uniform(-75, -45)
        self.ph = random.uniform(0, 6)
        self.size = random.uniform(8, 11) * (1.3 if big else 1)
        self.life = self.max_life = random.uniform(1.3, 1.9)

    def update(self, dt):
        self.life -= dt
        self.y += self.vy * dt
        self.x += math.sin(self.ph + self.life * 5) * 20 * dt
        return self.life > 0

    def bounds(self):
        s = self.size * 1.6
        return QRectF(self.x - s, self.y - s, s * 2, s * 2)

    def paint(self, p):
        a = int(255 * min(1, self.life / (self.max_life * 0.5)))
        p.setPen(QPen(C("#C2335A", a), 1.6))
        p.setBrush(C("#FF6F9A", a))
        p.drawPath(heart_path(self.x, self.y, self.size))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, int(a * 0.7)))
        p.drawEllipse(QPointF(self.x - self.size * 0.45, self.y - self.size * 0.35), self.size * 0.18, self.size * 0.14)


class Zzz:
    FONT = None

    def __init__(self, x, y, facing):
        self.x, self.y, self.facing = x, y, facing
        self.life = self.max_life = 2.2

    def update(self, dt):
        self.life -= dt
        self.y -= 22 * dt
        self.x += 10 * self.facing * dt
        return self.life > 0

    def bounds(self):
        return QRectF(self.x - 5, self.y - 30, 34, 36)

    def paint(self, p):
        k = 1 - self.life / self.max_life
        a = int(255 * min(1, self.life / 0.6))
        if Zzz.FONT is None:
            Zzz.FONT = QFont("Arial", 10, QFont.Weight.Black)
        f = QFont(Zzz.FONT)
        f.setPixelSize(int(11 + k * 9))
        path = QPainterPath()
        path.addText(QPointF(self.x, self.y), f, "z")
        p.setPen(QPen(QColor(255, 255, 255, a), 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(C("#4F6FD0", a))
        p.drawPath(path)


class Bowl:
    def __init__(self, x, y, ground, scale, owner):
        self.x, self.y, self.ground, self.s = x, y, ground, scale
        self.vy = -120.0
        self.landed = False
        self.food = 1.0
        self.fade = None           # 吃完後開始淡出
        self.idle_time = 0.0       # 落地後沒人吃的時間
        self.owner = owner
        self.hidden = False        # 狗狗的圖片本身就有碗時隱藏

    def update(self, dt):
        if not self.landed:
            self.vy += GRAVITY * dt
            self.y += self.vy * dt
            if self.y >= self.ground:
                self.y = self.ground
                if self.vy > 500:
                    self.vy = -self.vy * 0.3
                else:
                    self.landed = True
        else:
            self.idle_time += dt
            if self.owner.state != "eat" and self.idle_time > 12 and self.fade is None:
                self.fade = 1.0
        if self.fade is not None:
            self.fade -= dt / 1.2
            return self.fade > 0
        return True

    def bounds(self):
        w = 26 * self.s
        return QRectF(self.x - w, self.y - 22 * self.s, w * 2, 24 * self.s)

    def paint(self, p):
        if self.hidden:
            return
        a = 255 if self.fade is None else int(255 * max(0, self.fade))
        s = self.s
        p.save()
        p.translate(self.x, self.y)
        p.scale(s, s)
        ol = QPen(C("#4A5160", a), 1.8)
        p.setPen(ol)
        p.setBrush(C("#C9D2DE", a))
        body = QPainterPath()
        body.moveTo(-20, -12)
        body.lineTo(20, -12)
        body.lineTo(15, 0)
        body.lineTo(-15, 0)
        body.closeSubpath()
        p.drawPath(body)
        p.setBrush(C("#EEF3F8", a))
        p.drawEllipse(QPointF(0, -12), 20, 5)
        if self.food > 0:
            p.setPen(QPen(C("#5A3518", a), 1))
            p.setBrush(C("#9C6233", a))
            n = max(1, int(9 * self.food))
            rnd = random.Random(7)
            for _ in range(n):
                p.drawEllipse(QPointF(rnd.uniform(-13, 13), -13 - rnd.uniform(0, 4) * self.food), 3, 2.2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, int(a * 0.6)))
        p.drawRoundedRect(QRectF(-14, -9, 5, 6), 2, 2)
        p.restore()


class Bubble:
    """對話泡泡（跟著狗狗的頭）"""
    FONT = None

    def __init__(self, pet, text, life=2.2):
        self.pet, self.text = pet, text
        self.life = self.max_life = life
        self.w = len(text) * 14 + 22
        self.screen_w = 99999

    def update(self, dt):
        self.life -= dt
        return self.life > 0

    def anchor(self):
        r = self.pet.hit_rect()
        x = self.pet.head_pos().x()
        x = min(max(x, self.w / 2 + 4), self.screen_w - self.w / 2 - 4)
        return QPointF(x, r.top() - 8)

    def bounds(self):
        a = self.anchor()
        return QRectF(a.x() - self.w / 2 - 6, a.y() - 34, self.w + 12, 44)

    def paint(self, p):
        if Bubble.FONT is None:
            Bubble.FONT = QFont("Microsoft JhengHei")
            Bubble.FONT.setPixelSize(13)
            Bubble.FONT.setBold(True)
        self.w = QFontMetricsF(Bubble.FONT).horizontalAdvance(self.text) + 22
        a = self.anchor()
        k = min(1.0, self.life / 0.3, (self.max_life - self.life) / 0.15 + 0.3)
        alpha = int(255 * max(0.0, min(1.0, k)))
        rect = QRectF(a.x() - self.w / 2, a.y() - 28, self.w, 24)
        path = QPainterPath()
        path.addRoundedRect(rect, 11, 11)
        tail = QPainterPath()
        tail.moveTo(a.x() - 6, rect.bottom() - 1)
        tail.lineTo(a.x() + 1, rect.bottom() + 7)
        tail.lineTo(a.x() + 6, rect.bottom() - 1)
        tail.closeSubpath()
        p.setPen(QPen(C("#9A6B45", alpha), 1.6))
        p.setBrush(C("#FFFDF6", alpha))
        p.drawPath(solid(path.united(tail)))
        p.setFont(Bubble.FONT)
        p.setPen(C("#5A3A22", alpha))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text)


class Crumb:
    """咬資料夾時飛出來的紙屑"""

    def __init__(self, x, y):
        self.x, self.y = x + random.uniform(-6, 6), y
        self.vx, self.vy = random.uniform(-70, 70), random.uniform(-160, -60)
        self.rot = random.uniform(0, 360)
        self.color = random.choice(("#FFF4D2", "#F6C445", "#FFFFFF", "#E9D7A8"))
        self.life = 0.9

    def update(self, dt):
        self.life -= dt
        self.vy += 700 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.rot += 400 * dt
        return self.life > 0

    def bounds(self):
        return QRectF(self.x - 6, self.y - 6, 12, 12)

    def paint(self, p):
        p.save()
        p.translate(self.x, self.y)
        p.rotate(self.rot)
        a = int(255 * min(1.0, self.life / 0.3))
        p.setPen(QPen(C("#8A6A40", a), 0.8))
        p.setBrush(C(self.color, a))
        p.drawRect(QRectF(-3, -2, 6, 4))
        p.restore()


def draw_name_tag(p: QPainter, x, y, text):
    f = QFont("Microsoft JhengHei")
    f.setPixelSize(12)
    f.setBold(True)
    w = QFontMetricsF(f).horizontalAdvance(text) + 16
    rect = QRectF(x - w / 2, y - 20, w, 18)
    p.setPen(QPen(C("#C2335A"), 1.4))
    p.setBrush(C("#FFE3EC", 235))
    p.drawRoundedRect(rect, 9, 9)
    p.setFont(f)
    p.setPen(C("#A0264B"))
    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


# ═══════════════════════════════════════════════════════════════════════════
# 桌面圖示位置（Windows：讀取桌面 SysListView32）
# ═══════════════════════════════════════════════════════════════════════════
class DesktopIcons:
    """取得桌面上每個圖示的位置與名稱。失敗時回傳空清單，狗狗就只是不玩圖示而已。"""

    def __init__(self):
        self.ok = sys.platform == "win32" and ICON_PLAY
        if not self.ok:
            return
        try:
            self._setup()
        except Exception:
            self.ok = False

    def _setup(self):
        import ctypes
        from ctypes import wintypes as wt
        self.ctypes, self.wt = ctypes, wt
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        u.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
        u.FindWindowW.restype = wt.HWND
        u.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
        u.FindWindowExW.restype = wt.HWND
        u.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT,
                                          ctypes.POINTER(ctypes.c_size_t)]
        u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        u.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
        u.IsWindowVisible.argtypes = [wt.HWND]
        k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        k.OpenProcess.restype = wt.HANDLE
        k.VirtualAllocEx.argtypes = [wt.HANDLE, wt.LPVOID, ctypes.c_size_t, wt.DWORD, wt.DWORD]
        k.VirtualAllocEx.restype = wt.LPVOID
        k.VirtualFreeEx.argtypes = [wt.HANDLE, wt.LPVOID, ctypes.c_size_t, wt.DWORD]
        k.WriteProcessMemory.argtypes = [wt.HANDLE, wt.LPVOID, wt.LPCVOID, ctypes.c_size_t,
                                         ctypes.POINTER(ctypes.c_size_t)]
        k.ReadProcessMemory.argtypes = [wt.HANDLE, wt.LPCVOID, wt.LPVOID, ctypes.c_size_t,
                                        ctypes.POINTER(ctypes.c_size_t)]
        k.CloseHandle.argtypes = [wt.HANDLE]
        self.u, self.k = u, k

        class LVITEMW(ctypes.Structure):
            _fields_ = [("mask", ctypes.c_uint), ("iItem", ctypes.c_int), ("iSubItem", ctypes.c_int),
                        ("state", ctypes.c_uint), ("stateMask", ctypes.c_uint), ("pszText", ctypes.c_void_p),
                        ("cchTextMax", ctypes.c_int), ("iImage", ctypes.c_int), ("lParam", ctypes.c_ssize_t),
                        ("iIndent", ctypes.c_int), ("iGroupId", ctypes.c_int), ("cColumns", ctypes.c_uint),
                        ("puColumns", ctypes.c_void_p), ("piColFmt", ctypes.c_void_p), ("iGroup", ctypes.c_int)]
        self.LVITEMW = LVITEMW
        # 桌面資料夾（自己的 + 公用的），用來判斷圖示是不是資料夾
        self.desktops = []
        buf = ctypes.create_unicode_buffer(520)
        for csidl in (0x0010, 0x0019):   # CSIDL_DESKTOPDIRECTORY, CSIDL_COMMON_DESKTOPDIRECTORY
            if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
                self.desktops.append(buf.value)

    def _listview(self):
        u = self.u
        defview = u.FindWindowExW(u.FindWindowW("Progman", None), None, "SHELLDLL_DefView", None)
        h = None
        while not defview:
            h = u.FindWindowExW(None, h, "WorkerW", None)
            if not h:
                return None
            defview = u.FindWindowExW(h, None, "SHELLDLL_DefView", None)
        return u.FindWindowExW(defview, None, "SysListView32", None)

    def _send(self, hwnd, msg, wp, lp):
        res = self.ctypes.c_size_t(0)
        ok = self.u.SendMessageTimeoutW(hwnd, msg, wp, lp, 0x0002, 200, self.ctypes.byref(res))
        return res.value if ok else 0

    def get(self):
        """回傳 [(left, top, right, bottom, 名稱, 是否資料夾)]，座標是螢幕實體像素"""
        if not self.ok:
            return []
        try:
            return self._get()
        except Exception:
            return []

    def _get(self):
        ct, wt, u, k = self.ctypes, self.wt, self.u, self.k
        lv = self._listview()
        if not lv or not u.IsWindowVisible(lv):
            return []
        n = min(self._send(lv, 0x1004, 0, 0), 150)          # LVM_GETITEMCOUNT
        if n <= 0:
            return []
        pid = wt.DWORD()
        u.GetWindowThreadProcessId(lv, ct.byref(pid))
        hp = k.OpenProcess(0x0008 | 0x0010 | 0x0020 | 0x0400, False, pid.value)
        if not hp:
            return []
        out = []
        mem = k.VirtualAllocEx(hp, None, 4096, 0x3000, 0x04)
        try:
            if not mem:
                return []
            text_addr = mem + 1024
            for i in range(n):
                rc = wt.RECT(1, 0, 0, 0)                     # left = LVIR_ICON
                k.WriteProcessMemory(hp, mem, ct.byref(rc), ct.sizeof(rc), None)
                if not self._send(lv, 0x100E, i, mem):       # LVM_GETITEMRECT
                    continue
                k.ReadProcessMemory(hp, mem, ct.byref(rc), ct.sizeof(rc), None)
                item = self.LVITEMW()
                item.iSubItem, item.pszText, item.cchTextMax = 0, text_addr, 260
                k.WriteProcessMemory(hp, mem, ct.byref(item), ct.sizeof(item), None)
                self._send(lv, 0x1073, i, mem)               # LVM_GETITEMTEXTW
                tb = ct.create_unicode_buffer(260)
                k.ReadProcessMemory(hp, text_addr, tb, 520, None)
                name = tb.value
                pt = wt.POINT(rc.left, rc.top)
                u.ClientToScreen(lv, ct.byref(pt))
                w, h = rc.right - rc.left, rc.bottom - rc.top
                is_dir = any(os.path.isdir(os.path.join(d, name)) for d in self.desktops) if name else False
                out.append((pt.x, pt.y, pt.x + w, pt.y + h, name, is_dir))
        finally:
            if mem:
                k.VirtualFreeEx(hp, mem, 0, 0x8000)
            k.CloseHandle(hp)
        return out


# ═══════════════════════════════════════════════════════════════════════════
# 寵物
# ═══════════════════════════════════════════════════════════════════════════
FREE_STATES = {"idle", "sit", "walk", "run"}


class Pet:
    def __init__(self, key, x, world, sprites: SpriteSet | None, scale_mul):
        self.key = key
        self.name = NAMES[key]
        self.style = STYLES[key]
        self.sprites = sprites if sprites else None
        self.drawn_scale = DRAWN_SCALE * scale_mul
        self.x = x
        self.y = world.floor_y
        self.ground_y = None          # None = 站在工作列上；數字 = DROP_MODE="stay" 時的平台高度
        self.vx = self.vy = 0.0
        self.facing = random.choice((-1, 1))
        self.state, self.timer = "idle", 1.0
        self.t = random.uniform(0, 10)
        self.anim_t = 0.0
        self.squash = 0.0
        self.swing = 0.0
        self.grab_off = QPointF(0, 0)
        self.target_x = x
        self.then = None
        self.bowl: Bowl | None = None
        self.deep_sleep = False
        self.resume = None
        self.fx_timer = 0.0
        self.last_snuggle = 0.0
        self.after = None             # 這個狀態結束後要做的事（自主活動用）
        self.jump = None
        self.leader = None            # 追逐遊戲中要追的對象
        self.icon_key = None          # 正在玩的桌面圖示
        self.bubble = None
        self.world = world

    # ── 外觀 ────────────────────────────────────────────────
    def drawn_pose(self):
        return {"idle": "stand", "sit": "sit", "walk": "walk", "run": "run", "sleep": "sleep",
                "roll": "roll", "eat": "eat", "happy": "happy", "pet": "happy", "drag": "dangle",
                "fall": "dangle", "snuggle": "snuggle", "waitfood": "sit", "jump": "run",
                "hang": "dangle", "chew": "eat", "tailchase": "run", "chase": "run",
                "perch": "sit"}.get(self.state, "stand")

    def current_frame(self):
        action, frames = self.sprites.get(STATE_ANIM.get(self.state, "idle"))
        idx = int(self.anim_t * ANIM_FPS.get(action, 4)) % len(frames)
        return action, frames[idx]

    def local_bounds(self) -> QRectF:
        if self.sprites:
            _, pm = self.current_frame()
            w, h = pm.width(), pm.height()
            return QRectF(-w / 2, -h, w, h)
        r = DRAWN_BOUNDS[pose_family(self.drawn_pose())]
        s = self.drawn_scale
        r = QRectF(r.left() * s, r.top() * s, r.width() * s, r.height() * s)
        if self.facing < 0:
            r = QRectF(-r.right(), r.top(), r.width(), r.height())
        return r

    def hit_rect(self) -> QRectF:
        return self.local_bounds().translated(self.x, self.y).adjusted(6, 6, -6, 0)

    def paint_bounds(self) -> QRectF:
        return self.local_bounds().translated(self.x, self.y).adjusted(-45, -45, 45, 12)

    def head_pos(self) -> QPointF:
        if self.sprites:
            r = self.local_bounds()
            return QPointF(self.x + self.facing * r.width() * 0.18, self.y + r.top() * 0.78)
        hx, hy = DRAWN_HEAD[pose_family(self.drawn_pose())]
        s = self.drawn_scale
        return QPointF(self.x + self.facing * hx * s, self.y + hy * s)

    def width(self):
        return self.local_bounds().width()

    def ground(self, world):
        return world.floor_y if self.ground_y is None else self.ground_y

    def base_h(self):
        """站著時的高度（用來算跳到哪裡）"""
        if self.sprites:
            return self.sprites.get("idle")[1][0].height()
        return 92 * self.drawn_scale

    def say(self, text, life=2.2):
        if self.bubble:
            self.bubble.life = 0
        self.bubble = Bubble(self, text, life)
        self.bubble.screen_w = self.world.width()
        self.world.add_fx(self.bubble)

    # ── 狀態機 ──────────────────────────────────────────────
    def set_state(self, state, duration=2.0):
        if state != self.state:
            self.anim_t = 0.0
        self.state, self.timer = state, duration

    def goto(self, tx, mode="walk", then=None):
        self.target_x, self.then = tx, then
        self.set_state(mode, 25)

    def decide(self, world):
        self.icon_key = None
        if self.ground_y is not None:                 # 在圖示 / 平台上 → 跳下來
            self.hop_down()
            return
        if getattr(world, "usage", None) and world.usage.decide(self, world):   # Claude 用量影響行為
            return
        other = world.other(self)
        choice = random.choices(
            ["walk", "idle", "sit", "run", "snuggle", "roll", "nap", "icon", "bark", "tailchase", "chase"],
            weights=[28, 14, 14, 7, 9, 4, 4, 14, 6, 4, 5])[0]
        lo, hi = world.x_range(self)
        if choice == "icon" and self.plan_icon(world):
            return
        if choice == "bark":
            self.set_state(random.choice(("idle", "sit")), random.uniform(1.8, 3))
            self.say(random.choice(("汪！", "汪汪！", "嗚～", "（聞聞）", "呼嚕嚕～", f"{other.name}～")))
            return
        if choice == "tailchase":
            self.set_state("tailchase", random.uniform(2.2, 3.5))
            self.say("尾巴別跑！")
            return
        if choice == "chase" and other.state in FREE_STATES and other.then is None \
                and other.ground_y is None:
            tx = self.x + random.choice((-1, 1)) * random.uniform(350, 800)
            if not lo <= tx <= hi:
                tx = self.x - (tx - self.x)
            self.goto(min(max(tx, lo), hi), "run",
                      then=lambda w: (self.set_state("happy", 1.5), self.say("抓不到～")))
            other.leader = self
            other.set_state("chase", 15)
            other.say("等等我～")
            return
        if choice == "snuggle" and other.state in FREE_STATES and other.then is None \
                and other.ground_y == self.ground_y \
                and world.now - self.last_snuggle > 25:
            side = 1 if self.x < other.x else -1
            gap = max(self.width(), other.width()) * SNUGGLE_GAP + 20
            tx = min(max(other.x - side * gap, lo), hi)
            other.facing = -side
            other.set_state("sit", 12)
            self.goto(tx, "walk", then=lambda w, o=other, sd=side: self._arrive_snuggle(w, o, sd))
            self.last_snuggle = other.last_snuggle = world.now
        elif choice in ("walk", "run", "snuggle"):
            mode = "run" if choice == "run" else "walk"
            dist = random.uniform(200, 650) if mode == "run" else random.uniform(70, 380)
            tx = self.x + random.choice((-1, 1)) * dist
            if not lo <= tx <= hi:
                tx = self.x - (tx - self.x)
            self.goto(min(max(tx, lo), hi), mode)
        elif choice == "idle":
            self.set_state("idle", random.uniform(2, 5))
        elif choice == "sit":
            self.set_state("sit", random.uniform(4, 9))
        elif choice == "roll":
            self.set_state("roll", random.uniform(2, 3.5))
        else:
            self.set_state("sleep", random.uniform(10, 20))

    def _arrive_snuggle(self, world, other, side):
        if other.state in ("sit", "idle") and abs(other.x - self.x) < self.width() * 1.6:
            d = random.uniform(6, 10)
            self.facing, other.facing = side, -side
            self.set_state("snuggle", d)
            other.set_state("snuggle", d)
            mid = QPointF((self.x + other.x) / 2, min(self.head_pos().y(), other.head_pos().y()) - 10)
            world.add_fx(Heart(mid.x(), mid.y(), big=True))
            if random.random() < 0.6:
                self.say(f"{other.name}～")
        else:
            self.set_state("idle", 1.5)

    # ── 自主活動：桌面圖示 ──────────────────────────────────
    def plan_icon(self, world):
        icon = world.pick_icon(self)
        if not icon:
            return False
        r, name = icon["rect"], icon["name"]
        short = (name[:6] + "…") if len(name) > 7 else name
        bh = self.base_h()
        weights = {}
        if r.center().y() > bh * 0.75:
            weights["chew"] = 4                       # 旁邊咬
        if r.top() > bh + 10:
            weights["perch"] = 3                      # 上方有空間才坐得上去
        if r.bottom() + bh + 20 < world.floor_y:
            weights["hang"] = 3                       # 下方有空間才掛得了
        if not weights:
            return False
        kind = random.choices(list(weights), weights=list(weights.values()))[0]
        lo, hi = world.x_range(self)
        cx, w = r.center().x(), self.width()
        self.icon_key = icon["key"]

        if kind == "hang":
            hang_len = self.base_h() * 0.82
            tx, ty = cx, r.bottom() - 6 + hang_len

            def start(wd):
                self.grab_off = QPointF(0, -hang_len)
                self.ground_y = None
                self.set_state("hang", random.uniform(3, 5.5))
                self.say(random.choice(("嘿咻！", "抓緊緊～", "盪鞦韆～", f"掛在{short}上～")))
                self.after = self._let_go
        else:
            if kind == "chew":
                face = 1 if cx - w * 0.9 > lo else -1          # 從圖示旁邊咬
                tx, ty = cx - face * w * 0.32, r.center().y() + r.height() * 0.15
            else:
                face = random.choice((-1, 1))
                tx, ty = cx, r.top() + 8                         # 坐在圖示頭上

            def start(wd, kind=kind, face=face):
                self.ground_y = ty
                self.facing = face
                if kind == "chew":
                    self.set_state("chew", random.uniform(3.5, 5.5))
                    self.say(f"咬咬『{short}』～" if short else "咬咬～")
                    self.after = lambda w2: (self.set_state("happy", 1.2), self.say("好吃！"),
                                             setattr(self, "after", self.hop_down_cb))
                else:
                    if random.random() < 0.35:
                        self.set_state("sleep", random.uniform(8, 14))
                        self.say("這裡好好睡…")
                    else:
                        self.set_state("perch", random.uniform(5, 9))
                        self.say(random.choice(("這裡視野好好～", f"我在{short}上面！", "坐坐～")))
                    self.after = self.hop_down_cb

        tx = min(max(tx, lo), hi)
        self.goto(tx, "walk", then=lambda wd: self.jump_to(tx, ty, then=start))
        return True

    def jump_to(self, x1, y1, then=None):
        dx, dy = x1 - self.x, y1 - self.y
        T = min(1.15, max(0.45, 0.35 + abs(dy) / 1400 + abs(dx) / 1600))
        self.jump = dict(x0=self.x, y0=self.y, dx=dx, T=T, t=0.0, vy0=(dy - 0.5 * GRAVITY * T * T) / T)
        if abs(dx) > 2:
            self.facing = 1 if dx > 0 else -1
        self.then = then
        self.set_state("jump", 99)

    def hop_down(self):
        self.ground_y = None
        self.icon_key = None
        self.vx, self.vy = self.facing * random.uniform(40, 110), -380
        self.set_state("fall", 99)

    def hop_down_cb(self, world):
        self.hop_down()

    def _let_go(self, world):
        self.icon_key = None
        self.swing = 0
        self.vx, self.vy = 0.0, 0.0
        self.set_state("fall", 99)
        self.say("咻～")

    def arrive(self, world):
        then, self.then = self.then, None
        if callable(then):
            then(world)
        else:
            self.set_state("idle", random.uniform(1, 3))

    # ── 互動 ────────────────────────────────────────────────
    def clicked(self, world):
        if self.state == "jump":
            return
        if self.state == "hang":
            self.after = None
            self._let_go(world)
            return
        self.after = None
        if self.state == "sleep" or (self.state == "roll" and self.deep_sleep):
            self.deep_sleep = False
            self.set_state("happy", 1.2)
        else:
            self.set_state("happy", 1.5)
            world.add_fx(Heart(self.head_pos().x(), self.head_pos().y() - 10))

    def pat(self, world):
        self.after = None
        self.deep_sleep = False
        self.set_state("pet", 2.8)
        self.fx_timer = 0

    def feed(self, world):
        if self.ground_y is not None or self.state in ("hang", "jump", "fall"):
            self.after = self.feed                  # 先下來再吃
            self.then = None
            if self.state != "fall":
                self.hop_down()
            return
        self.after = None
        self.deep_sleep = False
        if self.bowl:
            self.bowl.fade = 0.01
        lo, hi = world.x_range(self)
        bx = min(max(self.x + self.facing * 75 * self._s(), lo), hi)
        g = self.ground(world)
        self.bowl = Bowl(bx, g - 190, g, self._s(), self)
        world.add_fx(self.bowl)
        self.facing = 1 if bx >= self.x else -1
        self.set_state("waitfood", 20)

    def sleep(self, deep=True):
        self.after = None if self.ground_y is None else self.hop_down_cb
        self.deep_sleep = deep
        self.set_state("sleep", random.uniform(80, 120) if deep else 15)

    def wake(self):
        if self.state in ("sleep", "roll"):
            self.deep_sleep = False
            self.set_state("happy", 1.0)

    def start_drag(self):
        self.deep_sleep = False
        self.then = None
        self.after = None
        self.icon_key = None
        self.jump = None
        self.ground_y = None
        self.set_state("drag", 999)

    def release(self, vx, vy, world):
        if DROP_MODE == "stay" and self.y < world.floor_y - 10:
            self.ground_y = self.y
            self.squash = 1
            self.set_state("sit", random.uniform(4, 8))
            return
        self.vx = max(-1400, min(1400, vx))
        self.vy = max(-1400, min(1400, vy))
        self.set_state("fall", 99)

    def _s(self):
        return SPRITE_SCALE / 0.62 if self.sprites else self.drawn_scale

    # ── 每一幀更新 ──────────────────────────────────────────
    def update(self, dt, world):
        self.t += dt
        self.anim_t += dt
        self.squash = max(0.0, self.squash - dt * 5)
        st = self.state

        if st == "drag":
            return
        if st == "jump" and self.jump:
            j = self.jump
            j["t"] += dt
            tt = min(j["t"], j["T"])
            self.x = j["x0"] + j["dx"] * tt / j["T"]
            self.y = j["y0"] + j["vy0"] * tt + 0.5 * GRAVITY * tt * tt
            if j["t"] >= j["T"]:
                self.jump = None
                self.squash = 1
                self.arrive(world)
            return
        if st == "hang":
            self.swing = math.sin(self.t * 3.2) * 14
            self.timer -= dt
            if self.timer <= 0:
                self._timeout(world)
            return
        if st == "fall":
            self.vy += GRAVITY * dt
            self.x += self.vx * dt
            self.y += self.vy * dt
            lo, hi = world.x_range(self)
            if self.x < lo or self.x > hi:
                self.x = min(max(self.x, lo), hi)
                self.vx = -self.vx * 0.5
            g = self.ground(world)
            if self.y >= g:
                self.y = g
                if self.vy > 650:
                    self.vy, self.vx = -self.vy * 0.33, self.vx * 0.6
                    self.squash = 1
                else:
                    self.vx = self.vy = 0
                    self.squash = 1
                    self.set_state("idle", 1.2)
                    if self.after:
                        f, self.after = self.after, None
                        f(world)
            return

        self.y = self.ground(world)
        if st in ("walk", "run"):
            speed = RUN_SPEED if st == "run" else WALK_SPEED
            d = self.target_x - self.x
            if abs(d) <= speed * dt:
                self.x = self.target_x
                self.arrive(world)
            else:
                self.facing = 1 if d > 0 else -1
                self.x += self.facing * speed * dt
            return
        if st == "chase":
            L = self.leader
            if not L or L.state != "run":
                self.leader = None
                self.set_state("happy", 1.5)
                self.say("抓到了！" if L and abs(L.x - self.x) < self.width() * 1.5 else "呼…呼…")
                return
            gap = max(self.width(), L.width()) * 0.85
            d = (L.x - L.facing * gap) - self.x
            sp = RUN_SPEED * 1.08
            if abs(d) > sp * dt:
                self.facing = 1 if d > 0 else -1
                self.x += self.facing * sp * dt
            else:
                self.facing = L.facing
            self.timer -= dt
            if self.timer <= 0:
                self.leader = None
                self.decide(world)
            return

        self.fx_timer -= dt
        if st == "tailchase":
            self.facing = 1 if int(self.t * 3.2) % 2 else -1
        elif st == "chew":
            if self.fx_timer <= 0:
                self.fx_timer = 0.22
                hp = self.head_pos()
                world.add_fx(Crumb(hp.x() + self.facing * 10, hp.y() + 6))
        elif st == "waitfood" and self.bowl:
            if self.bowl.landed:
                side = 1 if self.bowl.x >= self.x else -1
                stop = self.bowl.x - side * 42 * self._s()
                self.goto(stop, "walk", then=self._arrive_bowl)
        elif st == "eat" and self.bowl:
            self.bowl.food = max(0.0, self.bowl.food - dt / 5.0)
            if self.fx_timer <= 0:
                self.fx_timer = 1.2
                hp = self.head_pos()
                world.add_fx(Heart(hp.x(), hp.y() - 8))
        elif st == "pet" and self.fx_timer <= 0:
            self.fx_timer = 0.35
            hp = self.head_pos()
            world.add_fx(Heart(hp.x(), hp.y() - 18))
        elif st == "sleep":
            if self.fx_timer <= 0:
                self.fx_timer = 1.1
                hp = self.head_pos()
                world.add_fx(Zzz(hp.x() + self.facing * 10, hp.y() - 14, self.facing))
            if self.deep_sleep and random.random() < dt * 0.03:     # 睡到翻肚
                self.resume = self.timer
                self.set_state("roll", 2.5)

        self.timer -= dt
        if self.timer <= 0:
            self._timeout(world)

    def _arrive_bowl(self, world):
        if self.bowl and not self.bowl.fade:
            self.facing = 1 if self.bowl.x >= self.x else -1
            self.set_state("eat", 5.0)
            self.fx_timer = 0.4
            if self.sprites and self.sprites.has("eat"):
                self.bowl.hidden = True     # 圖片本身就有碗
        else:
            self.set_state("idle", 1)

    def _timeout(self, world):
        st = self.state
        if self.after and not (st == "roll" and self.resume):
            f, self.after = self.after, None
            f(world)
            return
        if st == "eat":
            if self.bowl:
                self.bowl.hidden = False
                self.bowl.food = 0
                self.bowl.fade = 1.0
                self.bowl = None
            self.set_state("happy", 1.5)
        elif st == "roll" and self.deep_sleep and self.resume:
            self.set_state("sleep", self.resume)
            self.resume = None
        elif st == "sleep":
            self.deep_sleep = False
            self.set_state("happy", 1.0)
        elif st == "waitfood":
            self.set_state("idle", 1)
        else:
            self.decide(world)

    # ── 繪製 ────────────────────────────────────────────────
    def paint(self, p: QPainter, world):
        g = self.ground(world)
        up = max(0.0, g - self.y)
        k = max(0.25, 1 - up / 450)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, int(50 * k)))
        p.drawEllipse(QPointF(self.x, g - 1), self.width() * 0.34 * k, 5 * k)   # 影子

        p.save()
        p.translate(self.x, self.y)
        if self.state in ("drag", "hang"):
            p.translate(self.grab_off)
            p.rotate(self.swing)
            p.translate(-self.grab_off)
        if self.squash > 0:
            sq = math.sin(self.squash * math.pi) * 0.2
            p.scale(1 + sq, 1 - sq)

        if self.sprites:
            action, pm = self.current_frame()
            hop = 0.0
            if self.state in ("happy", "pet"):
                hop = -abs(math.sin(self.t * 9)) * 6
            elif self.state in ("walk", "run"):
                hop = -abs(math.sin(self.t * (14 if self.state == "run" else 9))) * 2
            elif self.state in ("drag", "fall", "hang"):
                p.rotate(math.sin(self.t * 16) * 6)                 # 懸空掙扎
            elif self.state == "chew":
                p.rotate(math.sin(self.t * 14) * 4)                 # 咬咬咬
                hop = -abs(math.sin(self.t * 14)) * 2
            elif self.state == "jump":
                p.rotate(-8 if (self.jump and self.jump["t"] < self.jump["T"] / 2) else 6)
            elif self.state in ("idle", "sit", "snuggle", "waitfood", "sleep", "perch"):
                b = math.sin(self.t * 2.6) * 0.015                  # 呼吸
                p.scale(1 - b * 0.5, 1 + b)
            if self.facing < 0:
                p.scale(-1, 1)
            p.drawPixmap(QPointF(-pm.width() / 2, -pm.height() + hop), pm)
            if self.state == "pet" and action != "pet":
                draw_hand(p, pm.width() * 0.12 + math.sin(self.t * 8) * 7, -pm.height() * 0.95 + hop)
        else:
            if self.facing < 0:
                p.scale(-1, 1)
            p.scale(self.drawn_scale, self.drawn_scale)
            draw_dog(p, self.style, self.drawn_pose(), self.t)
            if self.state == "pet":
                draw_hand(p, 24 + math.sin(self.t * 8) * 7, -98 - abs(math.sin(self.t * 9)) * 7)
        p.restore()
        if world.hover_pet is self and self.state not in ("drag", "jump") and not self.bubble_alive():
            r = self.hit_rect()
            draw_name_tag(p, self.x, r.top() - 4, self.name)

    def bubble_alive(self):
        return self.bubble is not None and self.bubble.life > 0


# ═══════════════════════════════════════════════════════════════════════════
# 滑鼠穿透
# ═══════════════════════════════════════════════════════════════════════════
class ClickThrough:
    """Windows：切換 WS_EX_TRANSPARENT（游標在狗身上才接收滑鼠）
    macOS / Linux：用 setMask 只保留狗與特效的區域"""

    def __init__(self, widget: QWidget):
        self.w = widget
        self.win = sys.platform == "win32"
        self.state = None
        if self.win:
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            u.GetWindowLongW.restype = ctypes.c_long
            u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            u.SetWindowLongW.restype = ctypes.c_long
            u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, wintypes.UINT]
            u.GetForegroundWindow.restype = wintypes.HWND
            u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            self.buf = ctypes.create_unicode_buffer(128)
            self.user32 = u

    def set_passthrough(self, on: bool):
        if not self.win or on == self.state:
            return
        self.state = on
        hwnd = int(self.w.winId())
        GWL_EXSTYLE, WS_EX_TRANSPARENT, WS_EX_LAYERED = -20, 0x20, 0x80000
        style = self.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style = (style | WS_EX_TRANSPARENT | WS_EX_LAYERED) if on else (style & ~WS_EX_TRANSPARENT)
        self.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)

    def set_mask(self, rects):
        if self.win:
            return
        region = QRegion()
        for r in rects:
            region = region.united(QRegion(r.toAlignedRect()))
        if region.isEmpty():
            region = QRegion(0, 0, 1, 1)
        self.w.setMask(region)

    def foreground_class(self) -> str:
        """目前使用中視窗的類別名稱（桌面是 Progman / WorkerW）"""
        if not self.win:
            return ""
        h = self.user32.GetForegroundWindow()
        if not h:
            return ""
        self.user32.GetClassNameW(h, self.buf, 128)
        return self.buf.value

    def set_layer(self, top: bool):
        """top=True：放到所有視窗最上層；False：放到所有視窗最底層（只在桌面上看得到）"""
        if self.win:
            HWND_TOPMOST, HWND_BOTTOM = -1, 1
            flags = 0x0001 | 0x0002 | 0x0010   # NOSIZE | NOMOVE | NOACTIVATE
            self.user32.SetWindowPos(int(self.w.winId()), HWND_TOPMOST if top else HWND_BOTTOM,
                                     0, 0, 0, 0, flags)


# ═══════════════════════════════════════════════════════════════════════════
# 開機自動啟動
# ═══════════════════════════════════════════════════════════════════════════
APP_ID = "DesktopPets"


def _launch_cmd():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    exe = sys.executable
    if sys.platform == "win32":
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")   # 不跳出黑色視窗
        if os.path.exists(w):
            exe = w
    return [exe, os.path.abspath(__file__)]


def _autostart_path():
    if sys.platform == "win32":
        return os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup",
                            f"{APP_ID}.vbs")
    if sys.platform == "darwin":
        return os.path.expanduser(f"~/Library/LaunchAgents/com.user.{APP_ID.lower()}.plist")
    return os.path.expanduser(f"~/.config/autostart/{APP_ID.lower()}.desktop")


def autostart_enabled():
    return os.path.exists(_autostart_path())


def set_autostart(on: bool):
    path = _autostart_path()
    if not on:
        if os.path.exists(path):
            os.remove(path)
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cmd = _launch_cmd()
    if sys.platform == "win32":
        quoted = " ".join(f'""{c}""' for c in cmd)
        text = ('Set sh = CreateObject("WScript.Shell")\r\n'
                f'sh.CurrentDirectory = "{BASE_DIR}"\r\n'
                f'sh.Run "{quoted}", 0, False\r\n')
        with open(path, "w", encoding="utf-16") as f:     # UTF-16 讓中文路徑也能正常執行
            f.write(text)
    elif sys.platform == "darwin":
        args = "".join(f"<string>{c}</string>" for c in cmd)
        text = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.user.{APP_ID.lower()}</string>
<key>ProgramArguments</key><array>{args}</array>
<key>WorkingDirectory</key><string>{BASE_DIR}</string>
<key>RunAtLoad</key><true/>
</dict></plist>
"""
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        exec_line = " ".join(f'"{c}"' for c in cmd)
        text = f"[Desktop Entry]\nType=Application\nName=Desktop Pets\nExec={exec_line}\nPath={BASE_DIR}\nX-GNOME-Autostart-enabled=true\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return path


# ═══════════════════════════════════════════════════════════════════════════
# 透明全螢幕視窗
# ═══════════════════════════════════════════════════════════════════════════
MENU_QSS = """
QMenu { background: #FFF8EE; border: 2px solid #C9A27E; border-radius: 10px; padding: 6px;
        font-size: 14px; color: #5A3A22; }
QMenu::item { padding: 6px 22px 6px 14px; border-radius: 6px; }
QMenu::item:selected { background: #FFE0C2; }
QMenu::separator { height: 1px; background: #E8D3BE; margin: 4px 8px; }
"""


class PetWorld(QWidget):
    def __init__(self, screen, force_drawn=False, scale_mul=1.0):
        super().__init__(None)
        self.settings = QSettings("DesktopPets", "DesktopPets")
        self.on_top = self.settings.value("on_top", ON_TOP_DEFAULT, type=bool)
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        if self.on_top and sys.platform != "win32":     # Windows 改用 API 動態切換
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.screen_ref = screen
        self.setGeometry(screen.availableGeometry())
        screen.availableGeometryChanged.connect(self._on_screen_changed)

        global SPRITE_SCALE
        SPRITE_SCALE *= scale_mul
        self.pets: list[Pet] = []
        w = self.width()
        for key, fx in (("lefty", 0.42), ("righty", 0.56)):
            sprites = None if force_drawn else SpriteSet(os.path.join(SPRITE_DIR, key), SPRITE_SCALE)
            self.pets.append(Pet(key, w * fx, self, sprites, scale_mul))
        self.fx: list = []

        self.ct = ClickThrough(self)
        self.icons = DesktopIcons()
        self.icon_cache: list = []
        self.icon_stamp = -99.0
        self.hover_pet: Pet | None = None
        self.press_pet: Pet | None = None
        self.press_pos = QPointF()
        self.press_time = 0.0
        self.dragging = False
        self.mouse_hist = deque(maxlen=6)
        self.menu_open = False
        self.prev_dirty: list[QRectF] = []
        self.layer_timer = 0.0
        self.layer_top = None
        self.layer_refresh = 0.0
        self.now = 0.0

        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(int(1000 / FPS))

        self.usage = None                             # Claude 用量
        if UsageLink:
            try:
                self.usage = UsageLink(self)
            except Exception:
                self.usage = None

    # ── 世界資訊 ────────────────────────────────────────────
    @property
    def floor_y(self):
        return self.height() - FLOOR_PAD

    def x_range(self, pet):
        half = pet.width() / 2 + 4
        return half, self.width() - half

    def other(self, pet):
        return self.pets[1] if pet is self.pets[0] else self.pets[0]

    def add_fx(self, fx):
        self.fx.append(fx)

    def icon_targets(self):
        """桌面圖示（轉成這個視窗的邏輯座標），每 6 秒更新一次"""
        if self.now - self.icon_stamp > 6:
            self.icon_stamp = self.now
            dpr = self.screen_ref.devicePixelRatio() or 1.0
            geo = self.geometry()
            out = []
            for (l, t, r, b, name, is_dir) in self.icons.get():
                rect = QRectF(l / dpr - geo.x(), t / dpr - geo.y(), (r - l) / dpr, (b - t) / dpr)
                if rect.left() < 0 or rect.top() < 0 or rect.right() > self.width() \
                        or rect.bottom() > self.height() or rect.width() <= 0:
                    continue
                out.append(dict(rect=rect, name=name, folder=is_dir, key=f"{name}@{l},{t}"))
            self.icon_cache = out
        return self.icon_cache

    def pick_icon(self, pet):
        other_key = self.other(pet).icon_key
        icons = [i for i in self.icon_targets()
                 if i["key"] != other_key and i["rect"].bottom() < self.floor_y - 20]
        if not icons:
            return None
        folders = [i for i in icons if i["folder"]]
        return random.choice(folders if folders and random.random() < 0.75 else icons)

    def pet_at(self, pos: QPointF):
        order = sorted(self.pets, key=self._z)
        for pet in reversed(order):
            if pet.hit_rect().contains(pos):
                return pet
        return None

    def _z(self, pet):
        return (pet.state == "drag", pet.y)

    def _on_screen_changed(self, geo):
        self.setGeometry(geo)
        for pet in self.pets:
            lo, hi = self.x_range(pet)
            pet.x = min(max(pet.x, lo), hi)
            pet.ground_y = None

    # ── 圖層：只在桌面上 or 永遠最上層 ──────────────────────
    DESKTOP_CLASSES = {"Progman", "WorkerW"}
    NEUTRAL_CLASSES = {"", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
                       "TopLevelWindowForOverflowXamlIsland", "Windows.UI.Core.CoreWindow",
                       "XamlExplorerHostIslandWindow"}

    def _update_layer(self):
        if self.on_top:
            want = True
        else:
            cls = self.ct.foreground_class()
            if cls in self.DESKTOP_CLASSES:
                want = True             # 正在看桌面（點了桌面 / Win+D）→ 狗狗浮出來
            elif cls in self.NEUTRAL_CLASSES or cls.startswith("Qt") or self.press_pet or self.menu_open:
                want = bool(self.layer_top)  # 工作列、開始選單、自己的選單 → 維持原狀
            else:
                want = False            # 切到網頁或其他程式 → 沉到最底層
        self.layer_refresh -= 0.25
        if want != self.layer_top or self.layer_refresh <= 0:
            self.layer_top = want
            self.layer_refresh = 2.0
            self.ct.set_layer(want)

    def set_on_top(self, on: bool):
        self.on_top = on
        self.settings.setValue("on_top", on)
        if sys.platform != "win32":
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
            self.show()
        self.layer_top = None
        self._update_layer()

    # ── 主迴圈 ──────────────────────────────────────────────
    def tick(self):
        dt = min(self.clock.restart() / 1000.0, 0.05)
        self.now += dt
        cursor = QPointF(self.mapFromGlobal(QCursor.pos()))

        # 按住超過 0.22 秒沒移動也算抓起來
        if self.press_pet and not self.dragging and time.time() - self.press_time > 0.22:
            self._begin_drag()
        if self.dragging and self.press_pet:
            pet = self.press_pet
            target = QPointF(0, -pet.local_bounds().height() * 0.82)      # 慢慢變成「拎著後頸」
            k = min(1.0, dt * 8)
            pet.grab_off = pet.grab_off + (target - pet.grab_off) * k
            nx = cursor.x() - pet.grab_off.x()
            pet.swing = pet.swing * 0.85 + max(-25.0, min(25.0, -(nx - pet.x) * 1.5)) * 0.15 \
                + math.sin(pet.t * 12) * 1.5
            lo, hi = self.x_range(pet)
            pet.x = min(max(nx, lo), hi)
            pet.y = min(cursor.y() - pet.grab_off.y(), self.floor_y)
            self.mouse_hist.append((time.time(), QPointF(cursor)))

        for pet in self.pets:
            pet.update(dt, self)
        self.fx = [f for f in self.fx if f.update(dt)]
        if self.usage:
            self.usage.tick(dt)

        # 滑鼠穿透：游標不在狗身上 → 讓點擊穿過去
        self.hover_pet = None if self.dragging else self.pet_at(cursor)
        interactive = self.press_pet is not None or self.menu_open or self.hover_pet is not None
        self.ct.set_passthrough(not interactive)

        self.layer_timer -= dt
        if self.layer_timer <= 0:
            self.layer_timer = 0.25
            self._update_layer()

        # 只重畫有變化的區域（省 CPU）
        dirty = [p.paint_bounds() for p in self.pets] + [f.bounds() for f in self.fx]
        self.ct.set_mask(dirty)
        region = QRegion()
        for r in dirty + self.prev_dirty:
            region = region.united(QRegion(r.toAlignedRect()))
        self.prev_dirty = dirty
        self.update(region)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for f in self.fx:
            if isinstance(f, Bowl):
                f.paint(p)
        for pet in sorted(self.pets, key=self._z):
            pet.paint(p, self)
        for f in self.fx:
            if not isinstance(f, Bowl):
                f.paint(p)
        p.end()

    # ── 滑鼠 ────────────────────────────────────────────────
    def mousePressEvent(self, e):
        pos = e.position()
        pet = self.pet_at(pos)
        if pet is None:
            e.ignore()
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.press_pet, self.press_pos, self.press_time = pet, QPointF(pos), time.time()
            self.dragging = False
            pet.grab_off = QPointF(pos.x() - pet.x, pos.y() - pet.y)
            self.mouse_hist.clear()
        elif e.button() == Qt.MouseButton.RightButton:
            self.show_menu(pet, e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self.press_pet and not self.dragging:
            d = e.position() - self.press_pos
            if abs(d.x()) + abs(d.y()) > 5:
                self._begin_drag()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.press_pet:
            return
        pet = self.press_pet
        self.press_pet = None
        if self.dragging:
            self.dragging = False
            vx = vy = 0.0
            if len(self.mouse_hist) >= 2:
                (t0, p0), (t1, p1) = self.mouse_hist[0], self.mouse_hist[-1]
                if t1 - t0 > 0.005:
                    vx, vy = (p1.x() - p0.x()) / (t1 - t0), (p1.y() - p0.y()) / (t1 - t0)
            pet.swing = 0
            pet.release(vx, vy, self)
        else:
            pet.clicked(self)

    def _begin_drag(self):
        self.dragging = True
        if self.press_pet.bowl and self.press_pet.state in ("eat", "waitfood"):
            self.press_pet.bowl.hidden = False
        self.press_pet.start_drag()

    # ── 選單 ────────────────────────────────────────────────
    def show_menu(self, pet: Pet, gpos: QPoint):
        menu = QMenu()
        menu.setStyleSheet(MENU_QSS)
        menu.addSection(f"🐶 {pet.name}")
        menu.addAction("🍖  餵食（掉出狗碗）", lambda: pet.feed(self))
        menu.addAction("💗  摸摸頭", lambda: pet.pat(self))
        if any(p.state in ("sleep", "roll") for p in self.pets):
            menu.addAction("☀️  叫醒大家", self.wake_all)
        menu.addAction("😴  全部去睡覺", self.sleep_all)
        if self.usage:
            self.usage.extend_menu(menu, pet)
        menu.addSeparator()
        menu.addAction("❌  退出程式", QApplication.quit)
        self.menu_open = True
        if pet.state in FREE_STATES and pet.then is None:
            pet.set_state("sit", 999)          # 開選單時乖乖坐好
        menu.exec(gpos)
        self.menu_open = False
        if pet.state == "sit" and pet.timer > 100:
            pet.set_state("idle", 1)

    def sleep_all(self):
        for p in self.pets:
            if p.state not in ("drag", "fall"):
                p.sleep(deep=True)

    def wake_all(self):
        for p in self.pets:
            p.wake()

    def recall(self):
        for i, p in enumerate(self.pets):
            p.x = self.width() * (0.45 + i * 0.1)
            p.y = -100
            p.ground_y = None
            p.vx, p.vy = 0, 0
            p.set_state("fall", 99)


def make_tray(app, world: PetWorld):
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(36, 34)
    p.scale(1.1, 1.1)
    st = STYLES["lefty"]
    _head(p, st, QPen(C(st["outline"]), 2.2), 0, 0, "happy", "tongue", 0)
    p.end()
    tray = QSystemTrayIcon(QIcon(pm), app)
    tray.setToolTip(" & ".join(NAMES.values()))
    menu = QMenu()
    menu.setStyleSheet(MENU_QSS)
    menu.addAction("😴  全部去睡覺", world.sleep_all)
    menu.addAction("☀️  叫醒大家", world.wake_all)
    menu.addAction("🏠  把狗狗叫回來", world.recall)
    auto = QAction("🚀  開機自動啟動", menu)
    auto.setCheckable(True)
    auto.setChecked(autostart_enabled())
    auto.toggled.connect(lambda on: set_autostart(on))
    menu.addAction(auto)
    top = QAction("📌  永遠顯示在最上層（會蓋住網頁）", menu)
    top.setCheckable(True)
    top.setChecked(world.on_top)
    top.toggled.connect(world.set_on_top)
    menu.addAction(top)
    if world.usage:
        world.usage.attach_tray(tray, menu)
    menu.addSeparator()
    menu.addAction("❌  退出程式", app.quit)
    tray.setContextMenu(menu)
    tray.show()
    tray._menu = menu   # 保留參考，避免被回收
    return tray


def main():
    ap = argparse.ArgumentParser(description="QQ & 哆哆 桌面寵物")
    ap.add_argument("--drawn", action="store_true", help="不讀圖片，使用 QPainter 內建畫的狗")
    ap.add_argument("--scale", type=float, default=1.0, help="狗狗大小倍率，例如 1.3")
    ap.add_argument("--screen", type=int, default=-1, help="顯示在第幾個螢幕（0 開始，預設主螢幕）")
    ap.add_argument("--autostart", choices=["on", "off"], help="設定 / 取消開機自動啟動後離開")
    args = ap.parse_args()

    if args.autostart:
        path = set_autostart(args.autostart == "on")
        print(("已設定開機自動啟動：" if args.autostart == "on" else "已取消開機自動啟動：") + path)
        return

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    screens = app.screens()
    screen = screens[args.screen] if 0 <= args.screen < len(screens) else app.primaryScreen()
    world = PetWorld(screen, force_drawn=args.drawn, scale_mul=args.scale)
    world.show()
    tray = make_tray(app, world) if QSystemTrayIcon.isSystemTrayAvailable() else None  # noqa: F841
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
