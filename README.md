# Sustainability AI

產業永續發展課程的獨立專案。V0.1 可在本機開啟繁體中文工作台，貼上文字初篩永續報告書或碳盤查文件。例如輸入「活動數據搭配排放係數」可看到分類及兩個命中詞。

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

在網站運行時開啟 `/_stcore/health` 應回應 `ok`。V0.1 不需 API 金鑰。PDF、Word、Excel、網址解析、法規更新、合規比對、排放量計算與下載均待後續階段。完整範圍與驗收紀錄見 [產品規格](PROJECT_SPEC.md) 與 [開發進度](DEVELOPMENT_PROGRESS.md)。
