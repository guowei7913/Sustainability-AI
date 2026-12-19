# V0.1 初始化紀錄

## 環境與決策

- 工作目錄為 C:\Users\User\Desktop\AI\Sustainability-AI。初始化前目錄為空，git rev-parse 確認不在其他儲存庫內；所有專案檔案均在此新建。
- Windows 11，組建 26300。PATH 上的 Python 為無法啟動的 WindowsApps 別名，未找到獨立 pip 或 py 指令。改以本機 Codex runtime 的 Python 3.12.14 建立 .venv，無須安裝系統 Python。
- 基底 pip 26.2.2，虛擬環境 pip 25.0.1。以 .venv 安裝 Streamlit 1.68.0、pytest 9.2.0 與其依賴。requirements.txt 固定這兩項直接依賴。SQLite 3.53.1 由 Python 提供。
- Git 2.56.0.windows.2，本機分支 main。未偵測到 GitHub CLI，無法用 gh 驗證登入。未測試 GitHub 網路連線，未設定遠端或推送。未發現 Git 使用者簽名設定，首次提交使用僅該次有效的專案作者身分。
- 網站與測試均無外部 AI 呼叫；套件下載不涉及付費帳務。關閉 Streamlit 使用統計。技能驗證器另以暫存目錄中的 PyYAML 6.0.5 執行，未加入產品依賴。

## 已交付

建立規格、開發規範、安裝文件、Windows 啟動器、五個網站入口、分析模組邊界、合成測試資料與六個專案層級技能。以純文字片段提供最小可驗證的離線初篩，保留命中詞。未開放的入口只顯示實作狀態。SQLite FTS5 初始化使用空索引，未匯入任何正式條文。

## 實際驗收

| 檢查 | 結果 |
| --- | --- |
| python -m pytest -q | 9 通過，0 失敗，0 略過。覆蓋空白、兩種候選類別、單一線索、混合線索、童話、換行、FTS5 建立與查詢、介面分類及五個入口。 |
| python -m pip check | No broken requirements found. |
| Windows 啟動器 | 透過 start.cmd 指定測試連接埠 18501，首頁 HTTP 200，/_stcore/health 回應 HTTP 200 與 ok；隨後複查服務已停止。 |
| 六份 SKILL.md | 全數通過 skill-creator 的 quick_validate.py；驗證涵蓋格式與命名，尚未執行領域分析評測。 |
| 提交內容 | 檢查候選路徑與常見金鑰格式；未發現命中。以 git check-ignore 確認環境變數、secrets、上傳檔、私人報告、虛擬環境及 PDF 範例均被排除。 |

本機初次提交識別碼可用 `git log -1 --format=%H` 查閱。

## 待辦與限制

- 片段初篩採繁中關鍵詞，不代表整份文件內容或法規結論。無命中即停止處理；正式分類仍需代表性樣本驗證。
- 後續依指令加入 PDF、Word、Excel、公開網址的解析與位置追溯，再建立官方來源、版本選取、適用性及逐項差異比對。
- 排放係數來源、單位換算、一致性檢查、分析下載與免費 AI Provider 均未實作。
- 公開部署前再確認 GitHub 存取及 Streamlit Community Cloud 設定。V0.1 到此停止。
