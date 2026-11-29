# Windows 安裝：每 5 分鐘把 Claude Code 用量匯出到 iCloud（給 iPhone Scriptable 小工具）
# 用法（在 claude-usage-widget 資料夾）：
#   powershell -ExecutionPolicy Bypass -File windows\install.ps1
$ErrorActionPreference = "Stop"
$Root    = Split-Path -Parent $PSScriptRoot
$AppDir  = Join-Path $env:USERPROFILE ".claude\token-usage"
$Task    = "ClaudeUsageWidgetExport"

# 找 iCloud Drive 裡的 Scriptable 資料夾（不同版本的 iCloud for Windows 名稱可能不同）
$ICloud = $null
foreach ($base in @((Join-Path $env:USERPROFILE "iCloudDrive"), (Join-Path $env:USERPROFILE "iCloud Drive"))) {
  foreach ($name in @("iCloud~dk~simonbs~Scriptable", "Scriptable")) {
    $c = Join-Path $base $name
    if (Test-Path $c) { $ICloud = $c; break }
  }
  if ($ICloud) { break }
}
if (-not $ICloud) {
  Write-Host "找不到 iCloud Drive 裡的 Scriptable 資料夾" -ForegroundColor Red
  Write-Host "請確認：1) 已安裝 iCloud for Windows 並開啟 iCloud Drive  2) iPhone 已打開過一次 Scriptable  3) 等幾分鐘讓資料夾同步下來"
  exit 1
}

# 找 Python（優先用 pythonw，執行時不會跳出黑色視窗）
$py = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command python.exe -ErrorAction SilentlyContinue).Source }
if (-not $py -or $py -like "*WindowsApps*") {
  Write-Host "找不到 Python。請到 https://www.python.org/downloads/ 安裝（勾選 Add python.exe to PATH）" -ForegroundColor Red
  exit 1
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Write-Host "⚠️ 找不到 claude 指令，額度（5 小時/每週）將無法讀取，只會顯示 token 用量。" -ForegroundColor Yellow
}

New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
Copy-Item (Join-Path $Root "exporter\export_usage.py") $AppDir -Force
Copy-Item (Join-Path $Root "ios\Claude用量.js") $ICloud -Force

$Script = Join-Path $AppDir "export_usage.py"
$Action = New-ScheduledTaskAction -Execute $py -Argument "`"$Script`" `"$ICloud`"" -WorkingDirectory $AppDir
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
Register-ScheduledTask -TaskName $Task -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null

# 先跑一次並顯示結果
Write-Host "Scriptable 資料夾：$ICloud"
& ($py -replace "pythonw.exe$", "python.exe") $Script $ICloud
Start-ScheduledTask -TaskName $Task
Write-Host "✅ 安裝完成，每 5 分鐘自動更新。" -ForegroundColor Green
Write-Host "   iPhone：桌面長按 → ＋ → Scriptable → 編輯小工具 → Script 選「Claude用量」"
