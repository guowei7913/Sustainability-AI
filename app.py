import streamlit as st
from uuid import uuid4
from sustainability.workbench import analysis_page, inventory_page
from sustainability.compliance import source_impact
from sustainability.catalog import sources, check
from sustainability.worker import run
from sustainability.screening import screen
from sustainability.search import build, search

from sustainability.classification import classify

st.set_page_config(page_title="Sustainability AI｜分析工作台", layout="centered")
sections = {
    "文件上傳": "可匯入 PDF、DOCX、XLSX 或公開網頁；OCR 尚未開放。",
    "永續分析": "核心項目可逐項初審；完整報告匯出尚未開放。",
    "碳盤查": "支援兩種已核實的換算路徑；其他係數自動套用尚未開放。",
    "法規更新": "可檢查官方來源變更；自動核准新規則尚未開放。",
    "分析結果": "報告產生與下載尚未開放。",
}
st.sidebar.title("Sustainability AI")
st.sidebar.caption("產業永續發展課程 · V0.3")
page = st.sidebar.radio("工作台", list(sections))
st.title(page)
st.info(sections[page])

if page == "文件上傳":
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
        for key in ("document", "ai", "profile"):
            st.session_state.pop(key, None)
        st.session_state.doc_key = uuid4().hex
        try:
            if bool(upload) == bool(url):
                raise ValueError("請選擇一個檔案或一個網址")
            doc = run("file", upload.name, upload.getvalue()) if upload else run("url", url)
            label, evidence = screen(doc["rows"])
            st.session_state.document = (doc["source"], label, evidence, doc["warnings"], build(doc["rows"]))
        except (ValueError, OSError) as exc:
            st.error(str(exc))
    if "document" in st.session_state:
        source, label, evidence, warnings, db = st.session_state.document
        st.text(source)
        st.write(label)
        if evidence:
            st.json(evidence)
        for warning in warnings:
            st.warning(warning)
        phrase = st.text_input("搜尋原文", max_chars=120)
        if phrase:
            hits = search(db, phrase)
            st.caption(f"顯示 {len(hits)} 處，最多 20 處")
            for loc, body in hits:
                st.text(loc)
                st.text(body)
elif page == "永續分析":
    analysis_page()
elif page == "碳盤查":
    inventory_page()
elif page == "法規更新":
    records = sources()
    if "reg_index" not in st.session_state:
        st.session_state.reg_index = build([(r["url"], " ".join([r["title"], r["section"], r["evidence"], *r["checks"]])) for r in records])
    query = st.text_input("搜尋規範或查核項目", max_chars=120)
    if query:
        st.table(search(st.session_state.reg_index, query))
    record = st.selectbox("官方來源", records, format_func=lambda r: r["publisher"] + "｜" + r["title"])
    st.json(record)
    if st.button("檢查來源變更"):
        item, status = check(record, st.session_state.setdefault("observations", {}))
        st.write(status)
        st.json(item)
        affected, uncertain = source_impact(record, item, status)
        pending = st.session_state.setdefault("pending", set())
        if uncertain:
            pending.add(record["url"])
            st.warning("來源無法確認或內容異動；條文是否修正仍待核實。受影響：" + "、".join(affected))
        else:
            pending.discard(record["url"])
