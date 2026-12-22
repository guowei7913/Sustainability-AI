# Sustainability AI｜企業永續與碳管理分析平台

上傳 PDF、DOCX 或 XLSX，按「開始 AI 分析」即可查看文件結論、改善建議與相關規範。可下載同一份結果的 PDF 與 Excel。公開網址為可選輸入，單檔上限 24 MiB。

## Windows 安裝與啟動

使用已安裝的 Python 3.12，在專案目錄的 PowerShell 執行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.cmd
```

若系統沒有 py 啟動器，第一行改用實際 Python 3.12 執行檔的完整路徑。已建好環境可直接雙擊 start.cmd，開啟終端顯示的本機網址（預設 http://127.0.0.1:8501）。按 Ctrl+C 停止服務。

## 資料與模型

公開端未設定金鑰時提供規則初審。使用 Gemini 須由管理者核實免費層資格且未綁帳務。伺服器環境變數或 Streamlit secrets 支援 GEMINI_API_KEY、GEMINI_MODEL、GEMINI_TW_FREE_DEMO、GEMINI_ALLOW_UPLOADS。兩個開關均使用字串 "1"。公開匿名主站應關閉外傳；容許成年專業使用者的台灣受限入口可另設定 GEMINI_INVITE_HASHES，以空格分隔事先核實資格的個人邀請碼摘要。不得把金鑰、邀請碼或私人文件提交至 Git。

每次上傳須確認文件可合法送外部處理且不含敏感資料。評分入口依各主題選取有限的文字節錄；PDF 與其他完整原件均不送出。免費服務可能保留輸入和輸出供模型改進及人工審閱。無有效模型結果時標示本機分析。AI 觀察及引文仍可能有解讀誤差。來源日期、OCR 頁數、無法辨識與超出配額的範圍隨結果列出。

Windows 本機使用已安裝語言的 Windows OCR；Linux 部署透過 packages.txt 安裝 Tesseract、繁中及英文語言資料。受限於資源，每份文件最多嘗試八張低文字量頁面的本機 OCR。評分模式只使用有可讀節錄的頁面；純圖表內容可能無法評估。範本外的盤查資料僅在有可靠欄位及方法時驗算。

## 部署與驗收

Streamlit Community Cloud 入口 app.py，Python 3.12；使用 requirements.txt 與 packages.txt。密鑰僅填平台 Secrets。部署前確認目標 GitHub repository、使用權限及受眾限制。實際狀態見 HANDOFF.md。測試指令為 .venv/Scripts/python.exe -m pytest -q 及 .venv/Scripts/python.exe -m pip check。

## 文件品質評分

永續報告與碳盤查各有五類，各占 20%，每類兩項等權。混合文件使用兩套共十類，各占 10%。0、1、2 分代表有證據的明確缺失、部分揭露、充分揭露。Python 將各類換算至百分制。任一指標缺乏有效引用、分類不一致或有未辨識頁面時，保留總分。預設使用本機量表，同段具體揭露或可重算的原始清冊列才計分。定性線索通常只支持部分分數；不能據此判定缺漏。八成類別完整且無未辨識頁面才提供暫估。Gemini 僅補充語意觀察與改善建議，不改動網站或匯出的正式分數。公開部署無須設定任何 AI 金鑰。
