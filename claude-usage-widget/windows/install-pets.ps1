# 讓「QQ & 哆哆」桌面寵物顯示 Claude 用量
# 用法（在 claude-usage-widget 資料夾）：
#   powershell -ExecutionPolicy Bypass -File windows\install-pets.ps1
#   powershell -ExecutionPolicy Bypass -File windows\install-pets.ps1 -PetDir "D:\我的寵物"   # 指定原本的資料夾
param([string]$PetDir = "")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Src  = Join-Path $Root "desktop"

# 1. Python
$PyExe = $null
foreach ($cand in @("python", "py", "python3")) {
  if (Get-Command $cand -ErrorAction SilentlyContinue) {
    try {
      $out = & $cand -c "import sys; print(sys.executable) if sys.version_info >= (3, 8) else None" 2>$null
      if ($LASTEXITCODE -eq 0 -and $out -and (Test-Path $out.Trim())) { $PyExe = $out.Trim(); break }
    } catch {}
  }
}
if (-not $PyExe) { Write-Host "找不到 Python 3" -ForegroundColor Red; exit 1 }
Write-Host "Python：$PyExe"
Write-Host "安裝／確認套件 PySide6、Pillow…"
& $PyExe -m pip install --user --quiet --disable-pip-version-check PySide6 pillow
& $PyExe -c "import PySide6, PIL" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "PySide6 或 Pillow 安裝失敗，請確認網路後重試。" -ForegroundColor Red; exit 1 }

# 2. 找原本的寵物資料夾：優先選「旁邊有 sprites 圖片資料夾」的那份，否則圖片會變成內建畫的狗
if (-not $PetDir) {
  $all = Get-ChildItem -Path $env:USERPROFILE -Filter "desktop_pets.py" -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notmatch "\\AppData\\|\\\.claude\\|claude-usage-widget|quanquan-main" }
  Write-Host "找到的 desktop_pets.py："
  foreach ($f in $all) {
    $sp = Join-Path $f.DirectoryName "sprites"
    $n = if (Test-Path $sp) { (Get-ChildItem $sp -Recurse -Filter *.png -ErrorAction SilentlyContinue).Count } else { 0 }
    Write-Host ("  {0}（sprites 圖片 {1} 張）" -f $f.DirectoryName, $n)
  }
  $withSprites = $all | Where-Object { Test-Path (Join-Path $_.DirectoryName "sprites") } |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
  $found = if ($withSprites) { $withSprites } else { $all | Sort-Object LastWriteTime -Descending | Select-Object -First 1 }
  if ($found) { $PetDir = $found.DirectoryName }
}
if ($PetDir -and -not (Test-Path (Join-Path $PetDir "sprites"))) {
  Write-Host "⚠️ $PetDir 裡沒有 sprites 資料夾，狗狗會用內建畫的樣子。若圖片在別的資料夾，請用 -PetDir 指定那個資料夾。" -ForegroundColor Yellow
}
if (-not $PetDir) {
  $PetDir = Join-Path $env:USERPROFILE "DesktopPets"
  Write-Host "沒找到原本的 desktop_pets.py，改裝在 $PetDir（沒有 sprites 圖片時會用內建畫的狗）" -ForegroundColor Yellow
}
New-Item -ItemType Directory -Force -Path $PetDir | Out-Null
Write-Host "寵物資料夾：$PetDir"

# 3. 先關掉正在執行的寵物與麻糬版小工具
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like "*desktop_pets.py*" -or $_.CommandLine -like "*claude_usage_desktop.py*" } |
  ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null }
Start-Sleep -Milliseconds 800
$oldStartup = Join-Path ([Environment]::GetFolderPath("Startup")) "ClaudeUsageDesktop.vbs"
if (Test-Path $oldStartup) { Remove-Item $oldStartup -Force; Write-Host "已取消麻糬版的開機啟動（改用 QQ & 哆哆）" }

# 4. 備份原檔，放入新版
$orig = Join-Path $PetDir "desktop_pets.py"
$backup = Join-Path $PetDir "desktop_pets.before-claude.py"
if ((Test-Path $orig) -and -not (Test-Path $backup)) { Copy-Item $orig $backup; Write-Host "原檔已備份：$backup" }
foreach ($f in @("desktop_pets.py", "claude_pets_usage.py", "claude_usage_desktop.py")) {
  Copy-Item (Join-Path $Src $f) (Join-Path $PetDir $f) -Force
}

# 5. 開機自動啟動＋立即啟動
Push-Location $PetDir
& $PyExe (Join-Path $PetDir "desktop_pets.py") --autostart on
$PyW = Join-Path (Split-Path $PyExe) "pythonw.exe"
$Runner = if (Test-Path $PyW) { $PyW } else { $PyExe }
Start-Process -FilePath $Runner -ArgumentList "`"$(Join-Path $PetDir 'desktop_pets.py')`"" -WorkingDirectory $PetDir -WindowStyle Hidden
Pop-Location
Write-Host "✅ 完成！QQ & 哆哆 會出現在工作列上方。" -ForegroundColor Green
Write-Host "   滑鼠停在狗狗身上：看 Claude 用量　右鍵狗狗／系統匣：『📊 Claude 用量』選單（提醒間隔等）"
Write-Host "   想還原原本的版本：把 desktop_pets.before-claude.py 改回 desktop_pets.py"
