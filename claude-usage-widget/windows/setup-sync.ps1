# 網路同步設定（選用）：把用量也上傳到 GitHub 私人 Gist，iPhone 小工具直接用網路讀，不受 iCloud 背景同步影響
# 用法（在 claude-usage-widget 資料夾）：
#   powershell -ExecutionPolicy Bypass -File windows\setup-sync.ps1
# 需要一個只有「gist」權限的 GitHub token：
#   https://github.com/settings/tokens/new?scopes=gist&description=claude-usage-widget
# 取消網路同步：刪除 %USERPROFILE%\.claude\token-usage\gist.json
$ErrorActionPreference = "Stop"
$AppDir = Join-Path $env:USERPROFILE ".claude\token-usage"
$Conf   = Join-Path $AppDir "gist.json"
$Task   = "ClaudeUsageWidgetExport"

if (-not (Test-Path (Join-Path $AppDir "export_usage.py"))) {
  Write-Host "請先執行 windows\install.ps1" -ForegroundColor Red
  exit 1
}

Write-Host "請到這個網址建立 token（只勾 gist，到期日可選 No expiration）："
Write-Host "  https://github.com/settings/tokens/new?scopes=gist&description=claude-usage-widget" -ForegroundColor Cyan
Start-Process "https://github.com/settings/tokens/new?scopes=gist&description=claude-usage-widget" -ErrorAction SilentlyContinue
$sec = Read-Host "貼上 token 後按 Enter（畫面不會顯示）" -AsSecureString
$token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)).Trim()
if (-not $token) { Write-Host "沒有輸入 token，已取消。" -ForegroundColor Yellow; exit 1 }

# 先確認 token 可用
try {
  $me = Invoke-RestMethod -Uri "https://api.github.com/user" -Headers @{ Authorization = "Bearer $token"; "User-Agent" = "claude-usage-widget" }
} catch {
  Write-Host "token 無法使用：$($_.Exception.Message)" -ForegroundColor Red
  exit 1
}

# 保留之前建立的 Gist（重設 token 時不會再開新的）
$old = $null
if (Test-Path $Conf) { try { $old = Get-Content $Conf -Raw | ConvertFrom-Json } catch {} }
$obj = [ordered]@{ token = $token }
if ($old -and $old.gist_id -and $old.owner -eq $me.login) { $obj.gist_id = $old.gist_id; $obj.owner = $old.owner }
New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
[IO.File]::WriteAllText($Conf, ($obj | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding $false))
# 只有自己的帳號能讀這個檔案
icacls $Conf /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null

Write-Host "GitHub 帳號：$($me.login)，立即匯出一次…"
Start-ScheduledTask -TaskName $Task
Start-Sleep -Seconds 25
$c = Get-Content $Conf -Raw | ConvertFrom-Json
if ($c.gist_id) {
  Write-Host "✅ 網路同步已開啟（私人 Gist：https://gist.github.com/$($c.owner)/$($c.gist_id)）" -ForegroundColor Green
  Write-Host "   iPhone：打開 Scriptable 執行一次「Claude用量」（讓它從 iCloud 記住網址），之後小工具就會走網路更新。"
} else {
  Write-Host "還沒建立 Gist，可能匯出還在跑。等一分鐘後再看：$Conf" -ForegroundColor Yellow
}
