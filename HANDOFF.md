# Sustainability-AI 交接文件（HANDOFF）

- 更新時間：2026-12-20
- 分支：`main`（尚未設定 GitHub remote，未推送或公開部署）
- 測試環境：Windows 11、`.venv` Python 3.12.14、Streamlit 1.68.0、pytest 9.2.0

## 輕量本機語意模型實測結論（Deployment Feasibility）

在獨立暫存環境實測 `fastembed` ONNX 多語嵌入模型（CPU 推論）：
1. `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`（Apache-2.0、磁碟約 `0.22 GB`）：單純載入與推論峰值記憶體 **`611.5–637.2 MB` RSS**，冷啟動下載加載入 `29.39s`，CPU 編碼 10 段約 `0.191s`，基準測試 Top-1 `3/6`、Top-3 `6/6`。
2. `minishlab/potion-multilingual-128M`（MIT、磁碟約 `0.512 GB`）：峰值記憶體 **`1,084.7 MB` RSS**，基準測試 Top-1 `2/6`、Top-3 `5/6`。
3. `intfloat/multilingual-e5-small`（MIT、約 118M 參數）：FP32 ONNX 約 `846 MB`，與 MiniLM-L12-v2 同級記憶體需求。
- **可行性判斷**：Streamlit Community Cloud 免費層容器記憶體上限約 `1 GB`，疊加 Streamlit、PDF/Excel 解析與多使用者工作階段後，常駐載入上述 ONNX 模型有 OOM 風險，因此**不強制加入 `requirements.txt`**；改於 `sustainability/search.py` 採用「Layer 1 零記憶體開銷混合檢索（FTS5＋雙語永續／碳排概念擴展＋否定／他社／歷史／干擾語境旗標）＋ Layer 2 可選本機 ONNX 重排（`SEMANTIC_LOCAL_MODEL=1` 且已安裝 `fastembed` 時自動啟用）」。

## 本次升級交付

1. **`sustainability/search.py`**：新增 `hybrid_search` 與 `context_flags`。基準測試對比原 FTS5（Top-1 `0/5`），Layer 1 混合檢索達 **Top-1 `4/5`、Top-3 `5/5`**，無關查詢正確回傳空清單。
2. **`sustainability/provider.py` 與 `sustainability/workbench.py`**：新增 `upload_refs` 與 `GEMINI_ALLOW_UPLOADS="1"` 支援，解除僅限 `PUBLIC_DEMO` 的限制；上傳文件須額外勾選「不含機密、未公開或個人資料」方可使用 Gemini 免費層短引文語意分析。`永續分析` 缺引文項目新增「以本機混合語意檢索尋找相關段落」折疊區。
3. **`app.py`**：首頁「搜尋原文」新增「語意與跨語延伸檢索（本機混合檢索）」；以繁中「範疇二外購電力市場法排放」查詢上傳之 Microsoft 英文資料表 PDF，精確比對 `0` 筆時，混合檢索 Top-1 正確命中第 3 頁 `Table 1A (Scope 2 Location-based / Market-based)`。

## 尚未執行／需人工或授權事項

1. **真實 Gemini 免費層線上實測**：本機未設定 `GEMINI_API_KEY`，未進行真實外部 API 呼叫。
2. **GitHub 推送與 Streamlit Community Cloud 公開部署**：須由使用者提供儲存庫並授權後執行。
