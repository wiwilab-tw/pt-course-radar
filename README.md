# 物理治療師進修雷達（PT Course Radar TW）

專為**台灣物理治療師（PT）**打造的繼續教育課程與學分彙整靜態網站。採用「Python 定時爬蟲管線 ＋ 純靜態零依賴前端」架構，零伺服器維運費，在 LINE / Facebook 手機內建瀏覽器也能秒開。

## 核心特色

- **37 個台灣 PT 核心公開來源 ＋ 社群投稿自動審核管線（共 38 來源，全數實測抓通 ＋ 官方 Icon 本地快取）**
  - **全國與縣市物理治療公會／學會（12 家，涵蓋北中南東＋全國）**：
    1. **PT 全聯會**（全國課程平台 + 公會公告）
    2. **臺灣物理治療學會（TPTA）**（主辦國際課程 + 協辦／轉知活動）
    3. **臺灣長照物治學會（TLPTA）**（長照 Level II 視訊場、長照 3.0 輔具與社區型 PAC 物理治療培訓）
    4. **臺灣運動物治學會（TASPT）**（運動物理治療、超音波影像與足踝生物力學認證課程）
    5. **台北市物理治療師公會**（會員免費網路繼續教育、感控／職安法規課與簡章 PDF）
    6. **新北市物理治療師公會**（主辦免費／協辦課程與外部單位轉知課程）
    7. **台中市物理治療師公會**（骨科術後、動態超音波與會員補助網路繼續教育）
    8. **彰化縣物理治療師公會**（每月網路繼續教育、輔具、感控、職安法與關節置換實證）
    9. **台南市物理治療師公會**（骨盆健康、孕產婦、網路繼續教育、南部場師培與協辦工作坊）
    10. **高雄市物理治療師公會**（實體全額補助課程與 2027 每月網路繼續教育 API）
    11. **宜蘭縣物理治療師公會**（東台灣實體與網路繼續教育課程 API）
    12. **花蓮縣物理治療師公會**（東台灣網路繼續教育課程 API）
  - **指標 PT 實戰、徒手、筋膜、側彎、皮拉提斯與國際認證機構（15 家）**：
    13. **LTA 邏輯思考策略／癒健**（2027 全系列 12 堂課直連官方 Google 表單即時同步費用／PT 積分／額滿狀態，並自動從關閉表單發現新連結）
    14. **FM 義大利筋膜手法台灣**（2027 FM0／FM1／FM2／FM3／FM4／Master 專家課北中場次）
    15. **谹心國際學院**（2027 BE 身體工程、FSM 特定頻率微電流、六筋經點穴專業人員班）
    16. **臨床徒手治療協會 CMTAT**（2027 基礎骨科 42 學分、周邊關節 42 學分、CMT 脊椎徒手 70 學分、CKT 軟組織療法）
    17. **脊力恆 BSPTS 側彎**（2027 BSPTS-Rigo Concept 脊柱側彎國際認證 Level 1 與背架研討會）
    18. **木蔓體感 KC／STOTT**（2027 STOTT PILATES® 國際培訓含骨質疏鬆與乳癌復健專題 ＋ CMS Kinetic Control® 認證）
    19. **群康 STOTT Rehab**（2027 STOTT PILATES® Rehab 醫事人員限定復健認證 RM1／RR1／RM2／RR2 台北天母梯次）
    20. **宏甫 TIFAR**（DNS、Chikly LDT、PAK、Redcord、Mulligan 等國際課程）
    21. **STR 運動癒防／中華肌內效協會**（肌內效 C/B 級貼紮認證、BLACKROLL 筋膜滾筒、FFT、ACE 北中南高多梯次）
    22. **動作專家協會 TMSA**（步態分析、BAK 肌動學、PNF、產後骨盆等，自動排雷小針刀限醫師課）
    23. **全衡教育體系**（NDS 臨床神經動力學、解剖列車 ATSI、Zoga、ScarWork、骨病醫學與內臟操作學）
    24. **生生優動學院**（Dr. Vodder® 徒手淋巴引流、孕產婦 PT 實務、自費物理治療師特訓班）
    25. **藍海學苑**（肌能系貼紮、臨床實戰專精與專業講座，自動排除一般消費型體驗課）
    26. **NKT Taiwan**（NeuroKinetic Therapy 官方台北國際認證課程）
    27. **詮邦國際**（Balanced Body 皮拉提斯、CoreAlign、Gray Institute CAFS、EBFA 赤足、ACE 銀髮族）
  - **四大專科、輔具資格、高齡長照與跨專業復健學會（10 家）**：
    28. **健體技術學會 CAPHT**（關鍵點筋膜療法北中南高場次、SFMA 官方認證，全數申請 PT 專業積分）
    29. **臺灣醫事繼續教育學會 TMED**（2027 物理治療人員長照 Level II／III、品質感控性別與 PT 臨床專題直播）
    30. **衛福部輔具資源網**（甲類／丙類／戊類輔具評估人員官方培訓課程）
    31. **復健醫學會（PT 友善精選）**（自動排除增生注射、醫師公會與限醫師超音波，精選 PT 可上工作坊）
    32. **兒童復健醫學會**（小兒 PT、M.A.E.S. Therapy 與早療工作坊）
    33. **臺灣早期療育學會**（小兒早療運動處方與跨專業課程）
    34. **台灣腦中風學會**（神經 PT 中風復健與跨專業研討會，自動濾除純醫師取栓／監測認證）
    35. **動作障礙學會 TMDS**（神經 PT 巴金森與動作障礙研討會，自動濾除住院醫師專場）
    36. **老年醫學會 TAGG**（高齡衰弱、肌少症與在宅整合照護研討會）
    37. **咀嚼吞嚥障礙學會**（長照住宿機構 24 小時培訓與跨專業復能課程）
  - **社群投稿自動審核管線（+1）**：
    38. **社群投稿精選**：網站內建「投稿課程」彈窗（支援 GitHub 預填投稿與免帳號一鍵複製），站長在 GitHub Issue 加上 `approved` 標籤後，系統自動解析 Google 表單／網頁並上架。
- **開課單位官方 Icon 自動本地化**：[scraper/icons.py](scraper/icons.py) 自動抓取各來源官方 Favicon／Logo 並驗證長寬比，本地快取至 `site/assets/icons/`，手機與離線載入零破圖。
- **PT 換照 120 點專屬設計**
  - 一鍵篩選：`🎓 有 PT 積分`、`⚖️ 品質／倫理／法規（感控·性別）`、`👴 長照積分`、`💻 線上／直播`、`💰 免費／會員免費`、`🎒 學生可報`
  - **跨公會合辦自動關聯**：當台北、台中等不同公會合辦同一門網路繼續教育時，同時保留各自報名連結並互標提醒（「該會會員報名通常免報名費」）
  - **自動排雷**：自動辨識並預設隱藏「限醫師報名」課程
  - **內建 6 年 120 點換照追蹤器**（純瀏覽器 `localStorage`，支援網路課 80 點上限、品質倫理法規 12–24 點、感控／性別檢核與到期日試算）
  - **完整換照規則速查頁**（`site/credits.html`）
  - **一鍵加入 Google 日曆 / 下載 `.ics` / 複製 LINE 預覽卡片連結**（`site/i/<id>.html`）
  - **標準 RSS 2.0**（`site/feed.xml`，可自由串接 Feedly、Make、n8n 或 LINE 推播）

## 專案結構

```text
├── scraper/
│   ├── schema.py          # 統一課程與健康狀態資料模型
│   ├── taxonomy.py        # 民國/西元日期、縣市/線上、會員免費、PT 積分拆類、限醫師偵測、雙軸分類
│   ├── sources/           # 各來源獨立爬蟲（錯誤隔離，單站改版不拖垮全站）
│   │   ├── nfapt.py       # PT 全聯會
│   │   ├── tpta.py        # 臺灣物理治療學會 TPTA
│   │   ├── taipeipt.py    # 台北市物理治療師公會
│   │   ├── tcpt.py        # 台中市物理治療師公會
│   │   └── hnl.py         # 藍海學苑
│   ├── pipeline.py        # 執行全部爬蟲、保留 first_seen_at、跨公會關聯、輸出 JSON 與 RSS
│   └── build_site.py      # 寫入 index.html SEO JSON-LD／預渲染清單與每堂課靜態分享頁 site/i/*.html
├── site/                  # 純靜態輸出目錄（可直接部署至 GitHub Pages / Cloudflare Pages）
│   ├── index.html
│   ├── credits.html
│   ├── style.css
│   ├── app.js
│   ├── feed.xml
│   ├── data/              # courses.json + health.json
│   └── i/                 # 每堂課獨立 OG 分享頁
└── .github/workflows/
    └── update-courses.yml # 每 6 小時自動更新並部署 GitHub Pages
```

## 本機執行與預覽

```bash
# 1. 安裝依賴
pip install -r requirements.txt

# 2. 執行爬蟲管線 + 建置靜態分享頁與 SEO 標記
python3 -m scraper.pipeline
python3 -m scraper.build_site

# 3. 啟動本機靜態伺服器預覽
python3 -m http.server -d site 8080
# 開啟 http://localhost:8080
```

## Cloudflare Workers 靜態資產正式部署（`https://pt.wiwilab.com`）

本專案採用「**GitHub Actions 每 6 小時更新資料 → 自動 commit 回 `main` → Cloudflare Workers Static Assets（`wrangler.jsonc`）自動部署 `site/`**」零成本架構：

1. 在 Cloudflare Dashboard 連結 GitHub repo `wiwilab-tw/pt-course-radar`（專案內已有 `wrangler.jsonc`，將 `assets.directory` 指向 `./site`）。
2. 在 Worker 的 **Domains & Routes** 新增自訂網域 **`pt.wiwilab.com`**（因 `wiwilab.com` 託管在同一個 Cloudflare 帳號，DNS 與 SSL 會自動設定）。
3. GitHub Actions（`.github/workflows/update-courses.yml`）已設定台灣時間每天 `00:15 / 06:15 / 12:15 / 18:15` 自動巡查 25 個 PT 來源並更新 `site/`，每次有新課程就會自動觸發 Cloudflare 重新部署上線。

## 如何新增更多 PT 課程來源？

1. 在 `scraper/sources/` 新增檔案（例如 `tifar.py`、`aicarept.py` 或其他縣市 PT 公會），繼承 `BaseSource` 並實作 `fetch() -> Tuple[List[CourseItem], int]`。
2. 在 `scraper/sources/__init__.py` 的 `get_all_sources()` 註冊新類別。
3. 執行 `python3 -m scraper.pipeline && python3 -m scraper.build_site` 即可自動併入清單、行事曆、RSS 與健康狀態表。
