# Sustainability AI

產業永續發展課程的獨立專案。V0.3 可分析永續報告揭露、查核原始引用及驗算碳盤查清冊。也保留文字片段初篩。例如輸入「活動數據搭配排放係數」可看到分類及兩個命中詞。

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

在網站運行時開啟 `/_stcore/health` 應回應 `ok`。V0.3 可完全離線分析上傳檔；公開網址與法規更新才需連線。

## 課堂操作

1. 在「文件上傳」匯入檔案，再開「永續分析」。確認所在地、上市櫃、年度、邊界及採用準則；未知欄位留白。報告發布日、盤查申報日與 ISSB 期間起日分開填列。
2. 按「確認條件並查核」，選擇查核項目即可核對原文位置、理由、條文、比較來源及補件建議。沒有明確證據時保留待查。
3. 在「碳盤查」下載空白範本或測試清冊。由「文件上傳」匯入測試清冊後，再回「碳盤查」查看逐列重算與差異。範本說明頁列出支援的係數與方法。
4. 「法規更新」可檢查來源指紋，來源異動會提示受影響的規則。Mock 引文選取留在本機，網站沒有外部 AI 呼叫入口。
5. 新環境要連同公開文件進行驗收，可在 PowerShell 設定 `$env:PUBLIC_REPORTS_LIVE='1'` 後執行 pytest。預設使用忽略目錄中的本機快照，缺少快照時只略過對應的公開文件案例。

完整範圍及驗收證據見 [產品規格](PROJECT_SPEC.md) 與 [開發進度](DEVELOPMENT_PROGRESS.md)。

### V0.4-A 工作台

首頁提供匯入與兩份自製示範，可直接載入後至「分析結果」產生中文 PDF 及可篩選 Excel。「規範比較」包含指定查驗與國際揭露的教學案例。若要替換資料，從首頁重新匯入；側欄「清除資料並重新開始」會清除整個工作階段狀態。

碳盤查頁可下載進階 Excel 範本。US-DIESEL2、US-GASOLINE 及 US-NATGAS 對應美國 EPA 2024 表 1 的固定燃燒；不得用於車輛或直接套用於台灣。輸入 galUS、L 或天然氣 scf，採 AR5 的 100 年 GWP。R32-AR5、R410A-AR5 使用實際逸散量。台灣電力沿用 2024 係數，可輸入 kWh 或 MWh。自訂係數僅接受 kgCO₂e／活動單位，須填來源與匹配的條件、GWP 基準，結果另分組。[EPA 係數表與 GWP](https://www.epa.gov/system/files/documents/2024-02/ghg-emission-factors-hub-2024.pdf)

### Gemini 設定與隱私

本階段網站只使用離線規則及本機 Mock。日後經授權啟用時，管理者應在部署環境的 GEMINI_API_KEY 環境變數或 Streamlit secrets 中設定金鑰，由後端傳給 Provider；勿將 secrets.toml 加入 Git。模型名稱可用 GEMINI_MODEL 設定，預設 gemini-2.5-flash。啟用前須確認所選模型與專案仍適用免費配額，並在每個工作階段取得使用者明確傳輸同意。程式未設定付費後援。

REST generateContent 以 x-goog-api-key 標頭、systemInstruction、JSON 回應格式及 8 秒網路逾時準備。每次最多 3 段、每段 250 字，序列化提示內容最多 2,000 字元；本機驗證回傳索引與規則 ID。每工作階段最多 5 次未快取請求，單一服務程序共用滾動 24 小時 20 次上限。程序重啟會重置此上限，多程序配額與真實帳務狀態未驗證。未來啟用須另行確認；目前 UI 沒有外部 AI 送出按鈕。[Google 官方 API 文件](https://ai.google.dev/api/generate-content)

匯入、分析及報告皆在本機工作階段處理；使用者輸入的係數來源是文字，不會自動開啟。每程序最多兩個下載／解析工作、兩個規則分析及一個報告匯出。匯出一次最多 500 筆排放明細；Excel 僅在專用核對欄寫入程式產生的差異公式。中文 PDF 使用隨附的 Noto Sans TC（SIL OFL 1.1，Regular 靜態字重）。目前未進行 Community Cloud 實機驗收。
