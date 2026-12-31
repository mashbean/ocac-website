# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

**主要使用者：研究者與學生。** 把網站當作台灣與東南亞當代藝術交流的檔案庫，查找歷年活動、計畫、藝術家與藝術空間的資料。

其他可能的使用者（策展人與機構、一般觀眾、補助單位）尚未確認優先順序。網站現有參觀與聯絡資訊，須繼續保留。

## Product Purpose

打開—當代藝術工作站（Open Contemporary Art Center，OCAC）的官方網站，公開保存並持續更新 OCAC 的活動紀錄、藝術家與合作藝術空間資料，並提供機構介紹、參觀與聯絡資訊。

成功的樣子：研究者能找到特定年份、計畫、人物或空間的紀錄，並判斷資料的時間與來源。

## Positioning

二十多年持續累積的活動檔案，本身就是這個網站最重要的資產。OCAC 於 2001 年在板橋成立，由藝術家自主營運。

## Operating Context

- 同事在 Google Drive 依模板撰寫 `content.md` 並上傳圖片；負責人執行 `scripts/gdrive_sync.py`，寫入 `content/` 與 `static/images/gdrive/`。
- 同步腳本依文件說明會自動 commit 並 push 到 `main`；`main` 更新後由 Cloudflare Pages 部署到 ocac.tw。
- 舊內容自 Joomla/K2 遷移；2020–2025 年內容由結案報告整理而來。

## Capabilities and Constraints

- Hugo 靜態網站（0.173.1），純 CSS 與 JavaScript。
- 單元：About、Artists、Archive、Art Spaces、Visit、Contact。
- 繁體中文為預設語言（`/`），英文位於 `/en/`。兩語內容並非完全對應：2026-12-31 時 archive 為中文 221 篇、英文 295 篇，同檔名者 184 篇。設計不能假設每篇都有另一語言版本。
- Archive 依年份分組並可切換年份。目前版型與腳本中沒有站內搜尋；是否加入尚未決定。
- 部分條目沒有圖片，標題長度與中英文混排差異大。
- 結案報告整理的內容依 README 仍屬「先上線再校正」，不可視為已全部校對。
- 視覺調整前須參考 `docs/design-guide.md`（專案既有規定）。

## Brand Commitments

- 中文名稱：打開—當代藝術工作站；英文名稱：Open Contemporary Art Center；縮寫：OCAC。
- 既有標誌檔位於 `static/images/ui/`（`logo-primary.png`、`logo-primary-white.png`、`logo-wordmark.svg`、`logo-stack.svg`）。

## Evidence on Hand

- 活動紀錄：`content/{zh,en}/archive/`，文章日期涵蓋 1999–2025 年（1999–2000 早於 OCAC 成立，原因待確認）。
- 藝術家：`content/{zh,en}/artists/`；合作藝術空間：`content/{zh,en}/artspaces/`。
- 年度回顧 `report-2020` 至 `report-2025`，以及長期計畫頁 `project-*`，位於 archive。
- 機構自述：`content/{zh,en}/about/_index.md`。
- 地點已確認只有台北：台北市大同區甘州街 25 號。
- 專案中未發現使用者研究、流量數據、推薦語或媒體評價，不可自行編造。

## Product Principles

1. **檔案優先。** 設計取捨時，先確保歷年紀錄找得到、讀得懂。
2. **脈絡清楚。** 保留日期、計畫、人物、空間與來源，不讓紀錄脫離背景。
3. **誠實面對缺漏。** 缺圖、缺翻譯或未校正的資料如實呈現，不編造補足。
4. **能長久維護。** 新設計須配合 Google Drive 協作與持續新增的內容。

## Accessibility & Inclusion

尚未訂定無障礙標準。中英雙語閱讀是既有需求。
