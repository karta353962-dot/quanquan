# Claude 用量小工具（iPhone Widget）

在 iPhone 主畫面與鎖定畫面顯示 Claude 的 **5 小時額度、每週額度、重置時間、今日 tokens、近 7／30 天趨勢、模型分布**。
五種獨立風格，同一份 Scriptable 腳本支援所有尺寸。

```
電腦（Windows / Mac，每 5 分鐘）                         iPhone（Scriptable）
exporter/export_usage.py ──► iCloud Drive/Scriptable/claude-usage.json ──► Claude用量.js
  ├ 讀 ~/.claude/projects/**/*.jsonl（只讀 token 數字，不讀對話內容）
  └ 執行 `claude -p /usage` 取得額度與重置時間（不碰任何憑證）
```

資料只存在你自己的 iCloud，不經過第三方伺服器，也沒有額外費用。

---

## 五種風格

| theme | 名稱 | 設計語言 |
|---|---|---|
| `hand`（預設） | 日系繪本手帳 | 和紙方眼背景、手繪飯糰、水彩筆刷進度條、朱紅日期印章、色鉛筆圖表、季節配件 |
| `mochi` | 奶油療癒 | 低飽和奶油漸層、帶嫩芽的麻糬、圓角柔和圓環、角色對話泡泡、膠囊標籤 |
| `pixel` | 復古電子寵物 | 雙層像素外框、24×24 像素寵物、HP／MP 血條與半顆愛心、像素字型、即時回復倒數、RPG 對話框 |
| `ios` | 原生極簡 | 系統字體、同心活動圓環、SF Symbols、原生卡片，資訊可讀性最高，無角色 |
| `glass` | iOS 玻璃 | 極簡版面＋霧面玻璃：漸層與模糊光暈背景、半透明漸層卡片與白色細邊、圓環高光、玻璃邊緣反光（Scriptable 無法透出真正的桌布，為模擬質感） |

角色（hand／mochi／pixel）依「最受限制的額度」改變姿勢與道具：

| 已使用 | 狀態 |
|---|---|
| 0–24% | 開心舉手、星星 |
| 25–49% | 拿鉛筆工作 |
| 50–74% | 喝茶休息 |
| 75–89% | 疲倦冒汗 |
| 90–99% | 趴著等恢復（沙漏） |
| 100% | 蓋被子睡覺 |
| 資料過期／已到重置時間未更新 | 等待更新（沙漏，不會誤判為用完） |
| 無資料 | 問號 |

文案會註明是「5 小時額度」還是「本週額度」快用完。

---

## Parameter 設定

在主畫面長按小工具 →「編輯小工具」→ **Parameter** 欄位。多個設定用逗號分隔，例如：

```
theme=pixel, palette=sakura
theme=ios, display=remaining
theme=glass, palette=sunset
theme=hand, chart=both, season=off
limit=week
```

| 參數 | 可用值 | 預設 | 說明 |
|---|---|---|---|
| `theme` | `hand` `mochi` `pixel` `ios` `glass` | `hand` | 主題（也接受 手繪／可愛／像素／極簡／玻璃） |
| `palette` | pixel：`gb` `cream` `sakura` `midnight` `glacier`<br>ios：`default` `claude` `ocean` `mono`<br>glass：`aurora` `sunset` `ocean` `graphite` `frost`（淺色） | 各主題預設 | 配色 |
| `mode` | `auto` `light` `dark` | `auto` | 外觀（pixel、glass 以配色為準；未指定配色時 `mode=dark` → 午夜紫／石墨，glass 的 `mode=light` → 霜白） |
| `display` | `auto` `used` `remaining` | `auto` | 已用／剩餘；auto＝pixel 顯示剩餘（HP/MP），其他顯示已用。畫面一律標示「已用」或「剩餘」 |
| `mascot` | `on` `off` | `on` | 顯示角色 |
| `season` | `auto` `off` `spring` `summer` `autumn` `winter` `xmas` `newyear` | `auto` | 季節裝飾（hand、mochi） |
| `chart` | `30d` `7d` `both` | `30d` | 大型圖表範圍（`both` 適用 hand 大型） |
| `compact` | `true` `false` | `false` | 精簡模式：隱藏角色與文案 |
| `limit` | `5h` `week` | `5h` | 鎖定畫面圓形顯示哪個額度 |

**舊版參數仍有效**：空白＝日系手帳、`可愛`＝奶油療癒、`像素`＝復古電子寵物。輸入不支援的值會自動使用預設值。

季節自動切換：3–5 月春、6–8 月夏、9–11 月秋、12/18–12/26 聖誕、12/28–1/7 新年、其餘冬。

---

## App 內預覽與設定

在 Scriptable 直接點「Claude用量」執行，會開啟選單：

- 切換主題、配色、尺寸（含鎖定畫面）、外觀、已用／剩餘、季節、圖表、角色、精簡模式
- **測試資料**：正常、25／50／75／90／99%、額度偏低、額度用完、資料過期、iCloud 失敗、JSON 異常、無資料（不會寫入正式資料或快取）
- **複製 Parameter**：把目前設定複製起來，直接貼到小工具
- **檢查更新**：從 GitHub 下載最新版並覆蓋自己

---

## 安裝

### 1. iPhone
1. App Store 安裝 [Scriptable](https://apps.apple.com/app/scriptable/id1405459188)，打開一次，iCloud 雲碟要開啟並允許 Scriptable 使用。
2. Scriptable 右上角 ＋ 新增腳本，貼上下面這段後按 ▶︎（只需第一次，之後用 App 內「檢查更新」）：
   ```js
   const urls = [
     "https://raw.githubusercontent.com/karta353962-dot/quanquan/main/claude-usage-widget/ios/Claude%E7%94%A8%E9%87%8F.js",
     "https://raw.githubusercontent.com/karta353962-dot/quanquan/claude/dazzling-mccarthy-cf664w/claude-usage-widget/ios/Claude%E7%94%A8%E9%87%8F.js",
   ];
   let code = null;
   for (const u of urls) { try { const r = new Request(u); const t = await r.loadString(); if (r.response.statusCode === 200 && t.includes("CLAUDE_USAGE_WIDGET")) { code = t; break; } } catch (e) {} }
   const a = new Alert();
   if (code) { const fm = FileManager.iCloud(); fm.writeString(fm.joinPath(fm.documentsDirectory(), "Claude用量.js"), code); a.title = "安裝完成 ✅"; }
   else a.title = "下載失敗，請確認網路";
   a.addAction("好"); await a.present();
   ```
3. 主畫面長按 → ＋ → Scriptable → 選尺寸 → 編輯小工具 → Script 選「Claude用量」。

### 2. Windows
1. Microsoft Store 安裝 **iCloud**，用與 iPhone 相同的 Apple ID 登入並勾選 iCloud 雲碟。
2. 安裝 [Python](https://www.python.org/downloads/)（勾選 Add python.exe to PATH）與 Claude Code（`irm https://claude.ai/install.ps1 | iex`，並用 Pro／Max 帳號登入）。
3. 下載本專案，在 `claude-usage-widget` 資料夾執行：
   ```powershell
   powershell -ExecutionPolicy Bypass -File windows\install.ps1
   ```
   會建立「工作排程器」工作 `ClaudeUsageWidgetExport`，每 5 分鐘匯出一次。**更新匯出程式時重新執行一次即可。**

### 2'. Mac
```bash
cd claude-usage-widget && ./install.sh
```

---

## 電腦桌面版（Windows）

在電腦上也能看用量，讀同一份資料，不需要 iPhone。三種樣式（右鍵或系統匣選單切換）：

- **桌面寵物**（預設）：會動的麻糬，固定在螢幕角落（右下／左下／右上／左上）或自由拖曳；大小可選小／中／大
  - 表情與動作跟著用量：0–24% 開心跳躍、25–49% 拿筆工作、50–74% 喝茶、75–89% 疲倦冒汗、90–99% 趴著等恢復、100% 蓋被睡覺、資料過期東張西望
  - 滑鼠移上去（或點一下）：顯示 5 小時／每週的**剩餘與已用**、進度條、倒數計時、今日用量
  - 提醒（寵物對話框＋Windows 通知）：定時提醒剩餘量（關閉／30 分／1 小時／2 小時，預設 1 小時）；5 小時額度到 50／75／90／100%、每週到 75／90／100% 各提醒一次；額度恢復時通知
- **透明圓環**：無底色，只有圓環、兩種額度與倒數，白字／黑字可選
- **玻璃卡片**：iOS 玻璃風小卡片

系統匣圖示：圓環＋5 小時已用百分比（綠／黃／橘／紅），滑鼠移上去看詳細，左鍵顯示／收起，右鍵選單。
資料：匯出程式每 5 分鐘寫入本機 `~/.claude/token-usage/claude-usage.json`，桌面版每 30 秒讀取（不經 iCloud）。

### QQ & 哆哆 桌面寵物版

如果你有自己的桌面寵物程式 `desktop_pets.py`（QQ & 哆哆），可以直接讓牠們顯示用量（取代上面的麻糬）：
- 狗狗行為跟著用量：0–24% 活潑亂跑、50–74% 常坐下休息、75–89% 疲倦、90–99% 打盹、100% 兩隻都去睡
- 滑鼠停在狗狗身上：用量資訊卡；右鍵狗狗或系統匣：「📊 Claude 用量」選單（摘要、提醒間隔、門檻提醒、Windows 通知）
- 提醒由狗狗對話泡泡說出來，同時發 Windows 通知
- 原程式只加了幾個掛勾；`claude_pets_usage.py` 不在時照原本執行

```powershell
powershell -ExecutionPolicy Bypass -File windows\install-pets.ps1
```
會自動找到原本的資料夾（保留 sprites 圖片）、備份原檔、關掉麻糬版並設定開機啟動。

安裝（先完成上面的 Windows 匯出安裝；更新匯出程式後重新執行一次 `install.ps1`）：
```powershell
powershell -ExecutionPolicy Bypass -File windows\install-desktop.ps1
```
需要 Python 內建的 tkinter（python.org 版預設就有），腳本會自動安裝 Pillow 與 pystray。
錯誤記錄：`%USERPROFILE%\.claude\token-usage\desktop-error.log`

## 多台電腦

每台電腦寫自己的檔案 `claude-usage-<電腦名稱>.json`，不會互相覆寫（避免 iCloud 產生「claude-usage 2.json」之類的衝突副本）。
iPhone 小工具會讀資料夾裡所有用量檔並合併：額度取最新查到的那份；今日／30 天 tokens、每日趨勢、模型分布為各電腦加總（只加總「今天」有更新的電腦）。
舊版的 `claude-usage.json` 與衝突副本超過 2 小時後由匯出程式自動清除。

## 網路同步（iCloud 在背景讀不到時）

部分 iPhone（尤其重新開機後）小工具在背景刷新時讀不到 iCloud 檔案，會一直顯示「同步中」。這時可以開啟網路同步：電腦每 5 分鐘把同一份資料也上傳到你自己的 GitHub **私人 Gist**，小工具直接用網路讀。

1. 電腦執行 `powershell -ExecutionPolicy Bypass -File windows\setup-sync.ps1`，照指示建立只有 `gist` 權限的 token 並貼上（畫面不顯示，token 只存在電腦的 `%USERPROFILE%\.claude\token-usage\gist.json`）。
2. iPhone 打開 Scriptable 執行一次「Claude用量」，它會從 iCloud 檔案記住網址；之後小工具就會先走網路，iCloud 當備援。
3. 選單「診斷（同步問題）」可以看到每次是從 web 還是 iCloud 讀到的。

私人 Gist 不會出現在搜尋或你的公開頁面，但知道網址的人看得到內容（只有 token 用量與額度百分比）。取消：刪除 `gist.json`，並到 gist.github.com 刪掉那個 Gist。

## 資料與狀態

- **token**：「處理 tokens」＝輸入＋輸出＋快取寫入＋快取讀取的總量，大部分是快取讀取，不等於新生成的文字量；另外分別列出「輸出」與「快取讀取比例」。
- **API 等值費用**：依公開 API 價格估算，**不是訂閱的實際扣款**。
- **額度**：5 小時與每週分開計算，依 `kind` 辨識；缺少的額度顯示「—」，不會當成 0%。超出 0–100 的異常值會校正並提示。
- **重置時間**：電腦端解析成精確時間（含時區、跨日、跨年）；到了重置時間但還沒有新資料時，顯示「已到重置時間，等待更新」，**不會自行歸零**。
- **更新狀態**：剛剛更新／N 分鐘前更新／已 N 分鐘未更新（>30 分）／資料已過期（>2 小時）／本機快取／iCloud 同步失敗／資料格式異常／尚未取得資料。任何錯誤都會保留上一次成功的資料並標示。
- 電腦讀不到額度時（例如 `claude` 未登入），會沿用上一次的額度並標示「額度未更新」。

## 技術限制

- iOS 決定小工具的實際刷新時機，`refreshAfterDate` 只是建議（約 5 分鐘或重置後 1 分鐘）；倒數文字只在重新繪製時更新，像素風的「回復倒數」使用系統計時器，會即時跳動。
- 鎖定畫面由 iOS 轉成單色，所以四種風格在鎖定畫面外觀相同。
- 只統計這台電腦上的 Claude Code token；claude.ai 網頁版／App 的使用會反映在額度百分比，但不在 token 統計中。
- Claude Code 約 30 天後清除對話紀錄，因此最多統計 30 天。

## 移除
- Windows：`powershell -ExecutionPolicy Bypass -File windows\uninstall.ps1`（排程、桌面版、開機啟動一起移除）
- Mac：`./uninstall.sh`
