#!/usr/bin/env python3
"""Export Claude Code usage to a JSON file that an iPhone Scriptable widget reads.

Data sources (all local, no credentials are read):
  * ~/.claude/projects/**/*.jsonl   Claude Code transcripts (token usage only)
  * `claude -p /usage`              plan limits (5-hour session / weekly)

Output: claude-usage.json in the Scriptable iCloud folder
(override with USAGE_WIDGET_DIR).
"""
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

HOME = os.path.expanduser("~")
PROJECTS = os.environ.get("CLAUDE_PROJECTS_DIR", os.path.join(HOME, ".claude", "projects"))
IS_WINDOWS = sys.platform.startswith("win")
if IS_WINDOWS:
    # iCloud for Windows syncs app folders under %USERPROFILE%\\iCloudDrive
    DEFAULT_OUT = os.path.join(HOME, "iCloudDrive", "iCloud~dk~simonbs~Scriptable")
else:
    DEFAULT_OUT = os.path.join(HOME, "Library", "Mobile Documents", "iCloud~dk~simonbs~Scriptable", "Documents")
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("USAGE_WIDGET_DIR", DEFAULT_OUT)
# 每台電腦寫自己的檔案，多台電腦不會互相覆寫（iCloud 衝突副本的主因）；iPhone 小工具會自動合併
MACHINE = re.sub(r"[^A-Za-z0-9_.-]", "_", os.environ.get("CLAUDE_USAGE_MACHINE") or os.environ.get("COMPUTERNAME")
                 or socket.gethostname() or "pc")[:40] or "pc"
OUT_FILE = os.path.join(OUT_DIR, f"claude-usage-{MACHINE}.json")
# 兩個檔案輪流寫（每次寫比較舊的那個）：覆寫瞬間檔案會先被清空，iCloud 若剛好上傳，手機會拿到不完整的檔案；
# 輪流寫可保證任何時候至少有一個完整的檔案，iPhone 小工具會挑最新、能讀的那個
OUT_SLOTS = [OUT_FILE, os.path.join(OUT_DIR, f"claude-usage-{MACHINE}.b.json")]
LEGACY_RE = re.compile(r"^claude-usage( \d+)?\.json(\.tmp)?$")                 # 舊版單一檔案與它的衝突副本
OWN_CONFLICT_RE = re.compile(r"^claude-usage-" + re.escape(MACHINE) + r"(\.b)? \d+\.json$")
DAYS = 30

# USD per million tokens (input, output, cache write 5m, cache read). Rough API-equivalent estimate.
PRICES = {
    "opus": (5.0, 25.0, 6.25, 0.50),
    "sonnet": (3.0, 15.0, 3.75, 0.30),
    "haiku": (1.0, 5.0, 1.25, 0.10),
}


def price_for(model):
    m = (model or "").lower()
    for key, p in PRICES.items():
        if key in m:
            return p
    return PRICES["sonnet"]


def empty():
    return {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0, "replies": 0, "cost": 0.0}


def add(bucket, u, cost):
    bucket["input"] += u["input"]
    bucket["output"] += u["output"]
    bucket["cache_write"] += u["cache_write"]
    bucket["cache_read"] += u["cache_read"]
    bucket["replies"] += 1
    bucket["cost"] += cost


def total(b):
    return b["input"] + b["output"] + b["cache_write"] + b["cache_read"]


def parse_ts(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def collect():
    now = datetime.now(timezone.utc).astimezone()
    since = now - timedelta(days=DAYS)
    cutoff = since.timestamp()
    seen = set()
    daily = defaultdict(empty)
    models = defaultdict(empty)
    projects = defaultdict(empty)
    hours = [0] * 24
    last5h = empty()

    for path in glob.glob(os.path.join(PROJECTS, "**", "*.jsonl"), recursive=True):
        try:
            if os.path.getmtime(path) < cutoff:
                continue
            project = os.path.basename(os.path.dirname(path))
            with open(path, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if '"usage"' not in line:
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if row.get("type") != "assistant":
                        continue
                    msg = row.get("message") or {}
                    usage = msg.get("usage")
                    if not usage:
                        continue
                    # One reply can be split across several lines: dedup by message id + request id.
                    key = (msg.get("id"), row.get("requestId"))
                    if key[0] and key in seen:
                        continue
                    seen.add(key)
                    ts = parse_ts(row.get("timestamp", ""))
                    if not ts or ts < since:
                        continue
                    ts = ts.astimezone()
                    u = {
                        "input": usage.get("input_tokens", 0) or 0,
                        "output": usage.get("output_tokens", 0) or 0,
                        "cache_write": usage.get("cache_creation_input_tokens", 0) or 0,
                        "cache_read": usage.get("cache_read_input_tokens", 0) or 0,
                    }
                    model = msg.get("model") or "unknown"
                    if model == "<synthetic>":
                        continue
                    pi, po, pw, pr = price_for(model)
                    cost = (u["input"] * pi + u["output"] * po + u["cache_write"] * pw + u["cache_read"] * pr) / 1e6
                    add(daily[ts.strftime("%Y-%m-%d")], u, cost)
                    add(models[model], u, cost)
                    add(projects[project], u, cost)
                    hours[ts.hour] += total(u)
                    if ts >= now - timedelta(hours=5):
                        add(last5h, u, cost)
        except OSError:
            continue

    days = []
    for i in range(DAYS - 1, -1, -1):
        d = (now - timedelta(days=i)).strftime("%Y-%m-%d")
        b = daily.get(d, empty())
        days.append({"date": d, "tokens": total(b), "output": b["output"],
                     "replies": b["replies"], "cost": round(b["cost"], 4)})

    sum30 = empty()
    for b in daily.values():
        for k in sum30:
            sum30[k] += b[k]
    today = daily.get(now.strftime("%Y-%m-%d"), empty())

    def top(d, n=5):
        items = sorted(d.items(), key=lambda kv: total(kv[1]), reverse=True)[:n]
        return [{"name": k, "tokens": total(v), "cost": round(v["cost"], 2)} for k, v in items]

    def summary(b):
        return {**{k: b[k] for k in ("input", "output", "cache_write", "cache_read", "replies")},
                "tokens": total(b), "cost": round(b["cost"], 2)}

    return {
        "today": summary(today),
        "last5h": summary(last5h),
        "last30": summary(sum30),
        "daily": days,
        "models": top(models),
        "projects": [{**p, "name": re.sub(r"^-", "", p["name"]).split("-")[-1] or p["name"]} for p in top(projects)],
        "hours": hours,
    }


LIMIT_RE = re.compile(r"Current (session|week)[^\n]*?(\d+(?:\.\d+)?)%\s*used(?:[^\n]*?[Rr]esets?\s*([^\n]+))?")
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def _tz_from_label(label):
    """'(Etc/GMT-8)' -> UTC+8. Named zones use zoneinfo when available (Windows may lack tzdata)."""
    g = re.match(r"Etc/GMT([+-])(\d{1,2})$", label, re.I)
    if g:
        sign = 1 if g.group(1) == "-" else -1  # Etc/GMT-8 means UTC+8
        return timezone(timedelta(hours=sign * int(g.group(2))))
    if label.upper() in ("UTC", "GMT", "ETC/UTC", "ETC/GMT"):
        return timezone.utc
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(label)
    except Exception:
        return None


def parse_reset(text, now):
    """'Nov 29, 4:50pm (Etc/GMT-8)' / '3pm (Asia/Taipei)' / 'Dec 2, 2am' -> ISO 8601 with offset."""
    if not text:
        return None
    m = re.search(r"\(([^)]+)\)", text)
    tz = _tz_from_label(m.group(1).strip()) if m else None
    if tz is None:
        tz = now.astimezone().tzinfo
    body = re.sub(r"\([^)]*\)", " ", text)
    tm = re.search(r"(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?", body, re.I)
    if not tm:
        return None
    hour = int(tm.group(1)) % 12 + (12 if tm.group(3).lower() == "p" else 0)
    minute = int(tm.group(2) or 0)
    ref = now.astimezone(tz)
    dm = re.search(r"\b([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})\b", body)
    try:
        if dm and dm.group(1).lower() in MONTHS:
            out = ref.replace(month=MONTHS[dm.group(1).lower()], day=int(dm.group(2)),
                              hour=hour, minute=minute, second=0, microsecond=0)
            if out < ref - timedelta(days=2):  # e.g. "Jan 2" seen on Dec 30 -> next year
                out = out.replace(year=out.year + 1)
        else:
            out = ref.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if out < ref - timedelta(minutes=1):  # time-only and already past -> tomorrow
                out += timedelta(days=1)
    except ValueError:
        return None
    return out.isoformat()


def read_limits():
    """Ask the official CLI for plan limits. Claude Code handles its own auth.
    Returns None when the CLI could not be run (so the caller can keep the last known values)."""
    if os.environ.get("USAGE_SKIP_LIMITS"):
        return None
    workdir = os.path.join(HOME, ".claude", "token-usage")
    os.makedirs(workdir, exist_ok=True)
    exe = shutil.which("claude")  # finds claude.cmd / claude.exe on Windows too
    if not exe:
        return None
    extra = {"creationflags": 0x08000000} if IS_WINDOWS else {}  # CREATE_NO_WINDOW
    try:
        out = subprocess.run(
            [exe, "-p", "/usage", "--no-session-persistence"],
            cwd=workdir, capture_output=True, text=True, encoding="utf-8",
            errors="ignore", timeout=90, **extra,
        ).stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return None
    now = datetime.now(timezone.utc)
    limits = []
    for m in LIMIT_RE.finditer(out):
        kind, pct, resets = m.group(1), float(m.group(2)), (m.group(3) or "").strip()
        # Keep only the first weekly line (all models); skip per-model duplicates.
        if any(l["kind"] == kind for l in limits):
            continue
        limits.append({
            "kind": kind,
            "label": "5 小時" if kind == "session" else "每週",
            "percent": int(pct) if pct.is_integer() else pct,
            "resets": resets,
            "resets_at": parse_reset(resets, now),
        })
    return limits or None


def previous_output():
    best = {}
    for p in OUT_SLOTS + [os.path.join(OUT_DIR, "claude-usage.json")]:
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and str(d.get("generated", "")) > str(best.get("generated", "")):
                best = d
        except (OSError, ValueError):
            continue
    return best


def pick_slot():
    """回傳比較舊（或還不存在）的那個檔案"""
    def age(p):
        try:
            return os.path.getmtime(p)
        except OSError:
            return -1
    return min(OUT_SLOTS, key=age)


def cleanup_old(max_age_hours=2):
    """刪掉 iCloud 資料夾裡超過 2 小時的舊版檔案、衝突副本與暫存檔（只動自己這套程式產生的檔名）。"""
    try:
        names = os.listdir(OUT_DIR)
    except OSError:
        return
    cutoff = datetime.now().timestamp() - max_age_hours * 3600
    for n in names:
        if LEGACY_RE.match(n) or OWN_CONFLICT_RE.match(n) or n == os.path.basename(OUT_FILE) + ".tmp":
            p = os.path.join(OUT_DIR, n)
            try:
                if os.path.getmtime(p) < cutoff:
                    os.remove(p)
            except OSError:
                pass


# ---- 網路同步（選用）：同一份 JSON 也上傳到 GitHub 私人 Gist，iPhone 小工具直接用網路讀，不受 iCloud 背景同步影響
GIST_CONF = os.path.join(HOME, ".claude", "token-usage", "gist.json")


def gist_conf():
    try:
        with open(GIST_CONF, encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) and c.get("token") else None
    except (OSError, ValueError):
        return None


def gist_api(method, url, token, body=None):
    import urllib.request
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode("utf-8") if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "claude-usage-widget", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def gist_prepare(conf):
    """確保 Gist 存在，回傳 (gist_id, owner)。第一次會自動建立一個私人（secret）Gist 並記下 id。"""
    gid, owner = conf.get("gist_id"), conf.get("owner")
    if gid and owner:
        return gid, owner
    fname = os.path.basename(OUT_FILE)
    g = gist_api("POST", "https://api.github.com/gists", conf["token"], {
        "description": "Claude usage widget data", "public": False, "files": {fname: {"content": "{}"}}})
    conf["gist_id"], conf["owner"] = g["id"], g["owner"]["login"]
    try:
        with open(GIST_CONF, "w", encoding="utf-8") as f:
            json.dump(conf, f)
    except OSError:
        pass
    return conf["gist_id"], conf["owner"]


def remote_info(gid, owner):
    fname = os.path.basename(OUT_FILE)
    return {"raw": f"https://gist.githubusercontent.com/{owner}/{gid}/raw/{fname}",
            "api": f"https://api.github.com/gists/{gid}"}


def main():
    data = collect()
    now = datetime.now(timezone.utc).isoformat()
    limits = read_limits()
    if limits is not None:
        data["limits"], data["limits_fetched"], data["limits_stale"] = limits, now, False
    else:
        # CLI unavailable this round: keep the last known limits and say so, never pretend 0%.
        prev = previous_output()
        data["limits"] = prev.get("limits") or []
        data["limits_fetched"] = prev.get("limits_fetched")
        data["limits_stale"] = bool(data["limits"])
    data["schema"] = 3
    data["machine"] = MACHINE
    data["generated"] = now
    conf, gist = gist_conf(), None
    if conf:
        try:
            gist = gist_prepare(conf)
            data["remote"] = remote_info(*gist)
        except Exception as e:  # 網路斷線、token 失效：照常寫 iCloud
            print(f"gist setup failed: {e}")
    os.makedirs(OUT_DIR, exist_ok=True)
    # 直接覆寫同一個檔案（不用「暫存檔再改名」）：iCloud for Windows 對改名替換很容易產生衝突副本
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    target = pick_slot()
    with open(target, "w", encoding="utf-8") as f:
        f.write(text)
    cleanup_old()
    # 本機副本：給電腦桌面小視窗讀取，不經過 iCloud
    local_dir = os.path.join(HOME, ".claude", "token-usage")
    local_file = os.path.join(local_dir, "claude-usage.json")
    if os.path.abspath(local_file) != os.path.abspath(OUT_FILE):
        try:
            os.makedirs(local_dir, exist_ok=True)
            with open(local_file + ".tmp", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(local_file + ".tmp", local_file)
        except OSError:
            pass
    if gist:
        try:
            gist_api("PATCH", f"https://api.github.com/gists/{gist[0]}", conf["token"],
                     {"files": {os.path.basename(OUT_FILE): {"content": json.dumps(data, ensure_ascii=False)}}})
            print("uploaded gist")
        except Exception as e:
            print(f"gist upload failed: {e}")
    print(f"wrote {target}  today={data['today']['tokens']:,} tokens  limits={len(data['limits'])}"
          f"{' (kept previous)' if data['limits_stale'] else ''}")


if __name__ == "__main__":
    sys.exit(main())
