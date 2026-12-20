# Sustainability-AI 任務清單（TASKS）

## 已完成

- [x] 復原既有開發狀態並建立安全檢查點（`cd57c9a`）
- [x] 套用並驗證 B1-08 至 B1-11 修正（`9eb0de3`）
- [x] 執行真實企業公開報告快照測試（`tests/test_public_reports.py`，含恒大與 Microsoft 報告）
- [x] 本機啟動網站並完成瀏覽器端對端 8 項驗收（首頁初篩、示範載入、全文檢索、永續分析、PDF/Excel 匯出、規範比較、法規更新、操作說明、碳盤查重算）
- [x] 檢查 `.streamlit/config.toml`、`requirements.txt` 與補充 Streamlit Community Cloud 部署文件
- [x] 建立 `HANDOFF.md` 與 `TASKS.md`

## 待辦（需使用者授權或部署後執行）

- [ ] 取得使用者授權後，設定 GitHub remote 並推送 `main` 分支
- [ ] 於 Streamlit Community Cloud 建立公開部署並驗證雲端運行、PDF 下載與公開網址解析
- [ ] （可選）於受控受眾環境設定免費層 `GEMINI_API_KEY` 與邀請碼雜湊，實測 Gemini 語意分析品質
