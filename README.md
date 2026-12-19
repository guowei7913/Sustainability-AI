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
