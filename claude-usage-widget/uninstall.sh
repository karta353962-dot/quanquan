#!/bin/bash
LABEL="com.claude-usage-widget.export"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
rm -rf "$HOME/.claude/token-usage"
echo "已移除。（iCloud 裡的 claude-usage.json 與腳本請手動刪除）"
