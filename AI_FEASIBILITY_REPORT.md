# Sustainability AI 免費 AI 可行性評估

評估基準為本機 checkpoint `126a08c`。範圍限於現有檢索、證據選取介面及官方公開文件。未使用金鑰、查詢私人專案額度、傳送報告或部署網站。

## 建議與適用對象

**首選方案：FTS5 取回候選引文，再由 Gemini 免費層選取相關證據。** 最小可行用途是限定台灣成年專業使用者、只處理事先檢查過的公開示範段落，並取得外傳同意。Gemini 可以從中英文候選段落選出最相關的一段，也可以棄答。保留本機查核規則、原文位置與 Python 碳排驗算。這個用途可以驗證模型是否比永遠選第一段更有幫助，無需另建向量資料庫或執行大型模型。真實效果尚待授權測試。

**備援方案：公開站使用現有 FTS5、規則及人工核對引文。** 此模式可供一般訪客分析私人上傳文件，全程不送外部模型。受眾或所在地無法確認、未同意外傳、未設定金鑰、達限或回覆無效時都使用同一模式，畫面標示「規則分析」。若公開站必須維持匿名且全球可用，這就是適合現在提供的服務；受限的 Gemini 示範應另設可管控受眾的入口。單純勾選同意外傳，無法解決受眾與地區限制。[Gemini API 附加條款](https://ai.google.dev/gemini-api/terms)

## 官方條件與對本案的影響

| 項目 | 核實結果與決策 |
| --- | --- |
| 免費資格與模型 | 台灣列入可用地區。具資格的專案可以使用免費層，部分專案須先完成驗證。官方定價表列出 `gemini-3.5-flash-lite` 標準文字輸入及輸出免費。現行程式預設的 `gemini-2.5-flash` 已列入淘汰表，官方記載自 2026-12-01 起轉送到前述模型；未來應明確指定已查證的模型 ID。個人聊天訂閱無法證明 API 專案具有額度。[地區](https://ai.google.dev/gemini-api/docs/available-regions) · [模型價格](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite) · [模型淘汰表](https://ai.google.dev/gemini-api/docs/deprecations) |
| 配額與費用 | 限制依專案、模型與層級而異，涉及每分鐘請求、每分鐘 token 與每日請求。每日配額依太平洋時間午夜重設，同專案換金鑰仍共享配額。實際值以 AI Studio 的專案頁為準，官方未保證可用容量。本次無該專案的實際數字。只採未連結帳務的免費專案，遇 429 停用本次 AI 輔助；升級需另外設定帳務，不建立付費備援。[使用限制](https://ai.google.dev/gemini-api/docs/rate-limits) · [帳務](https://ai.google.dev/gemini-api/docs/billing) |
| 公開網站 | 條款限定專業或商業開發用途，使用者須年滿 18 歲，且不得用於面向或可能由未滿 18 歲者存取的服務。僅能向可用地區提供服務；向歐洲經濟區、瑞士或英國使用者提供 API 用戶端須用付費服務。課程用途本身無法證明資格，伺服器設在可用地區也無法證明受眾資格。[使用限制與年齡條款](https://ai.google.dev/gemini-api/terms) |
| 隱私 | 以台灣免費專案為例，Google 可將輸入與輸出用於改進產品，可能由人工審閱。條款要求避免提交個資、機密或敏感資料。即使企業報告已公開，仍須排除姓名、個人信箱等內容；最省事的做法是只允許預先檢過的示範文字，且使用者同意後才送出。[免費服務資料條款](https://ai.google.dev/gemini-api/terms#unpaid-services) |
| 中英文能力 | Google 列出繁體中文與英文支援，足以將雙語證據選取列為候選用途。這項語言支援沒有提供台灣永續揭露準確率。授權驗證應用已知答案的繁中、英文及跨語言案例，包含否定句、過期年度及無相關證據，分開記錄取回率、選對率與棄答。[Google 模型語言清單](https://docs.cloud.google.com/gemini/platform/models/google-models) |
| Streamlit Community Cloud | 現有 Provider 用 Python 標準函式庫從伺服器送出 HTTPS 請求，模型運算在 Google。Community Cloud 可在應用程式設定保存 secrets，金鑰無須進入 Git 或前端。架構上相容，尚未實測該部署的對外連線、金鑰或模型；記憶體計數器在程序重啟後重置，不能充當供應商的硬性額度。[Streamlit secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management) · [Google 金鑰說明](https://ai.google.dev/gemini-api/docs/api-key) |

## checkpoint 的實際能力與驗證界線

- **候選取回。** `sustainability/search.py` 提供 SQLite FTS5 字詞檢索，含中文單字、雙字及英文詞，並核對原文片語。它能保留引文位置；若同義詞或譯名沒有進入候選集，後端模型也找不回那段證據。可先採既有規則的中英文查詢詞。
- **模型選取。** `sustainability/provider.py` 的 GeminiProvider 需要金鑰與明確授權，以 REST 傳入規則 ID、查核方法與最多三段、每段 250 字元的候選文字。封包上限 2,000 字元，輸出上限 128 tokens，連線逾時設定 8 秒。回覆限定為規則 ID 與引文索引。本機核對欄位、ID 與索引範圍後才取回原始引文。索引合法只證明引文存在，其主體、範圍及年度仍須由規則或使用者核對。
- **限制與降級。** 既有設計每工作階段最多五次未命中快取的嘗試，單程序滾動 24 小時最多二十次。這是應用程式自行設定的上限。無金鑰、未授權、錯誤、拒答或無有效索引時，保留本機結果。建議真實模型啟用時在快取鍵納入模型版本，並在畫面區分模型選取、規則證據與無可用引文。
- **目前入口。** 工作台連接的是 MockProvider，固定回傳第一個候選索引。這只能驗證資料流。尚未證實真實 Gemini 的雙語選取品質、延遲、專案資格或可用額度；本次只做靜態檢視與官方文件查證，未改程式、未執行部署。新增費用為零，真實 AI API 呼叫零次。
