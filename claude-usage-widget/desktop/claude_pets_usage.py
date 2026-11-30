"""
claude_pets_usage.py — 讓 QQ & 哆哆（desktop_pets.py）顯示 Claude 用量

放在 desktop_pets.py 同一個資料夾即可，desktop_pets.py 會自動載入；
找不到這個檔案或載入失敗時，寵物程式照常執行，不受影響。

  * 行為跟著用量：0–24% 活潑亂跑、50–74% 常坐下休息、75–89% 疲倦、90–99% 打盹、100% 兩隻都去睡
    （依 5 小時／每週中用得比較多的那個決定，門檻與 iPhone 小工具相同）
  * 滑鼠停在狗狗身上：顯示用量資訊卡（剩餘／已用、進度條、倒數、今日用量）
  * 提醒：定時提醒剩餘量、用量跨過門檻、額度恢復（狗狗對話泡泡＋Windows 通知）
  * 右鍵選單、系統匣選單加入「Claude 用量」區塊

資料來源：exporter/export_usage.py 寫入的 claude-usage.json（共用 claude_usage_desktop.py 的讀取與提醒邏輯）
"""
from __future__ import annotations

import json
import os
import random
import sys
import threading
import time
from datetime import datetime, timezone

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QFontMetricsF, QPainterPath, QPen

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claude_usage_desktop as cu  # noqa: E402  （load_data / mood_of / check_alerts / reset_line …）

REFRESH_MS = 30_000
HOVER_DELAY = 0.45       # 滑鼠停多久顯示資訊卡（秒）
SEV_COLORS = ("#7FB77E", "#E9B949", "#EE9A4D", "#E0604F")   # 綠／黃／橘／紅（配合狗狗的奶茶色調）
TEXT = "#5A3A22"
SOFT = "#9A7A5E"


def _q(c, a=255):
    col = QColor(c)
    col.setAlpha(a)
    return col


# 狀態 → 需要的圖片動作（與 desktop_pets.STATE_ANIM 相同）
_STATE_ACTION = {"sleep": "sleep", "roll": "roll", "run": "run", "tailchase": "run", "walk": "walk",
                 "sit": "idle", "idle": "idle", "happy": "happy"}


def can(pet, state):
    """這隻狗有沒有這個動作的圖片？內建畫的狗什麼動作都有。
    （例如 QQ 沒有 sleep 圖：讓牠「睡覺」只會顯示站著的圖＋Zzz，看起來很怪）"""
    if not pet.sprites:
        return True
    action = _STATE_ACTION.get(state, "idle")
    need = 2 if action in ("walk", "run") else 1
    return len(pet.sprites.frames.get(action, [])) >= need


def rest(pet, duration):
    """休息：有睡覺圖就睡，沒有就坐著發呆"""
    if can(pet, "sleep"):
        pet.set_state("sleep", duration)
    else:
        pet.set_state("sit", duration)


def _sev(used):
    return SEV_COLORS[0 if used < 50 else 1 if used < 75 else 2 if used < 90 else 3]


class UsageCard:
    """滑鼠停在狗狗身上時的用量資訊卡（world.fx 的一員：update / bounds / paint）"""
    W, H = 268, 150
    FONTS = None

    def __init__(self, link, pet):
        self.link, self.pet = link, pet
        self.life = 1.0
        self.closing = False
        self.alpha = 0.0

    def close(self):
        self.closing = True

    def update(self, dt):
        if self.closing:
            self.alpha -= dt * 6
            return self.alpha > 0
        self.alpha = min(1.0, self.alpha + dt * 6)
        return True

    def rect(self):
        r = self.pet.hit_rect()
        sw = self.link.world.width()
        x = min(max(self.pet.x - self.W / 2, 6), sw - self.W - 6)
        y = r.top() - self.H - 30 - (36 if self.pet.bubble_alive() else 0)   # 狗狗在說話就再往上讓開
        if y < 6:                       # 上面放不下 → 放在狗狗旁邊
            y = 6
            x = r.right() + 12 if r.right() + 12 + self.W < sw else r.left() - 12 - self.W
        return QRectF(x, y, self.W, self.H)

    def bounds(self):
        return self.rect().adjusted(-8, -8, 8, 8)

    @classmethod
    def fonts(cls):
        if cls.FONTS is None:
            def f(px, bold=False):
                ft = QFont("Microsoft JhengHei")
                ft.setPixelSize(px)
                ft.setBold(bold)
                return ft
            cls.FONTS = {"title": f(14, True), "label": f(13, True), "num": f(13, True), "small": f(11)}
        return cls.FONTS

    def paint(self, p):
        a = int(255 * max(0.0, min(1.0, self.alpha)))
        if a <= 0:
            return
        F = self.fonts()
        rc = self.rect()
        data, err = self.link.data, self.link.err
        now = datetime.now(timezone.utc)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_q("#000000", int(a * 0.12)))
        p.drawRoundedRect(rc.translated(0, 3), 14, 14)          # 淡淡的影子
        p.setPen(QPen(_q("#C9A27E", a), 2))
        p.setBrush(_q("#FFF8EE", int(a * 0.97)))
        p.drawRoundedRect(rc, 14, 14)
        x0, y0, w = rc.left() + 14, rc.top() + 10, rc.width() - 28
        p.setFont(F["title"])
        p.setPen(_q(TEXT, a))
        p.drawText(QRectF(x0, y0, w, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "📊 Claude 用量")
        st, lv = cu.status_text(data, now, err)
        p.setFont(F["small"])
        p.setPen(_q(SOFT if lv == "ok" else "#C2410C", a))
        p.drawText(QRectF(x0, y0, w, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, st)
        rows = (("session", "5 小時"), ("week", "每週"))
        for i, (kind, label) in enumerate(rows):
            q = data["limits"].get(kind) if data else None
            used = q["used"] if q and q["valid"] else None
            y = y0 + 26 + i * 44
            p.setFont(F["label"])
            p.setPen(_q(TEXT, a))
            p.drawText(QRectF(x0, y, w, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
            right = "—" if used is None else f"剩 {cu.pct_num(100 - used)}%　已用 {cu.pct_num(used)}%"
            p.setPen(_q(_sev(used) if used is not None and used >= 90 else TEXT, a))
            p.drawText(QRectF(x0, y, w, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right)
            bar = QRectF(x0, y + 19, w, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_q("#E8D3BE", a))
            p.drawRoundedRect(bar, 3, 3)
            if used:
                p.setBrush(_q(_sev(used), a))
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * min(1.0, used / 100), bar.height()), 3, 3)
            p.setFont(F["small"])
            passed = q and q["valid"] and q["reset_at"] and q["reset_at"] <= now
            p.setPen(_q("#C2410C" if passed else SOFT, a))
            line = cu.reset_line(q, now) if data else "尚未取得資料"
            p.drawText(QRectF(x0, y + 27, w, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
        td = data["today"] if data else {"tokens": 0, "output": 0, "replies": 0}
        p.setPen(_q(SOFT, a))
        p.drawText(QRectF(x0, rc.bottom() - 22, w, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"今日 {cu.fmt(td['tokens'])} tokens・輸出 {cu.fmt(td['output'])}・{int(td['replies'])} 則")
        # 小三角形指向狗狗
        if rc.bottom() < self.pet.hit_rect().top():
            tx = min(max(self.pet.x, rc.left() + 20), rc.right() - 20)
            tail = QPainterPath()
            tail.moveTo(tx - 8, rc.bottom() - 1)
            tail.lineTo(tx, rc.bottom() + 9)
            tail.lineTo(tx + 8, rc.bottom() - 1)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_q("#FFF8EE", int(a * 0.97)))
            p.drawPath(tail)
            p.setPen(QPen(_q("#C9A27E", a), 2))
            p.drawLine(QPointF(tx - 8, rc.bottom()), QPointF(tx, rc.bottom() + 9))
            p.drawLine(QPointF(tx, rc.bottom() + 9), QPointF(tx + 8, rc.bottom()))
        p.restore()


class UsageLink:
    """把 Claude 用量接到 PetWorld：讀資料、影響狗狗行為、資訊卡、提醒、選單。"""
    REMIND_OPTS = ((0, "關閉"), (30, "每 30 分鐘"), (60, "每 1 小時"), (120, "每 2 小時"))

    def __init__(self, world):
        self.world = world
        self.settings = world.settings
        self.data, self.err = None, None
        self.mood, self.mood_kind = "nodata", None
        self.tray = None
        self.card: UsageCard | None = None
        self.hover_t = 0.0
        self.leave_t = 0.0
        self.speaker = 0
        self.queue: list[str] = []
        self.say_cool = 0.0
        self.state = self._load_state()
        self.fetching = None          # 正在等匯出程式回來：{"since": 舊資料時間, "until": 逾時時間}
        self.auto_fetch_at = 0.0      # 上次因「已到重置時間」自動查詢的時間
        self.icloud = {"ok": True}    # iCloud 同步狀態（手機小工具靠它拿資料）
        self.icloud_checked = 0.0
        self.icloud_warned = 0.0
        self.icloud_bad = False
        self.timer = QTimer(world)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(REFRESH_MS)
        QTimer.singleShot(1500, self.refresh)

    # ── 設定（存在寵物程式的 QSettings 裡）──────────────────
    def _load_state(self):
        try:
            st = json.loads(self.settings.value("claude_usage/state", "{}") or "{}")
            return st if isinstance(st, dict) else {}
        except (TypeError, ValueError):
            return {}

    def _save_state(self):
        self.settings.setValue("claude_usage/state", json.dumps(self.state, ensure_ascii=False))

    def opt(self, key, default):
        return self.state.get(key, default)

    def set_opt(self, key, value):
        self.state[key] = value
        if key == "remind_min":
            self.state["last_remind"] = datetime.now().timestamp()   # 從現在開始重新計時
        self._save_state()

    # ── 資料 ────────────────────────────────────────────────
    def _gen(self):
        return self.data["generated"] if self.data else None

    def fetch_now(self, silent=False):
        """立刻向 Claude 查詢最新用量：觸發匯出程式，之後每 3 秒讀一次，拿到新資料就報告結果"""
        if self.fetching:
            return
        if not cu.trigger_export():
            if not silent:
                self.queue.append("沒辦法啟動匯出程式，請確認 install.ps1 有裝好")
            return
        self.fetching = {"since": self._gen(), "until": datetime.now().timestamp() + 120, "silent": silent}
        if not silent:
            self.queue.insert(0, "正在向 Claude 查詢最新用量…")
            self.say_cool = 0
        QTimer.singleShot(3000, self._poll_fetch)

    def _poll_fetch(self):
        f = self.fetching
        if not f:
            return
        self.refresh()
        g = self._gen()
        if g and (f["since"] is None or g > f["since"]):
            self.fetching = None
            if not f["silent"]:
                self.queue.append("更新好了！" + self.summary())
            return
        if datetime.now().timestamp() > f["until"]:
            self.fetching = None
            if not f["silent"]:
                self.queue.append("查詢逾時，等一下再試試看")
            return
        QTimer.singleShot(3000, self._poll_fetch)

    # ── iCloud 同步監控 ────────────────────────────────────
    def _check_icloud_bg(self):
        def run():
            try:
                self.icloud = cu.icloud_status()
            except Exception:
                self.icloud = {"ok": True}
        threading.Thread(target=run, daemon=True).start()   # tasklist 稍慢，放背景避免狗狗卡頓

    def _icloud_alerts(self):
        if not self.opt("icloud_watch", True):
            self.icloud_bad = False
            return
        st, t = self.icloud, time.time()
        if not st.get("ok", True):
            if not self.icloud_bad or t - self.icloud_warned >= 3600:      # 第一次＋之後每小時提醒一次
                self.notify(f"{st.get('reason') or 'iCloud 沒有在同步'}，手機的小工具不會更新喔")
                self.icloud_warned = t
            self.icloud_bad = True
        elif self.icloud_bad:
            self.icloud_bad = False
            self.notify("iCloud 同步恢復了，手機小工具會繼續更新")

    def refresh(self):
        self.data, _, self.err = cu.load_data()
        now = datetime.now(timezone.utc)
        if time.time() - self.icloud_checked >= 120:
            self.icloud_checked = time.time()
            self._check_icloud_bg()
        self._icloud_alerts()
        # 有額度已到重置時間但資料還是舊的 → 自動查詢一次（最多每 3 分鐘一次）
        if self.data and not self.fetching and datetime.now().timestamp() - self.auto_fetch_at > 180:
            if any(q and q["valid"] and q["reset_at"] and q["reset_at"] <= now for q in self.data["limits"].values()):
                self.auto_fetch_at = datetime.now().timestamp()
                self.fetch_now(silent=True)
        self.mood, self.mood_kind = cu.mood_of(self.data, now)
        if self.tray:
            tip = cu.tooltip(self.data, now, self.err)
            if self.icloud_bad:
                tip = (tip + "\n⚠ iCloud 沒在同步，手機不會更新")[:250]
            self.tray.setToolTip(tip)
        self.state.setdefault("remind_min", 60)
        for msg in cu.check_alerts(self.data, now, self.state):
            self.notify(msg)
        self._save_state()
        if self.mood == "sleep":                     # 額度用完：讓醒著的狗狗去休息（沒有睡覺圖的就坐著）
            for p in self.world.pets:
                if p.state in ("idle", "walk", "run") and p.ground_y is None and p.then is None:
                    if can(p, "sleep"):
                        p.sleep(deep=True)
                    else:
                        p.set_state("sit", 30)

    def kind_word(self):
        return "本週額度" if self.mood_kind == "week" else "5 小時額度" if self.mood_kind == "session" else "額度"

    def summary(self):
        return cu.summary_message(self.data, datetime.now(timezone.utc))

    # ── 提醒：狗狗說話＋Windows 通知 ────────────────────────
    def notify(self, msg):
        self.queue.append(msg)
        if self.opt("notify", True) and self.tray:
            try:
                self.tray.showMessage("Claude 用量提醒", msg, self.tray.icon(), 8000)
            except Exception:
                pass

    def _speak_next(self):
        pets = [p for p in self.world.pets if p.state not in ("drag", "fall", "jump")]
        if not pets or not self.queue:
            return
        p = pets[self.speaker % len(pets)]
        self.speaker += 1
        if p.state in ("sleep", "roll"):
            p.wake()
        p.say(self.queue.pop(0), life=7.0)

    # ── 每一幀（由 PetWorld.tick 呼叫）─────────────────────
    def tick(self, dt):
        w = self.world
        self.say_cool = max(0.0, self.say_cool - dt)
        if self.queue and self.say_cool <= 0:
            self._speak_next()
            self.say_cool = 7.5
        hp = None if w.dragging or w.menu_open else w.hover_pet
        if hp is not None:
            self.leave_t = 0.0
            self.hover_t += dt
            if self.card and self.card.pet is not hp:
                self.card.close()
                self.card = None
            if self.card is None and self.hover_t >= HOVER_DELAY:
                self.card = UsageCard(self, hp)
                w.add_fx(self.card)
        else:
            self.hover_t = 0.0
            if self.card:
                self.leave_t += dt
                if self.leave_t > 0.3:
                    self.card.close()
                    self.card = None

    # ── 行為：依用量調整狗狗下一個動作（回傳 True = 已決定）──
    def decide(self, pet, world):
        m = self.mood
        r = random.random()
        lo, hi = world.x_range(pet)
        if m == "sleep":
            if can(pet, "sleep"):
                pet.sleep(deep=True)
            else:
                pet.set_state("sit", random.uniform(20, 40))
            if r < 0.3:
                pet.say(random.choice(("額度用完了…", "等額度恢復…", "呼…呼…")), life=2.5)
            return True
        if m == "waiting" and r < 0.7:
            if r < 0.45:
                rest(pet, random.uniform(12, 22))
            else:
                pet.set_state("sit", random.uniform(10, 18))
            if r < 0.15:
                pet.say(f"{self.kind_word()}快用完了…", life=3)
            return True
        if m == "tired" and r < 0.55:
            if r < 0.12:
                rest(pet, random.uniform(6, 12))
            else:
                pet.set_state(random.choice(("sit", "sit", "idle")), random.uniform(6, 12))
            if r < 0.12:
                pet.say(random.choice(("有點累了…", f"{self.kind_word()}剩不多了", "慢慢來～")), life=2.5)
            return True
        if m == "tea" and r < 0.3:
            pet.set_state("sit", random.uniform(5, 10))
            if r < 0.08:
                pet.say(random.choice(("休息一下～", f"{self.kind_word()}過半囉")), life=2.5)
            return True
        if m == "energetic" and r < 0.3:
            if r < 0.1 and can(pet, "tailchase"):
                pet.set_state("tailchase", random.uniform(2, 3))
                pet.say(random.choice(("精神很好！", "衝呀～", "額度滿滿！")), life=2)
            else:
                mode = "run" if can(pet, "run") else "walk"      # 沒有跑步圖就快步走
                tx = pet.x + random.choice((-1, 1)) * random.uniform(300, 700 if mode == "run" else 420)
                if not lo <= tx <= hi:
                    tx = pet.x - (tx - pet.x)
                pet.goto(min(max(tx, lo), hi), mode)
                if r < 0.15:
                    pet.say(random.choice(("精神很好！", "衝呀～", "額度滿滿！")), life=2)
            return True
        if m == "stale" and r < 0.12:
            pet.set_state("sit", random.uniform(3, 6))
            pet.say("等電腦更新資料…", life=2.5)
            return True
        if r < 0.04 and self.data:              # 偶爾順口報一下剩餘量
            q = self.data["limits"].get("session")
            if q and q["valid"]:
                pet.set_state("sit", 3)
                pet.say(f"5 小時額度還剩 {cu.pct_num(100 - q['used'])}% 喔", life=3)
                return True
        return False

    # ── 選單 ────────────────────────────────────────────────
    def _summary_lines(self):
        now = datetime.now(timezone.utc)
        if not self.data:
            return [cu.status_text(self.data, now, self.err)[0]]
        out = []
        for kind, label in (("session", "5 小時"), ("week", "每週")):
            q = self.data["limits"].get(kind)
            if q and q["valid"]:
                out.append(f"{label}：剩 {cu.pct_num(100 - q['used'])}%（{cu.reset_line(q, now, live=False)}）")
        st, lv = cu.status_text(self.data, now)
        if lv != "ok":
            out.append(st)
        return out or ["讀不到額度資料"]

    def _fill(self, menu):
        lines = self._summary_lines()
        if self.fetching:
            lines.append("⏳ 查詢中…")
        if self.icloud_bad:
            lines.append(f"⚠ {self.icloud.get('reason') or 'iCloud 沒有在同步'}（手機不會更新）")
        for line in lines:
            act = menu.addAction(line)
            act.setEnabled(False)
        menu.addAction("🔔  現在提醒我剩餘量", lambda: self.notify(self.summary()))
        menu.addAction("🔄  立即更新用量（向 Claude 查詢）", self.fetch_now)
        sub = menu.addMenu("⏰  定時提醒")
        for val, name in self.REMIND_OPTS:
            act = QAction(name, sub)
            act.setCheckable(True)
            act.setChecked(self.opt("remind_min", 60) == val)
            act.triggered.connect(lambda _=False, v=val: self.set_opt("remind_min", v))
            sub.addAction(act)
        for key, name in (("threshold_alerts", "📈  用量到 50/75/90/100% 時提醒"), ("notify", "💬  同時發 Windows 通知"),
                          ("icloud_watch", "☁️  iCloud 沒在同步時提醒（手機小工具）")):
            act = QAction(name, menu)
            act.setCheckable(True)
            act.setChecked(self.opt(key, True))
            act.toggled.connect(lambda on, k=key: self.set_opt(k, on))
            menu.addAction(act)
        menu.addAction("🌐  開啟 claude.ai 用量頁面", lambda: __import__("webbrowser").open(cu.TAP_URL))

    def extend_menu(self, menu, pet):
        """右鍵選單（每次打開都重建，所以內容是最新的）"""
        menu.addSection("📊 Claude 用量")
        self._fill(menu)

    def attach_tray(self, tray, menu):
        """系統匣：提示文字顯示用量、選單加入 Claude 用量子選單"""
        self.tray = tray
        sub = menu.addMenu("📊  Claude 用量")
        sub.aboutToShow.connect(lambda: (sub.clear(), self._fill(sub)))
        tray.setToolTip(cu.tooltip(self.data, datetime.now(timezone.utc), self.err))
