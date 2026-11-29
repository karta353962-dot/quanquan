# Claude 用量小工具（iPhone 桌面 Widget）

在 iPhone 桌面／鎖定畫面顯示 Claude Code 的用量：5 小時額度、每週額度、今日 tokens、近 30 天趨勢、各模型用量、API 等值費用。

```
Mac (launchd 每 5 分鐘)                      iPhone (Scriptable)
export_usage.py ──► iCloud Drive/Scriptable/claude-usage.json ──► Claude用量.js widget
  ├ 讀 ~/.claude/projects/**/*.jsonl（只讀 token 數字，不讀對話內容）
  └ 執行 `claude -p /usage` 取得額度百分比（不碰任何憑證）
```

資料只存在你自己的 iCloud，不經過任何第三方伺服器。

## 需求
- Mac：已安裝並登入 Claude Code（`claude`）、Python 3、iCloud Drive 開啟
- iPhone：App Store 安裝 [Scriptable](https://scriptable.app)，iCloud Drive 開啟

## 安裝
1. iPhone 先打開一次 Scriptable（讓 iCloud 建立資料夾）。
2. Mac：
   ```bash
   cd claude-usage-widget
   ./install.sh
   ```
3. iPhone 桌面長按 → ＋ → Scriptable → 選小／中／大尺寸 → 編輯小工具 → Script 選「Claude用量」。
   鎖定畫面也可以加（圓形顯示 5 小時額度百分比）。

手動立即更新一次：`launchctl kickstart -k gui/$(id -u)/com.claude-usage-widget.export`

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
USAGE_SKIP_LIMITS=1 USAGE_WIDGET_DIR=/tmp/out python3 mac/export_usage.py
```

## 注意
- 費用是依公開 API 價格估算的「等值」，不是實際帳單。
- 額度數字解析 `claude -p /usage` 的文字輸出，Claude Code 改版時可能需要調整 `LIMIT_RE`。
- 不包含 claude.ai 網頁版／桌面 App 聊天的用量。
- Claude Code 預設約 30 天後清除對話紀錄，因此最多統計 30 天。

## 移除
```bash
./uninstall.sh
```
