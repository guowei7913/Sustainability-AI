import hashlib
import os
from threading import BoundedSemaphore
from time import monotonic

import streamlit as st

from sustainability.pdf_wrapper import analyze_pdf
from sustainability.provider import reserve_call


@st.cache_resource
def capacity():
    return BoundedSemaphore(1)


def setting(name):
    if os.environ.get(name):
        return os.environ[name]
    try:
        return st.secrets.get(name, "")
    except FileNotFoundError:
        return ""


st.set_page_config(page_title="Sustainability AI｜PDF 評估")
st.title("Sustainability AI")
st.write("上傳公開永續報告或溫室氣體盤查 PDF，查看揭露品質分數、原文證據與改善建議。此入口僅支援 PDF。")
upload=st.file_uploader("選擇 PDF（最多 24 MiB、500 頁）",type=["pdf"],max_upload_size=24)
key=setting("GEMINI_API_KEY")
enabled=setting("GEMINI_FREE_PDF_ENABLED")=="1" and bool(key)
if not enabled:
    st.info("此站尚未啟用 PDF 分析服務。")
digest=hashlib.sha256(upload.getbuffer()).hexdigest() if upload else ""
if st.session_state.get("document_id")!=digest:
    st.session_state.document_id=digest
    st.session_state.pop("report",None)
with st.expander("隱私與資料處理聲明", expanded=False):
    st.write("開始分析後，完整 PDF 會送至 Google Gemini。免費服務可能使用輸入與回覆改善產品，並由人工審閱。")
    consent=st.checkbox("我年滿 18 歲，目前在台灣以專業用途使用，有權傳送這份公開且不含個資或機密的 PDF，並同意上述處理。",key="consent_"+digest)
if st.button("開始 AI 分析",type="primary",disabled=not (enabled and digest and consent) or "report" in st.session_state):
    slot=capacity()
    if monotonic()-st.session_state.get("last",-60)<15:
        st.info("請在上次請求十五秒後再試。")
    elif not slot.acquire(blocking=False):
        st.info("目前有文件分析中，請稍後再試。")
    else:
        try:
            reserve_call()
            st.session_state.last=monotonic()
            with st.spinner("正在閱讀原始 PDF 並核對評分與引文…"):
                st.session_state.report=analyze_pdf(upload.getvalue(),key)
        except ValueError as exc:
            st.error(str(exc))
        finally:
            slot.release()
if "report" in st.session_state:
    st.text(st.session_state.report)
    st.download_button("下載 Markdown 報告",st.session_state.report,"文件評估.md","text/markdown")
