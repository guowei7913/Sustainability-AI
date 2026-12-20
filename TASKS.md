# Sustainability-AI 任務清單（TASKS）

## 已完成

- [x] 復原既有開發狀態與 B1-08～11 修正（`cd57c9a`、`9eb0de3`、`9cf1672`、`e371c16`）
- [x] 實測輕量多語語意模型（`paraphrase-multilingual-MiniLM-L12-v2`、`potion-multilingual-128M`）之記憶體、延遲與準確率
- [x] 實作 `sustainability/search.py` 混合語意檢索（FTS5＋雙語概念擴展＋語境旗標＋可選 ONNX 重排）
- [x] 解除 `provider.py` 與 `workbench.py` 僅限 `PUBLIC_DEMO` 之限制，支援上傳文件短引文語意分析（含去機密確認）
- [x] 建立 `tests/test_hybrid_search.py` 基準測試（133 通過、0 失敗、0 略過；`pip check` 通過）
- [x] 瀏覽器實測上傳 Microsoft 英文 PDF 後以繁體中文跨語查詢，驗證混合檢索命中第 3 頁 Scope 2 市場法表格
- [x] 更新 `HANDOFF.md` 與 `TASKS.md`

## 待辦（需使用者憑證、授權或部署後執行）

- [ ] 取得使用者授權後，設定 GitHub remote 並推送 `main` 分支
- [ ] 於 Streamlit Community Cloud 建立公開部署並實機驗證
- [ ] （可選）於受控環境設定免費層 `GEMINI_API_KEY`（及 `GEMINI_ALLOW_UPLOADS="1"`）實測線上語意分析品質
