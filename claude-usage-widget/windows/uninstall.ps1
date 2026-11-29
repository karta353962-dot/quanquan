# 移除 Windows 排程與程式（iCloud 裡的 claude-usage.json 與腳本請手動刪除）
Unregister-ScheduledTask -TaskName "ClaudeUsageWidgetExport" -Confirm:$false -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force (Join-Path $env:USERPROFILE ".claude\token-usage") -ErrorAction SilentlyContinue
Write-Host "已移除。"
