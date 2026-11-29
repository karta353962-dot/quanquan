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

# 找 Python：實際執行一次並取得真正的 python.exe 路徑（WindowsApps 捷徑能用也接受）
$PyExe = $null
foreach ($cand in @("python", "py", "python3")) {
  if (Get-Command $cand -ErrorAction SilentlyContinue) {
    try {
      $out = & $cand -c "import sys; print(sys.executable) if sys.version_info >= (3, 8) else None" 2>$null
      if ($LASTEXITCODE -eq 0 -and $out -and (Test-Path $out.Trim())) { $PyExe = $out.Trim(); break }
    } catch {}
  }
}
if (-not $PyExe) {
  Write-Host "找不到可用的 Python 3。請執行：winget install Python.Python.3.12" -ForegroundColor Red
  exit 1
}
Write-Host "Python：$PyExe"

if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Write-Host "⚠️ 找不到 claude 指令，額度（5 小時/每週）將無法讀取，只會顯示 token 用量。" -ForegroundColor Yellow
}

New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
Copy-Item (Join-Path $Root "exporter\export_usage.py") $AppDir -Force
Copy-Item (Join-Path $Root "ios\Claude用量.js") $ICloud -Force

$Script = Join-Path $AppDir "export_usage.py"
# 背景執行不跳黑色視窗：有 pythonw.exe 就用它，沒有就用 VBScript 隱藏視窗啟動 python.exe
$PyW = Join-Path (Split-Path $PyExe) "pythonw.exe"
if (Test-Path $PyW) {
  $Action = New-ScheduledTaskAction -Execute $PyW -Argument "`"$Script`" `"$ICloud`"" -WorkingDirectory $AppDir
} else {
  $Vbs = Join-Path $AppDir "run-hidden.vbs"
  $Cmd = '""' + $PyExe + '"" ""' + $Script + '"" ""' + $ICloud + '""'
  Set-Content -Path $Vbs -Encoding Unicode -Value "CreateObject(""WScript.Shell"").Run ""$Cmd"", 0, True"
  $Action = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "`"$Vbs`"" -WorkingDirectory $AppDir
}
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
Register-ScheduledTask -TaskName $Task -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null

# 先跑一次並顯示結果
Write-Host "Scriptable 資料夾：$ICloud"
& $PyExe $Script $ICloud
Start-ScheduledTask -TaskName $Task
Write-Host "✅ 安裝完成，每 5 分鐘自動更新。" -ForegroundColor Green
Write-Host "   iPhone：桌面長按 → ＋ → Scriptable → 編輯小工具 → Script 選「Claude用量」"
