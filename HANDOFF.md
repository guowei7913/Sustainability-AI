# Sustainability-AI 交接文件（HANDOFF）

- 更新時間：2026-12-20
- 分支：`main`（尚未設定 GitHub remote，未推送或公開部署）
- 測試環境：Windows 11、`.venv` Python 3.12.14、Streamlit 1.68.0、pytest 9.2.0

## 目前狀態摘要

1. **已完成並驗證的里程碑**
   - 接手檢查點（`cd57c9a`）、B1-08～11 修正（`9eb0de3`）、部署說明與初始交接（`9cf1672`）。
   - **Gemini 免費層官方核對**：確認 `gemini-3.5-flash-lite` 為目前免費層適用模型（原 `gemini-2.5-flash` 已轉送至該模型），無自動綁帳計費（達限回 HTTP 429），免費層約 15 RPM 且輸入輸出可能用於 Google 產品改進，因此採「受控受眾＋邀請碼＋年齡／台灣地區／逐次同意＋僅傳公開教材引文」架構，預設維持離線本機規則。
   - **真實檔案上傳瀏覽器驗收**：
     - 上傳 Microsoft 2024 Environmental Data Fact Sheet（`ms-data-fact-2024.pdf`，1.9 MB）：正確分類為「環境與排放揭露資料表」、全文檢索 `Scope 1` 命中 10 處、碳盤查頁正確核對 FY20–FY23 揭露小計（FY23 `144,960 + 393,134 = 538,094`，差異 `0`）。
     - 上傳 `inventory-example.xlsx`：正確分類為「碳盤查清冊」、重算 E01 `0.474`（原報 `0.4`，差異 `+0.074`）與 R01 `2.600`（差異 `0.000`），缺件 E02/E03 標示清楚。
     - 法規更新頁實際點擊「檢查來源變更」，正確顯示「來源內容變更，待人工驗證」並列出受影響規則 `TW-01～TW-04`，不自動改寫正式規則。
   - **匯出檔案實地檢查**：實測檢查下載之 2 份 PDF（`pypdfium2` 確認中文字型內嵌與數值完整）與 2 份 Excel（`openpyxl` 確認 6 個工作表、分組小計及 `=B2-C2` 差異公式），內容與網頁結果完全一致。
   - **發布前資安與部署就緒審查**：`git ls-files` 共 54 個乾淨追蹤檔，無憑證、金鑰、`.env`、`secrets.toml`、`private/`、`.venv/` 或資料庫檔案；無 Windows 專用執行期依賴；隨附 `assets/fonts/NotoSansTC.ttf`（SIL OFL 1.1）可支援 Linux 環境中文 PDF 渲染。

## 尚未執行／需人工或授權事項

1. **真實 Gemini 免費層線上語意品質實測**：本機未設定 `GEMINI_API_KEY`（未偽造金鑰），故尚未執行真實 API 呼叫；已備妥設定指引供管理者於受控環境填入免費專案金鑰與邀請碼雜湊後測試。
2. **GitHub 推送與 Streamlit Community Cloud 公開部署**：須由使用者提供 GitHub 儲存庫並明確授權後執行推送與公開部署。
3. **雲端環境實機檢查**：部署至 Streamlit Community Cloud（Linux / Python 3.12）後，須實際於公開網址驗證 PDF 匯出、檔案上傳與公開網址擷取。
