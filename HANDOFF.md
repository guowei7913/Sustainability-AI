# PDF 版交接

## 本次啟用與部署

- 本次 Edge 端到端測試以上傳、同意、一次真實生成及下載 Markdown 完成。[美國環保署 2020 年完整永續報告](https://www.epa.gov/sites/default/files/2020-10/documents/srip_fy20_508.pdf) 共 14 頁。報告品牌為 Sustainability AI。已核對權重 67.5／100，保留整體分數。第 13 頁列出 Scope 1 與 2 合計年減 4.5%，相對 2008 年減少 46.7%；查閱第 13–14 頁的排放段落僅能確認相對變化。排放績效與單位子項取得 7.5／15，改善建議為分列兩個範疇的絕對公噸 CO₂e。第 6 頁可核對能源目標，但引文不足以支持模型對疫情因應的解讀，「目標與改善」的 10／10 不宜直接採信。生成結果保存在本機 private/epa-live-result.md。額外費用 0，未推送或部署。

- 本機已在 Git 忽略的伺服器 Secrets 設定啟用旗標，沿用原免費專案金鑰。重啟命令為 `.\.venv\Scripts\python.exe -m streamlit run pdf_app.py --server.address=127.0.0.1`（在專案根目錄執行）。分析介面與 Markdown 報告使用 Sustainability AI 品牌。第三方處理與人工審閱告知保留在同意區。
- 保留既有公開網址供匿名規則分析。API 條款限制年齡、用途與服務地區，單靠匿名勾選無法控制全球課堂網站的受眾。目前最簡單做法是由符合條件的人在本機操作。
- 如需遠端使用，先推送 pdf-wrapper 分支，另建 Community Cloud app（入口 pdf_app.py、Python 3.12），先不放金鑰。於 Settings → Sharing 選 Only specific people can view this app，確認登出無法使用，再邀請已確認成年、在台灣使用且具專業用途的使用者。最後才於 Secrets 設定金鑰及啟用旗標。仍需在雲端實測。若無私人 app 名額，保留本機使用。
- 官方依據：[API 條款](https://ai.google.dev/gemini-api/terms)、[支援地區](https://ai.google.dev/gemini-api/docs/available-regions)、[Streamlit 存取控制](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app)。

- 完成：獨立入口 pdf_app.py，保留既有 app.py 與公開站。新增 sustainability/pdf_wrapper.py、pdf_prompt.txt、tests/test_pdf_wrapper.py，requirements.txt 加入 google-genai==3.12.0。
- 模型：gemini-3.5-flash-lite。已用同一免費專案查詢模型並實測 generateContent。原始 PDF 記憶體內傳送；不自動重試或切換付費模型。成功結果綁定目前工作階段與文件；下載不觸發生成。
- 伺服器設定：GEMINI_API_KEY、GEMINI_FREE_PDF_ENABLED（字串 "1"）。先確認該專案未綁帳務、使用者年齡、地區、用途及文件授權符合免費條款。公開匿名站維持未啟用，除非可妥善限制受眾。禁止提交 secrets.toml。
- 本機安裝及啟動：.\.venv\Scripts\python.exe -m pip install -r requirements.txt，再執行 .\.venv\Scripts\python.exe -m streamlit run pdf_app.py。
- 指定測試：.\.venv\Scripts\python.exe -m pytest -q tests/test_pdf_wrapper.py 。真實測試：故事 PDF 拒絕評分；Microsoft 2024 Environmental Data Fact Sheet 完整 23 頁辨識為永續報告，未給整體總分。首次實測發現表頭也可能被模型引用為成果，已加本機攔截與提示限制，修正後未重送。私有測試輸出不進 Git。部分數值、適用性及模型解讀仍需核對。掃描頁缺文字層時可能保留分數。長興含確信文件，未外傳。
- 安全 Git 指令（專案根目錄；目前為本機提交）：git add -- pdf_app.py pdf_prompt.txt sustainability/pdf_wrapper.py tests/test_pdf_wrapper.py requirements.txt HANDOFF.md 。檢視 git diff --cached 後執行 git commit -m "保存獨立 PDF 分析入口" 。需另行發布時，先推候選分支：git push https://github.com/guowei7913/Sustainability-AI.git HEAD:refs/heads/pdf-wrapper 。避免直接更新 main。
- 手動部署：在 Community Cloud 建立受控測試 app，選 guowei7913/Sustainability-AI、pdf-wrapper、pdf_app.py、Python 3.12，在進階設定填伺服器 Secrets。保留原站直至新入口完成雲端驗收。阻礙為受眾限制、免費服務容量及雲端驗收尚未確認。
