# PDF 版交接

- 完成：獨立入口 pdf_app.py，保留既有 app.py 與公開站。新增 sustainability/pdf_wrapper.py、pdf_prompt.txt、tests/test_pdf_wrapper.py，requirements.txt 加入 google-genai==3.12.0。
- 模型：gemini-3.5-flash-lite。已用同一免費專案查詢模型並實測 generateContent。原始 PDF 記憶體內傳送；不自動重試或切換付費模型。成功結果綁定目前工作階段與文件；下載不觸發生成。
- 伺服器設定：GEMINI_API_KEY、GEMINI_FREE_PDF_ENABLED（字串 "1"）。先確認該專案未綁帳務、使用者年齡、地區、用途及文件授權符合免費條款。公開匿名站維持未啟用，除非可妥善限制受眾。禁止提交 secrets.toml。
- 本機安裝及啟動：.\.venv\Scripts\python.exe -m pip install -r requirements.txt，再執行 .\.venv\Scripts\python.exe -m streamlit run pdf_app.py。
- 指定測試：.\.venv\Scripts\python.exe -m pytest -q tests/test_pdf_wrapper.py 。真實測試：故事 PDF 拒絕評分；Microsoft 2024 Environmental Data Fact Sheet 完整 23 頁辨識為永續報告，未給整體總分。首次實測發現表頭也可能被模型引用為成果，已加本機攔截與提示限制，修正後未重送。私有測試輸出不進 Git。部分數值、適用性及模型解讀仍需核對。掃描頁缺文字層時可能保留分數。長興含確信文件，未外傳。
- 安全 Git 指令（專案根目錄；目前為本機提交）：git add -- pdf_app.py pdf_prompt.txt sustainability/pdf_wrapper.py tests/test_pdf_wrapper.py requirements.txt HANDOFF.md 。檢視 git diff --cached 後執行 git commit -m "保存獨立 PDF 分析入口" 。需另行發布時，先推候選分支：git push https://github.com/guowei7913/Sustainability-AI.git HEAD:refs/heads/pdf-wrapper 。避免直接更新 main。
- 手動部署：在 Community Cloud 建立受控測試 app，選 guowei7913/Sustainability-AI、pdf-wrapper、pdf_app.py、Python 3.12，在進階設定填伺服器 Secrets。保留原站直至新入口完成雲端驗收。阻礙為受眾限制、免費服務容量及雲端驗收尚未確認。
