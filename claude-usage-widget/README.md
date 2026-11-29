# Claude 用量小工具（iPhone 桌面 Widget）

在 iPhone 桌面／鎖定畫面顯示 Claude Code 的用量：5 小時額度、每週額度、今日 tokens、近 30 天趨勢、各模型用量、API 等值費用。

```
電腦（Windows 或 Mac，每 5 分鐘）              iPhone (Scriptable)
export_usage.py ──► iCloud Drive/Scriptable/claude-usage.json ──► Claude用量.js widget
  ├ 讀 ~/.claude/projects/**/*.jsonl（只讀 token 數字，不讀對話內容）
  └ 執行 `claude -p /usage` 取得額度百分比（不碰任何憑證）
```

資料只存在你自己的 iCloud，不經過任何第三方伺服器。

## 需求
- iPhone：App Store 安裝 [Scriptable](https://apps.apple.com/app/scriptable/id1405459188)，iCloud Drive 開啟，**先打開一次 Scriptable**
- 電腦：已安裝並登入 Claude Code（`claude`）、Python 3、iCloud Drive（與 iPhone 同一個 Apple ID）

## 安裝（Windows）
1. 安裝 [iCloud for Windows](https://apps.microsoft.com/detail/9pktq5699m62)（Microsoft Store），登入並勾選 **iCloud Drive**。
   確認檔案總管裡有 `C:\Users\你的名字\iCloudDrive\iCloud~dk~simonbs~Scriptable` 資料夾。
2. 安裝 [Python](https://www.python.org/downloads/)（安裝時勾選 **Add python.exe to PATH**）。
3. 下載這個資料夾，在裡面按右鍵「在終端機中開啟」，執行：
   ```powershell
   powershell -ExecutionPolicy Bypass -File windows\install.ps1
   ```
   會建立「工作排程器」工作 `ClaudeUsageWidgetExport`，每 5 分鐘更新一次（電腦要開著）。

## 安裝（Mac）
```bash
cd claude-usage-widget
./install.sh
```

## 加到 iPhone 桌面
1. iPhone 桌面長按 → ＋ → Scriptable → 選小／中／大尺寸 → 編輯小工具 → Script 選「Claude用量」。
   鎖定畫面也可以加（圓形顯示 5 小時額度百分比）。

Mac 手動立即更新一次：`launchctl kickstart -k gui/$(id -u)/com.claude-usage-widget.export`

## 風格
在小工具設定的「Parameter」欄位切換：

| Parameter | 風格 |
|---|---|
| （空白） | **日系手繪風**：和紙方眼背景、手繪飯糰、水彩圓環、日期印章、便利貼 |
| `可愛` | 可愛風：粉色漸層、麻糬小幫手 |
| `像素` | 像素遊戲風：液晶配色、HP／MP 血條 |

小幫手的表情會依額度變化：充足 → 開心、過半 → 普通、剩不到 20% → 冒汗、電腦超過 1 小時沒更新 → 睡覺。

## 尺寸內容
| 尺寸 | 內容 |
|---|---|
| 小 | 5 小時額度圓環 |
| 中 | 5 小時＋每週額度圓環、今日 tokens、近 14 天長條圖 |
| 大 | 中尺寸內容＋近 30 天統計、快取命中率、API 等值費用、前三名模型 |
| 鎖定畫面 | 圓形／矩形／單行 |

Siri：對 Siri 說「Claude用量」會念出今天用量與額度。

## 本機測試（不需要 Mac）
```bash
USAGE_SKIP_LIMITS=1 USAGE_WIDGET_DIR=/tmp/out python3 exporter/export_usage.py
```

## 注意
- 費用是依公開 API 價格估算的「等值」，不是實際帳單。
- 額度數字解析 `claude -p /usage` 的文字輸出，Claude Code 改版時可能需要調整 `LIMIT_RE`。
- **額度圓環**（5 小時／每週）是整個帳號共用的，所以 claude.ai 網頁版、手機 App 的使用也會反映在百分比上。
- **token 數字**只統計這台電腦上的 Claude Code；網頁版、手機 App、雲端 Claude Code 的 token 不會算進去。
- 額度需要用 Pro／Max 訂閱帳號登入 `claude`；用 API key 登入時讀不到，小工具會改顯示今日 tokens。
- Claude Code 預設約 30 天後清除對話紀錄，因此最多統計 30 天。

## 移除
- Windows：`powershell -ExecutionPolicy Bypass -File windows\uninstall.ps1`
- Mac：`./uninstall.sh`
