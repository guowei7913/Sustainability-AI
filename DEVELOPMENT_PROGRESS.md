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

## V0.2 文件處理與法規知識庫

### 實作與驗收

- 支援 PDF 文字層、DOCX 主文段落與表格、XLSX 有值儲存格、HTTP(S) 靜態 HTML 及網址回傳的三種文件。保留來源及頁、段、表格座標、工作表與儲存格。無文字的 PDF 停止；部分頁面文字過少會逐頁提示。公式只讀取原檔快取值。
- 網站依正文主題組合、量化敘述或表格欄位分類，顯示命中詞與位置。保留 V0.1 短片段操作。兩者皆未串接合規判定。
- 新增工作階段獨立的 SQLite FTS5 記憶體索引，英文詞及中文單字／雙字詞搭配原文片語回查。查詢可重新使用索引。測試涵蓋中文詞中片段與英文大小寫，以及第二個工作階段查無第一份文件。
- Windows 既有 Python 3.12.14 虛擬環境實跑 pytest，28 通過、0 失敗、0 略過，含 V0.1 原有 9 項。pip check 無依賴衝突。start.cmd 以連接埠 18502 啟動，首頁 200、/_stcore/health 為 200 且內容為 ok。
- 真實文件採 Microsoft 官方公開 PDF，從原網址下載到記憶體；Git 僅保存來源及觀測結果。以下頁數為成功取得文字的位置數，兩份均無低文字量警示。這兩次觀測不構成準確率評估。

| 原件 | 解析、分類與搜尋 |
| --- | --- |
| [Microsoft 2024 Environmental Sustainability Report](https://cdn-dynmedia-1.microsoft.com/is/content/microsoftcorp/microsoft/msc/documents/presentations/CSR/Microsoft-2024-Environmental-Sustainability-Report.pdf) | 88 頁；永續報告書。標題及環境主題訊號位於第 1、2 頁；搜尋 scope 1 命中 7 頁。 |
| [2024 Environmental Sustainability Report Data Fact Sheet](https://cdn-dynmedia-1.microsoft.com/is/content/microsoftcorp/microsoft/msc/documents/presentations/CSR/2024-Environmental-Sustainability-Report-Data-Fact.pdf) | 23 頁；混合型。第 2、3 頁有分範疇排放資料，第 8 頁命中盤查及邊界訊號；搜尋 scope 1 命中 10 頁。 |

### 查核範圍與更新

[sustainability/baseline.json](sustainability/baseline.json) 收錄 12 筆官方來源，各筆記載官方連結、章節、日期、適用條件、效力、人工核對時間及範圍。日期無從核實者為 null。基準只保存書目、自撰摘要及查核項目。證交所作業辦法第 2 條 1 項、環境部盤查登錄及查驗管理辦法第 4 條 1 項、GRI 2-3 的 a、c、d 共 3 項，合計 5 項人工核實的查核問題。僅供下一階段逐項比對，尚未產生個案判定。

另查閱金管會、櫃買中心、氣候變遷署、全國法規資料庫、GHG Protocol、ISSB S1/S2 與 ISO 的公開資料。S2 原始版本及 2027 年生效的修正分列。個別法域的採用規定待查。ISO 僅查閱官方摘要與版本，無全文授權或逐條查核。

12 筆來源均已經網頁查閱，其中 11 筆成功通過應用程式的直接下載並保存 SHA-256 與觀測時間。ISO 的直接下載失敗。比較原始回應內容可偵測網頁異動，也可能因版面或動態內容產生差異。五分鐘快取按工作階段保存；逾時、來源不可用時保留最近的成功資料。首次觀測、變更、失敗回退及候選異動不修改正式規則已測試。已核准的條文異動需人工回查、修改 Git 基準並提交。重啟會失去使用者文件與暫存觀測，仍可由 Git 基準建立知識庫。

### 邊界及限制

- 輸入及下載上限 24 MiB、總處理 30 秒、最多三次轉址、PDF 500 頁、Office 解壓合計 64 MiB / 3000 個項目、輸出至多 200 萬字元 / 3 萬個位置。每個網站程序最多兩個並行解析工作。Linux 子程序另設位址空間限制，尚未在 Streamlit Community Cloud 實測。
- HTTP(S) 僅使用公開位址，檢查全部 DNS 候選後以數字 IP 連線，HTTPS 保留原主機供憑證驗證。逐跳檢查、不接受 HTTPS 降級、代理或壓縮下載。測試涵蓋非 HTTP、本機／私網／metadata、內部轉址、實際傳入連線池的 IP、工作逾時處理與封裝數量上限。
- 測試文件涵蓋童話、偽裝檔名、關鍵詞堆砌、中英詞彙、試算表公式及空白 PDF。未提供 OCR、動態網頁、舊 Office 二進位格式、圖表或文字框解析。PDF 文字層可讀性以字數初篩，複雜版面及編碼仍需核對。非童話且證據不足的文件可能進入待判，不會自動判為合規。
- 本階段零付費、未呼叫 AI API。未推送遠端。V0.2 交付至此。
