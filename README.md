# Sustainability AI

產業永續發展課程的獨立專案。V0.4-B2 可分析永續報告揭露、查核原始引用及驗算碳盤查清冊。也保留文字片段初篩。例如輸入「活動數據搭配排放係數」可看到分類及兩個命中詞。

## Windows 安裝與啟動

使用已安裝的 Python 3.12，在專案目錄的 PowerShell 執行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.cmd
```

若系統沒有 py 啟動器，第一行改用實際 Python 3.12 執行檔的完整路徑。已建好環境可直接雙擊 start.cmd，開啟終端顯示的本機網址（預設 http://127.0.0.1:8501）。按 Ctrl+C 停止服務。

## 驗證

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
```

在網站運行時開啟 `/_stcore/health` 應回應 `ok`。V0.4-B2 可完全離線分析上傳檔；公開網址與法規更新才需連線。

## 課堂操作

1. 在「首頁」匯入檔案，再開「永續分析」。確認所在地、上市櫃、年度、邊界及採用準則；未知欄位留白。報告發布日、盤查申報日與 ISSB 期間起日分開填列。
2. 按「確認條件並查核」，選擇查核項目即可核對原文位置、理由、條文、比較來源及補件建議。沒有明確證據時保留待查。
3. 在「碳盤查」下載空白範本或測試清冊。由「首頁」匯入測試清冊後，再回「碳盤查」查看逐列重算與差異。範本說明頁列出支援的係數與方法。
4. 「法規更新」可檢查來源指紋，來源異動會提示受影響的規則。公開分析預設使用離線規則。
5. 新環境要連同公開文件進行驗收，可在 PowerShell 設定 `$env:PUBLIC_REPORTS_LIVE='1'` 後執行 pytest。預設使用忽略目錄中的本機快照，缺少快照時只略過對應的公開文件案例。

完整範圍及驗收證據見 [產品規格](PROJECT_SPEC.md) 與 [開發進度](DEVELOPMENT_PROGRESS.md)。

### V0.4-B2 工作台

首頁提供匯入與兩份自製示範，可直接載入後至「分析結果」產生中文 PDF 及可篩選 Excel。「規範比較」包含指定查驗與國際揭露的教學案例。若要替換資料，從首頁重新匯入；側欄「清除資料並重新開始」會清除整個工作階段狀態。

碳盤查頁可下載進階 Excel 範本。US-DIESEL2、US-GASOLINE 及 US-NATGAS 對應美國 EPA 2024 表 1 的固定燃燒；不得用於車輛或直接套用於台灣。輸入 galUS、L 或天然氣 scf，採 AR5 的 100 年 GWP。R32-AR5、R410A-AR5 使用實際逸散量。台灣電力沿用 2024 係數，可輸入 kWh 或 MWh。自訂係數僅接受 kgCO₂e／活動單位，須填來源與匹配的條件、GWP 基準，結果另分組。[EPA 係數表與 GWP](https://www.epa.gov/system/files/documents/2024-02/ghg-emission-factors-hub-2024.pdf)

### Gemini 設定與隱私

公開站維持預設離線。取得授權後，只有能管控台灣成年專業受眾的部署才適合啟用示範。管理者須核實每位受邀者的資格與地區，逐人私下發放以安全亂數產生的高強度邀請碼（至少 32 隨機位元組）。可移除對應摘要撤銷資格。邀請碼是持有者憑證，請勿轉交。

設定只放伺服器環境變數或 Streamlit secrets。使用未綁帳務的免費專案金鑰 `GEMINI_API_KEY`，以 `GEMINI_MODEL` 指定已確認適用免費層的模型（預設 `gemini-3.5-flash-lite`）。`GEMINI_INVITE_HASHES` 為以空白分隔的各邀請碼 UTF-8 SHA-256 小寫十六進位摘要。確認條件後才將 `GEMINI_TW_FREE_DEMO` 設為字串 `"1"`。程式無法查證帳務狀態，也不自動切換模型。金鑰、邀請碼及設定值請勿提交至 Git。

從首頁載入台灣企業報告示範，在「永續分析」選取有核准引文的規則（例如 GRI 報導期間），展開 Gemini 面板預覽傳送內容。每次須輸入個人邀請碼、確認資格及同意外傳。模型對引文做語意分析並提出改善建議，各自附可回查的原文。模型文字需人工複核。上傳文件、電子郵件與使用者填寫的企業條件不進入示範封包。未快取的請求上限為每工作階段五次、每程序滾動 24 小時二十次；逾時設定八秒。程序重啟會重置程序額度。服務不可用時仍可使用原規則結果。

匯入、分析及報告皆在本機工作階段處理；使用者輸入的係數來源是文字，不會自動開啟。每程序最多兩個下載／解析工作、兩個規則分析及一個報告匯出。匯出一次最多 500 筆排放明細；Excel 僅在專用核對欄寫入程式產生的差異公式。中文 PDF 使用隨附的 Noto Sans TC（SIL OFL 1.1，Regular 靜態字重）。目前未進行 Community Cloud 實機驗收。

### Streamlit Community Cloud 部署說明

1. 將乾淨的 `main` 分支推送至 GitHub 公開或授權儲存庫（`.gitignore` 已排除 `.venv/`、`private/`、`.streamlit/secrets.toml` 等私人或環境檔案）。
2. 於 Streamlit Community Cloud 新增應用程式：選擇該儲存庫、`main` 分支、主程式 `app.py`，Python 版本選 `3.12`。
3. 公開站預設採離線規則分析，無須設定任何金鑰即可運作。若要於受控受眾啟用受限 Gemini 示範，再於 Community Cloud 的 App settings → Secrets 依上方「Gemini 設定與隱私」加入 `GEMINI_TW_FREE_DEMO = "1"`、`GEMINI_API_KEY`、`GEMINI_MODEL` 與 `GEMINI_INVITE_HASHES`。
