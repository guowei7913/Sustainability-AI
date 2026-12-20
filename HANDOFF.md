# Sustainability-AI 交接文件（HANDOFF）

- 更新時間：2026-12-20
- 分支：`main`（尚未設定 GitHub remote，未推送或公開部署）
- 測試環境：Windows 11、`.venv` Python 3.12.14、Streamlit 1.68.0、pytest 9.2.0

## 目前狀態摘要

1. **已復原與整合的進度**
   - 接手檢查點提交（`cd57c9a`）：保存先前的受限 Gemini 語意示範（`GeminiProvider`、`tests/test_semantic_review.py`）、`AI_FEASIBILITY_REPORT.md` 與 `V04B_AUDIT_REPORT.md`。
   - B1-08 至 B1-11 修正提交（`9eb0de3`）：
     - B1-08：PDF 報告逐項補齊「證據程度」「比較」「比較來源」欄位（`sustainability/reports.py`）。
     - B1-09：規範比較表補齊版本、條文、適用對象、生效時點與 ISO 14064-1 摘要聲明（`sustainability/workbench.py`）。
     - B1-10：`.streamlit/config.toml` 加入 `toolbarMode = "viewer"` 隱藏 Deploy 按鈕。
     - B1-11：`README.md` 統一入口名稱為「首頁」、版本為「V0.4-B2」，並補充 Streamlit Community Cloud 部署說明。
2. **歷史審查項目（REV-001～008）驗證結論**
   - REV-001（無關文件誤判）：已修正並有單元及瀏覽器驗證（B1-06）。
   - REV-002（否定與下市更正語意）：已修正並驗證（B1-07）。
   - REV-003（來源異動提示與規則隔離）：已驗證（B1-04）。
   - REV-004（排放係數與小計分組）：已修正並於瀏覽器驗算確認（B1-05）。
   - REV-005（AI 語意分析）：已實作受限免費層 `GeminiProvider`（預設 `gemini-3.5-flash-lite`、邀請碼雜湊驗證、年齡／地區／外傳同意檢查與本機規則降級）。**限制：本機未填入真實 `GEMINI_API_KEY`，僅以測試替身驗證 HTTP 流程與錯誤處理。**
   - REV-006（匯入與跨頁流程）：已於瀏覽器端對端驗證。
   - REV-007（繁中 UI 與隱藏 Deploy）：已於瀏覽器確認；一般流程無原始 JSON 輸出。
   - REV-008（細緻合規狀態）：已修正並驗證（B1-01～03）。

## 尚未執行／需人工或授權事項

1. **GitHub 推送與 Streamlit Community Cloud 公開部署**：需使用者確認儲存庫網址並授權後執行（見 `README.md` 部署說明）。
2. **真實 Gemini 免費層線上驗證（可選）**：若要於部署後啟用受限示範，須由管理者於 Community Cloud Secrets 設定 `GEMINI_TW_FREE_DEMO="1"`、未綁帳務的 `GEMINI_API_KEY` 與 `GEMINI_INVITE_HASHES`。
3. **雲端環境實機檢查**：部署至 Streamlit Community Cloud 後，須實測 Linux 環境的 PDF 繁中字型渲染、檔案上傳及公開網址擷取。
