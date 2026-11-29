# 安裝「Claude 用量」電腦桌面版：系統匣圖示＋桌面小視窗，開機自動啟動
# 用法（在 claude-usage-widget 資料夾）：
#   powershell -ExecutionPolicy Bypass -File windows\install-desktop.ps1
$ErrorActionPreference = "Stop"
$Root   = Split-Path -Parent $PSScriptRoot
$AppDir = Join-Path $env:USERPROFILE ".claude\token-usage"
$Script = Join-Path $AppDir "claude_usage_desktop.py"
$Startup = Join-Path ([Environment]::GetFolderPath("Startup")) "ClaudeUsageDesktop.vbs"

# 1. 找 Python（實際執行取得真正路徑）
$PyExe = $null
foreach ($cand in @("python", "py", "python3")) {
  if (Get-Command $cand -ErrorAction SilentlyContinue) {
    try {
      $out = & $cand -c "import sys; print(sys.executable) if sys.version_info >= (3, 8) else None" 2>$null
      if ($LASTEXITCODE -eq 0 -and $out -and (Test-Path $out.Trim())) { $PyExe = $out.Trim(); break }
    } catch {}
  }
}
if (-not $PyExe) { Write-Host "找不到 Python 3，請先安裝：winget install Python.Python.3.12" -ForegroundColor Red; exit 1 }
Write-Host "Python：$PyExe"
& $PyExe -c "import tkinter" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "這個 Python 沒有 tkinter（視窗元件），請重新安裝 Python 並勾選 tcl/tk。" -ForegroundColor Red; exit 1 }

# 2. 套件：Pillow（必要）、pystray（系統匣）
Write-Host "安裝套件 Pillow、pystray…"
& $PyExe -m pip install --user --quiet --disable-pip-version-check pillow pystray
& $PyExe -c "import PIL" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "Pillow 安裝失敗，請確認網路後重試。" -ForegroundColor Red; exit 1 }
& $PyExe -c "import pystray" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "⚠️ pystray 安裝失敗：仍可使用桌面小視窗，但沒有系統匣圖示。" -ForegroundColor Yellow }

# 3. 複製程式（先結束舊的）
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like "*claude_usage_desktop.py*" } |
  ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null }
New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
Copy-Item (Join-Path $Root "desktop\claude_usage_desktop.py") $Script -Force

# 4. 開機自動啟動（隱藏主控台視窗）
$PyW = Join-Path (Split-Path $PyExe) "pythonw.exe"
$Runner = if (Test-Path $PyW) { $PyW } else { $PyExe }
$Line = 'CreateObject("WScript.Shell").Run """' + $Runner + '"" ""' + $Script + '""", 0, False'
Set-Content -Path $Startup -Value $Line -Encoding Unicode

# 5. 立即啟動
Start-Process "wscript.exe" -ArgumentList "`"$Startup`""
Write-Host "✅ 完成！右下角系統匣會出現 Claude 圓環圖示（可能收在 ^ 裡面），桌面右上角會出現小視窗。" -ForegroundColor Green
Write-Host "   左鍵點圖示：顯示／收起小視窗　右鍵：選單（置頂、深淺色、開機啟動、結束）"
Write-Host "   小視窗可拖曳移動；右上角「–」收起；雙擊開啟 claude.ai 用量頁面"
