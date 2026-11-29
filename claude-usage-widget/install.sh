#!/bin/bash
# 安裝：每 5 分鐘匯出一次 Claude Code 用量到 iCloud（Scriptable 資料夾）
set -euo pipefail
cd "$(dirname "$0")"
LABEL="com.claude-usage-widget.export"
APP_DIR="$HOME/.claude/token-usage"
ICLOUD="$HOME/Library/Mobile Documents/iCloud~dk~simonbs~Scriptable/Documents"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
PY="$(command -v python3)"
CLAUDE_BIN="$(command -v claude || true)"

[ -d "$ICLOUD" ] || { echo "找不到 Scriptable 的 iCloud 資料夾，請先在 iPhone 安裝 Scriptable 並開啟 iCloud Drive。"; exit 1; }
[ -n "$CLAUDE_BIN" ] || echo "⚠️ 找不到 claude 指令，額度（5 小時/每週）將無法讀取。"

mkdir -p "$APP_DIR" "$HOME/Library/LaunchAgents"
cp exporter/export_usage.py "$APP_DIR/"
cp "ios/Claude用量.js" "$ICLOUD/"

cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$PY</string><string>$APP_DIR/export_usage.py</string></array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>$(dirname "${CLAUDE_BIN:-/usr/local/bin/claude}"):/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string></dict>
  <key>StartInterval</key><integer>300</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$APP_DIR/export.log</string>
  <key>StandardErrorPath</key><string>$APP_DIR/export.log</string>
</dict></plist>
PL

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "✅ 安裝完成。紀錄檔：$APP_DIR/export.log"
echo "   iPhone：桌面長按 → 加入 Scriptable 小工具 → Script 選「Claude用量」"
