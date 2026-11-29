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
OUT_FILE = os.path.join(OUT_DIR, "claude-usage.json")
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


LIMIT_RE = re.compile(r"Current (session|week)[^\n]*?(\d+)%\s*used(?:[^\n]*?[Rr]esets\s*([^\n]+))?")


def read_limits():
    """Ask the official CLI for plan limits. Claude Code handles its own auth."""
    if os.environ.get("USAGE_SKIP_LIMITS"):
        return []
    workdir = os.path.join(HOME, ".claude", "token-usage")
    os.makedirs(workdir, exist_ok=True)
    exe = shutil.which("claude")  # finds claude.cmd / claude.exe on Windows too
    if not exe:
        return []
    extra = {"creationflags": 0x08000000} if IS_WINDOWS else {}  # CREATE_NO_WINDOW
    try:
        out = subprocess.run(
            [exe, "-p", "/usage", "--no-session-persistence"],
            cwd=workdir, capture_output=True, text=True, encoding="utf-8",
            errors="ignore", timeout=90, **extra,
        ).stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return []
    limits = []
    for m in LIMIT_RE.finditer(out):
        kind, pct, resets = m.group(1), int(m.group(2)), (m.group(3) or "").strip()
        label = "5 小時" if kind == "session" else "每週"
        # Keep only the first weekly line (all models); skip per-model duplicates.
        if any(l["kind"] == kind for l in limits):
            continue
        limits.append({"kind": kind, "label": label, "percent": pct, "resets": resets})
    return limits


def main():
    data = collect()
    data["limits"] = read_limits()
    data["generated"] = datetime.now(timezone.utc).isoformat()
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = OUT_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT_FILE)
    print(f"wrote {OUT_FILE}  today={data['today']['tokens']:,} tokens  limits={len(data['limits'])}")


if __name__ == "__main__":
    sys.exit(main())
