# 澳門註冊心理治療師執業地址分布地圖

一個純靜態網頁應用，在地圖上展示澳門註冊心理治療師的執業地點分布，幫助市民查找心理治療資源。

資料來源為**澳門特別行政區政府衛生局 — 從事私人醫務活動專業人員名冊**，全自動採集 + 人工校驗座標。

## ✨ 功能

- 🗺️ **互動地圖**：MapLibre + OpenStreetMap 顯示所有執業地點，依機構類型配色（免地圖 API key）
- 🔍 **即時關鍵字搜尋**：依治療師姓名、機構名稱、地址即時篩選；桌面版 ⌘K／Ctrl+K 開啟 Spotlight 搜尋（↑↓ 選取、Enter 定位）
- 🏷️ **分類篩選**：依機構類型（醫院／醫療中心／心理中心／社服機構等）篩選
- ⏰ **時段篩選**：「現在營業」「週末開診」「夜間開診」一鍵篩選，列表顯示「營業中」徽章
- 📍 **附近優先**：一鍵以自身位置排序，顯示步行距離（自動處理 GCJ-02 座標偏移）
- 🔗 **深連結分享**：`#loc=<id>` 直達特定機構，詳情面板一鍵複製分享連結（轉介場景）
- 📋 **地點詳情**：點擊查看機構資訊、電話（可直撥）、診症時間、該處所有心理治療師
- 🧭 **一鍵導航**：整合高德／Google 地圖 App 喚醒
- 📱 **響應式設計 + PWA**：手機、平板、桌面皆適用；支援離線快取與安裝到主畫面
- ☎️ **官方求助資源**：自我心理狀態快測、明愛生命熱線、社工局心理熱線常駐入口
- 🌐 **三語介面**：繁體中文／葡文／英文一鍵切換（資料維持中文原文）
- ♿ **鍵盤可及性**：列表全程可 Tab / Enter 操作，focus 有明確外框

## 🚀 快速開始

### 前置需求

- Node.js 18+
- Python 3.10+（僅資料採集需要）
- （僅資料採集需要）一個 [高德開放平台](https://lbs.amap.com/dev/) 帳號的 Web 服務 key，前端地圖本身**不需要任何 API key**

### 安裝與本地運行

```bash
npm install
npm run dev
```

開啟 <http://localhost:5173>

```bash
npm test   # 單元測試（診時解析、座標轉換、資料索引、代理驗證）
```

### 地圖 API Key

**前端不需要任何 key** — 底圖為 MapLibre GL + OSM/CARTO 免費瓦片。

僅**資料採集腳本**（geocoding）需要高德 **Web 服務 key**：
- 至 [高德開放平台](https://lbs.amap.com/dev/) 建立「Web服務」類型應用
- 本機：`export AMAP_WEB_KEY=你的key`；CI：設定 GitHub Secrets 的 `AMAP_WEB_KEY`

## 📊 資料更新

資料採集流程詳見 [docs/data-sources.md](docs/data-sources.md)。簡言之：

```bash
# 採集依賴（建議用虛擬環境）
python3 -m venv .venv && source .venv/bin/activate
pip install playwright requests beautifulsoup4 lxml
python -m playwright install chromium
export AMAP_WEB_KEY=你的key   # 高德 Web 服務 key，用於 geocoding

# 一鍵採集流程（本機執行）
python3 scripts/scrape.py        # 從衛生局官方名冊抓取 → raw.json
python3 scripts/geocode.py --fill-gaps   # 只補新地址的座標 → geocoded.json
python3 scripts/build_data.py    # 去重/合併 → data/data.json
python3 scripts/validate.py --baseline <更新前的 data.json>
open scripts/preview.html        # 人工校驗座標
```

### ⚠️ 採集只能在本機執行，不能在 CI

衛生局網站（`ssm.gov.mo`）對機房 IP 一律回 403 Cloudflare challenge。實測涵蓋
五個不同頁面、兩個網域（含 `cps.gov.mo`），純 HTTP 與真 Chrome 皆然；換用系統
Chrome、補上 `zh-HK` locale 與澳門時區也無效 —— 卡的是 IP 信譽，不是瀏覽器指紋。
家用網路 IP 則可正常存取。

### 與統計局官方人數交叉比對（選填）

data.gov.mo 開放數據有統計暨普查局的「心理治療師」年度人數 API（只有人數，
沒有名冊，無法取代採集）。設定 APPCODE 後，`validate.py` 會自動取最新年度人數
與 `data.json` 比對，落差超過 25% 時發出警告（不影響退出碼）：

```bash
export DSEC_APPCODE=<data.gov.mo 的 APPCODE>   # 勿寫進程式碼；CI 用 secrets.DSEC_APPCODE
python3 scripts/validate.py
```

因此 `update_data.yml` 已移除每週排程（留下手動觸發），採集改為本機進行。

### 從瀏覽器匯出的 CSV 匯入（不需 Playwright）

若以瀏覽器取得名冊並匯出 CSV（欄序需為：序號／執照類別／執照編號／中文姓名／
外文姓名／執業地點及地址／電話／診症時間／准照編號／批示日期）：

```bash
python3 scripts/import_roster_csv.py 名冊.csv   # → raw.json + geocoded.json
python3 scripts/build_data.py
python3 scripts/validate.py --baseline <更新前的 data.json>
```

`import_roster_csv.py` 會從現有 `data/data.json` 沿用座標（地址相同、或機構名
相同且座標唯一），只有真正的新地址才需要再跑 `geocode.py --fill-gaps`。
換言之，**來源沒有新增地址的那幾輪完全不需要 `AMAP_WEB_KEY`。**

## 🏗️ 技術棧

| 項目 | 技術 |
|------|------|
| 前端 | Vite + 原生 JavaScript (ES Modules) |
| 地圖 | MapLibre GL JS + OSM/CARTO 底圖（免 key、WGS-84） |
| 樣式 | 手寫 CSS（響應式） |
| 資料 | 靜態 JSON |
| 採集 | Python + Playwright + requests |
| 部署 | 純靜態（GitHub Pages / Vercel） |

## 📁 專案結構

```
├── index.html              # 單頁應用入口
├── src/
│   ├── config.js           # 高德 key、分類定義
│   ├── data-loader.js      # 資料載入與索引
│   ├── map.js              # 地圖渲染、marker、彈窗
│   ├── search.js           # 搜尋與篩選
│   ├── detail.js           # 詳情面板
│   └── styles.css
├── data/data.json          # 治療師+地點資料
├── scripts/                # 採集腳本
│   ├── scrape.py           # 抓取衛生局官方名冊 → raw.json
│   ├── geocode.py          # 地址→座標
│   ├── build_data.py       # 產出 data.json
│   ├── validate.py         # 資料校驗
│   └── preview.html        # 座標人工校驗頁
└── docs/data-sources.md    # 資料來源說明
```

## 🚢 部署

`npm run build` 會產出 `dist/`，其中 `data/data.json` 已透過 vite.config.js 的 `closeBundle` hook 自動複製（Vite 預設不打包 fetch 載入的檔案）。直接部署 `dist/` 即可。

### GitHub Pages

```bash
npm run build
# 將 dist/ 內容推到 gh-pages 分支，或設定 GitHub Actions
```

### Vercel / Netlify

```bash
npm run build
# 上傳 dist/ 目錄，或連結 Git repo 自動部署
```

### 部署前安全檢查清單

- [ ] 前端**不含任何地圖 API key**（底圖免 key；舊高德 JS key 已隨遷移移除，若曾洩漏請至高德後台作廢）。
- [ ] 高德 **Web 服務 key**（採集腳本用）只存在於 GitHub Secrets（`AMAP_WEB_KEY`），workflow 檔內無任何硬編碼 fallback。若 key 曾出現在版控歷史，須至高德後台**作廢舊 key 並換新**。
- [ ] `.env` 未被意外提交（已列於 `.gitignore`）。

## ⚖️ 免責聲明

本網站**非官方機構**，與澳門衛生局無關。資料採集自衛生局公開註冊名冊，經整理與人工校驗，**僅供參考**，可能延遲或不完整，不構成醫療建議或轉介。最新資訊請以[衛生局官方查詢系統](https://www.ssm.gov.mo/pubssmweb/register/frmShowRegister.aspx)為準。
