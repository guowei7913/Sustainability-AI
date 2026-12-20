import streamlit as st
from sustainability.interface import demo, reset, clear_document, replace_document, results_page, extended_template
from sustainability.presentation import fields
from sustainability.workbench import analysis_page, inventory_page, comparison
from sustainability.compliance import source_impact
from sustainability.catalog import sources, check
from sustainability.worker import run
from sustainability.screening import screen
from sustainability.search import build, hybrid_search, search

from sustainability.classification import classify

st.set_page_config(page_title="Sustainability AI｜企業永續與碳管理分析平台", layout="wide")
sections = {
    "首頁":"匯入文件、檢索原文，或選用課堂示範。",
    "永續分析":"確認企業條件後，逐項檢視規範及文件證據。",
    "碳盤查":"依活動量、地區及年度驗算排放，分開呈現未驗證係數。",
    "規範比較":"依同一主題對照台灣與國際規範。",
    "法規更新":"檢索官方來源與已驗證基準，按需檢查來源異動。",
    "分析結果":"檢視查核分布、排放明細及可下載報告。",
    "操作說明":"了解資料處理方式、支援格式與系統限制。",
}
st.sidebar.title("Sustainability AI")
st.sidebar.caption("企業永續與碳管理分析平台")
page = st.sidebar.radio("工作台", list(sections))
st.title(page)
st.caption(sections[page])
if page == "首頁":
    st.header("企業永續與碳管理分析平台")
    left,right = st.columns(2)
    with left.container(border=True):
        st.subheader("永續報告書查核")
        st.write("上傳報告後確認企業條件，依適用條文查看證據與建議。")
    with right.container(border=True):
        st.subheader("溫室氣體盤查")
        st.write("匯入清冊，核對活動量、係數、範疇與原報排放量。")
    with st.expander("從示範案例開始"):
        demo()
    st.subheader("文字片段初篩")
    st.write("貼上繁體中文摘錄，依關鍵詞組合辨識文件類別。結果僅供初篩。")
    excerpt = st.text_area("文件摘錄", max_chars=10000, height=160)
    if st.button("辨識片段", type="primary"):
        result = classify(excerpt)
        st.write(result.label)
        if result.evidence:
            st.caption("命中詞：" + "、".join(result.evidence))


    st.subheader("文件匯入與搜尋")
    upload = st.file_uploader("選擇文件（最多 24 MiB）", type=["pdf", "xlsx", "docx"], max_upload_size=24)
    url = st.text_input("或輸入公開網址")
    if st.button("解析並建立索引"):
        clear_document()
        try:
            if bool(upload) == bool(url):
                raise ValueError("請選擇一個檔案或一個網址")
            with st.spinner("正在擷取原文、分類並建立索引"):
                doc = run("file", upload.name, upload.getvalue()) if upload else run("url", url)
                replace_document(doc)
        except (ValueError, OSError) as err:
            message = str(err)
            actions = [("OCR","沒有可擷取的文字，請先 OCR 再匯入。"),
                       ("超過","文件超過處理限制，請縮小檔案或分批上傳。"),
                       ("拒絕","此網址或轉址遭阻擋，請改用可公開存取的官方原件。"),
                       ("稍後","目前解析工作已滿，請稍後重試。"),
                       ("格式","內容格式無法解析，請重新存成 PDF、DOCX 或 XLSX。")]
            st.error(next((tip for token,tip in actions if token in message),
                          "匯入未完成。請確認來源可公開讀取，或下載原件後改用檔案匯入。"))
            if bool(upload) == bool(url):
                st.info("請只選一個檔案或只填一個公開網址，再按解析。")
            st.caption("已清除前份文件及其分析結果。")
    if "document" in st.session_state:
        source, label, evidence, warnings, db = st.session_state.document
        st.text(source)
        assessment = st.session_state.assessment
        st.write("主要文件類型",assessment.primary)
        st.write("另含資料","、".join(assessment.categories) or "未辨識到其他類別")
        st.write("可用分析","、".join(assessment.modes) or "待確認，暫停分析")
        st.caption(assessment.uncertainty)
        if assessment.choices:
            options = ["尚未確認",*assessment.choices]
            choice = st.selectbox("人工確認文件類型",options,index=options.index(st.session_state.get("confirmed_type") or "尚未確認"),key="choice_"+st.session_state.doc_key)
            confirmed = None if choice=="尚未確認" else choice
            st.session_state.confirmed_type = confirmed
            st.session_state.document = (source,confirmed or assessment.primary,evidence,warnings,db)
        with st.expander("分類依據及擷取限制"):
            if evidence:
                st.table([{"判讀依據":kind,"來源位置":loc,"原文":q} for kind,items in evidence.items() for loc,q in items])
            for warning in warnings:
                st.warning(warning)
        if warnings:
            st.caption("部分頁面文字量不足，請人工查看原頁。不能據此判定缺漏揭露或必須 OCR。")
        phrase = st.text_input("搜尋原文", max_chars=120)
        if phrase:
            hits = search(db, phrase)
            st.caption(f"精確比對：顯示 {len(hits)} 處，最多 20 處")
            for loc, body in hits:
                st.text(loc)
                st.text(body)
            with st.expander("語意與跨語延伸檢索（本機混合檢索）"):
                sem_hits = hybrid_search(db, phrase, limit=8)
                if sem_hits:
                    for item in sem_hits:
                        flag_note = f"｜提示：{'、'.join(item['flags'])}" if item["flags"] else ""
                        st.text(f"{item['location']}（{item['method']}，分數 {item['score']}）{flag_note}")
                        st.text(item["body"])
                else:
                    st.caption("未檢索到語意相近段落。")
elif page == "永續分析":
    try:
        analysis_page()
    except ValueError:
        st.warning("分析暫時無法完成，請核對條件或稍後重試。")
elif page == "碳盤查":
    inventory_page()
    with st.expander("燃料與自訂係數填寫說明"):
        st.write("美國 2024 固定燃燒使用 EPA 表 1，可分別核對三種氣體。自訂係數需另填來源與適用條件。")
        st.download_button("下載進階清冊範本",extended_template(),"Sustainability-AI-template.xlsx")
elif page == "規範比較":
    st.dataframe(comparison(),hide_index=True)
    st.info("教學案例：公告指定查驗者須核對查驗機構及保證等級；GRI 2-5 則查核組織對外部確信的政策與做法。")
elif page == "分析結果":
    try:
        results_page()
    except Exception:
        st.warning("分析或匯出未完成，請核對清冊格式與資料量，或稍後重試。")
elif page == "操作說明":
    st.subheader("使用流程")
    st.write("首頁匯入或載入案例 → 確認分析條件或驗算清冊 → 開啟分析結果下載報告。")
    st.subheader("資料與隱私")
    st.write("上傳內容在本次工作階段處理。重新開始會清除本次索引、企業條件及分析狀態。公開網址及官方來源檢查會對指定站點提出請求。")
    st.write("公開分析使用本機規則。管理者啟用受限示範後，受邀使用者可逐次同意將指定公開教材引文傳送至 Gemini。上傳文件僅供本機分析。")
    st.subheader("來源與限制")
    st.write("法規更新頁提供官方連結與版本。單檔最多 24 MiB、PDF 最多 500 頁，解析限時 30 秒。未支援 OCR 或完整 ISO 逐條查核。")
    st.link_button("EPA 2024 排放係數及 GWP","https://www.epa.gov/system/files/documents/2024-02/ghg-emission-factors-hub-2024.pdf")
elif page == "法規更新":
    records = sources()
    if "reg_index" not in st.session_state:
        st.session_state.reg_index = build([(r["url"], " ".join([r["title"], r["section"], r["evidence"], *r["checks"]])) for r in records])
    query = st.text_input("搜尋規範或查核項目", max_chars=120)
    if query:
        st.table(search(st.session_state.reg_index, query))
    record = st.selectbox("官方來源", records, format_func=lambda r: r["publisher"] + "｜" + r["title"])
    fields({"發布機構":record["publisher"],"規範":record["title"],"版本":record["version"],"條文":record["section"],
            "適用對象":record["audience"],"來源證據":record["evidence"],"核對狀態":record["status"]})
    st.link_button("查閱官方來源",record["url"])
    st.caption("來源檢查只比對網頁內容；正式規則須經人工核准。")
    if record["url"] in st.session_state.get("pending",set()):
        ids,_ = source_impact(record,{}, "待確認")
        st.warning("前次來源檢查待確認。影響項目：" + ("、".join(ids) or "目前沒有正式查核項目"))
    if st.button("檢查來源變更"):
        item, status = check(record, st.session_state.setdefault("observations", {}))
        st.write(status)
        if item:
            with st.expander("技術資訊：最近成功時間與 SHA-256"):
                fields({"成功時間":item.get("checked"),"目前雜湊":item.get("hash"),"上次雜湊":item.get("previous")})
        affected, uncertain = source_impact(record, item, status)
        pending = st.session_state.setdefault("pending", set())
        if uncertain:
            pending.add(record["url"])
            st.warning("來源無法確認或內容異動；條文是否修正仍待核實。受影響：" + "、".join(affected))
        else:
            pending.discard(record["url"])

st.sidebar.button("清除資料並重新開始",on_click=reset)
