# Sustainability-AI 任務清單（TASKS）

## 已完成

- [x] 復原既有開發狀態並建立安全檢查點（`cd57c9a`）
- [x] 套用並驗證 B1-08 至 B1-11 修正（`9eb0de3`）
- [x] 核對 Gemini 免費層官方規範、模型 ID（`gemini-3.5-flash-lite`）、配額與隱私條款
- [x] 真實檔案上傳瀏覽器驗收（Microsoft 2024 Data Fact Sheet PDF、`inventory-example.xlsx`、法規更新檢查）
- [x] 實地檢查匯出 PDF（`pypdfium2`）與 Excel（`openpyxl`）內容、公式與網站一致性
- [x] 執行真實企業公開報告快照測試（`tests/test_public_reports.py`，含恒大與 Microsoft 報告）
- [x] 執行發布前資安與 Linux／Python 3.12 部署就緒審查
- [x] 維護 `HANDOFF.md`、`TASKS.md` 與部署步驟文件

## 待辦（需使用者憑證、授權或部署後執行）

- [ ] 取得使用者授權後，設定 GitHub remote 並推送 `main` 分支
- [ ] 於 Streamlit Community Cloud 建立公開部署並實機驗證 Linux 環境運作、中文 PDF 下載與網址匯入
- [ ] （可選）於受控受眾環境設定免費層 `GEMINI_API_KEY` 與 `GEMINI_INVITE_HASHES`，實測中英文真實語意分析品質
