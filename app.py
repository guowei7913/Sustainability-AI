import streamlit as st

from sustainability.classification import classify

st.set_page_config(page_title="Sustainability AI｜分析工作台", layout="centered")
sections = {
    "文件上傳": "PDF、Word、Excel 與公開網址解析尚未開放。",
    "永續分析": "逐項揭露比對與台灣、國際規範差異比較尚未開放。",
    "碳盤查": "排放量重算與數據一致性檢查尚未開放。",
    "法規更新": "尚未收錄正式條文。官方來源匯入、版本管理與更新尚未開放。",
    "分析結果": "報告產生與下載尚未開放。",
}
st.sidebar.title("Sustainability AI")
st.sidebar.caption("產業永續發展課程 · V0.1")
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
