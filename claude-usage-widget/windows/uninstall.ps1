# 移除 Windows 排程、桌面版與程式（iCloud 裡的 claude-usage.json 與腳本請手動刪除）
Unregister-ScheduledTask -TaskName "ClaudeUsageWidgetExport" -Confirm:$false -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like "*claude_usage_desktop.py*" } |
  ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null }
Remove-Item -Force (Join-Path ([Environment]::GetFolderPath("Startup")) "ClaudeUsageDesktop.vbs") -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force (Join-Path $env:USERPROFILE ".claude\token-usage") -ErrorAction SilentlyContinue
Write-Host "已移除。"
