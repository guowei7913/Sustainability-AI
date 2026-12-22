## 免費公開部署候選版本機驗收

從 b0fb90c 接續。網站評分由本機規則與清冊驗算產生；選用 Gemini 時只請模型補充有引文的觀察與建議。數值或資料欄位有直接矛盾時標示具體問題，定性線索只提供部分分數，找不到證據保留空值。評分僅反映現有規則可核對的文件揭露，不能據以判定企業是否違法。

Chrome 停用 Gemini 實際上傳長興 143 頁 PDF，涵蓋 10/10 指標，類別依序 50、50、75、50、50，整體 55。錯誤清冊涵蓋 8/10 指標，僅三個類別完整，保留總分。盤查!A2:M2 重算 0.474 tCO₂e，較原報多 0.074；第 4、5 列分別缺活動量及係數代碼。兩案的 PDF、Excel 均經實際下載，整體結論與網頁相符。童話文件被拒，390px 版面無水平溢出。本機證據位於忽略的 private/hybrid-*。完整回歸 145 通過；最終針對性測試 12 通過，pip check 正常。真實 AI 呼叫 0，新增費用 0。

待明確發布授權後，以 guowei7913/Sustainability-AI 為目的地，先檢查並推送受控檔案，再於免費 Community Cloud 設 Python 3.12、main、app.py，採用現有 requirements.txt 與 packages.txt。匿名公開站毋須 Gemini 金鑰，保持外傳關閉。實際公開 URL、雲端 Linux OCR、負載與冷啟動仍待部署驗證。

## 先前交接紀錄

# 本機交付狀態

最新範圍為上傳、自動分析、文件品質評分與改善建議。公開儲存庫目標為 guowei7913/Sustainability-AI；最新指令暫停推送與部署。取回交付提交可執行 git log -1。接續請先核對目前提交，不必重跑已通過的既有驗收。

變更集中於 app.py、automatic.py、assessment.py、reports.py、OCR、操作規格及對應測試。完整先前版本回歸為 137 項通過；本次評分相關 27 項通過，含兩套量表的 75 分、70 分、引用錯誤及覆蓋不足保留總分。上一階段有真實免費 Gemini 驗證；新版評分只以模擬模型驗證，尚無實際免費模型評分效度數據。實際上線前仍需針對授權公開節錄比對真人評定，確認免費額度、受眾及地區，並檢查推送歷史與敏感資料，再於 Community Cloud 使用 main、app.py、Python 3.12 與伺服器 Secrets 部署。未啟用帳務。

本版另以本機 Chrome 實際上傳清冊，驗證離線分析、五類缺證保留總分及下載的 Excel 內容一致。

以下保留之前交接內容以供追溯，以本段與 README 的目前操作方式為準。

# Sustainability-AI 交接文件（HANDOFF）

- 更新時間：2026-12-21
- 分支：`main`（尚未設定 GitHub remote，未推送或公開部署）
- 測試環境：Windows 11、`.venv` Python 3.12.14、Streamlit 1.68.0、pytest 9.2.0

## 最新實測進度：真實 Gemini 免費層語意分析驗證

1. **憑證與資安確認**：`.streamlit/secrets.toml` 已由 `.gitignore` 第 8 行（`**/secrets.*`）排除且未納入 Git 追蹤；本機設定包含 `GEMINI_API_KEY`、`GEMINI_MODEL`（`gemini-3.5-flash-lite`）、`GEMINI_TW_FREE_DEMO` 與 `GEMINI_ALLOW_UPLOADS`（無 `GEMINI_INVITE_HASHES`）。
2. **真實公開企業報告實測（`GeminiProvider.review(..., allow_uploaded=True, non_confidential=True)`）**：
   - **中文公開報告（恒大 2024，`GRI-03`）**：模型正確結合第 67 頁 GRI 索引與第 4 頁報導期間敘述（`2024-01-01` 至 `2024-12-31`、`2025 年 8 月` 發行），並指出無法從文字驗證未來 2026-08 發布是否如期執行；提出載明完整年月日與追蹤機制的建議，引文 ID 全數通過白名單核對。
   - **英文公開報告（Microsoft 2024，`GHG-02`）**：模型正確排除第 43 頁包裝回收率干擾片段，僅引用第 11 頁，精準指出「引文僅提及 2020 基準年排放變動與減量驅動因素，未揭露組織結構變化或基準年重算政策細節」，並提出具體繁體中文改善建議。
3. **本機瀏覽器 UI 實測限制**：先前已完成上傳與混合檢索瀏覽器驗收；本次欲透過瀏覽器代理實測 `.streamlit/secrets.toml` 啟用後之上傳文件 Gemini 面板時，瀏覽器代理因 `flash` 模型配額耗盡（429）未能啟動，故改以後端 `GeminiProvider` 直接實測完成驗證。

## 尚未執行／需人工或授權事項

1. **GitHub 推送與 Streamlit Community Cloud 公開部署**：須由使用者提供遠端儲存庫並明確授權後執行。
2. **公開部署後實機檢查**：於 Streamlit Community Cloud 設定 Secrets（若欲開放免費層示範）並實測公開網址。
