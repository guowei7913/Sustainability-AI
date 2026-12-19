# Sustainability AI

產業永續發展課程的獨立專案。V0.2 可在本機工作台匯入文件、辨識類別、搜尋原文及檢查官方來源。也保留文字片段初篩。例如輸入「活動數據搭配排放係數」可看到分類及兩個命中詞。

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

在網站運行時開啟 `/_stcore/health` 應回應 `ok`。V0.2 不需 API 金鑰。選擇 PDF、DOCX、XLSX 或輸入公開 HTTP(S) 網址後，按「解析並建立索引」。搜尋結果保留原文位置。法規更新頁可查閱官方基準資料並比對來源雜湊。逐項合規分析、排放重算與下載待後續階段。完整範圍與驗收紀錄見 [產品規格](PROJECT_SPEC.md) 與 [開發進度](DEVELOPMENT_PROGRESS.md)。
