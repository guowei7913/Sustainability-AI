import hashlib
import os
from pathlib import Path
from threading import BoundedSemaphore
from time import monotonic

import streamlit as st

from sustainability.pdf_wrapper import VERSION, analyze_pdf, check_upload_privacy, pages
from sustainability.provider import reserve_call
from sustainability.pdf_dashboard import show_dashboard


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
st.html(Path(__file__).resolve().parent / "sustainability" / "style.css")
st.title("Sustainability AI")
st.caption(f"分析版本 {VERSION}")
if st.session_state.get("analysis_version") != VERSION:
    st.session_state.pop("report",None)
    st.session_state.pop("dashboard",None)
    st.session_state.analysis_version = VERSION
st.write("上傳公開永續報告或溫室氣體盤查 PDF，查看揭露品質分數、原文證據與改善建議。此入口僅支援 PDF。")
st.caption("選檔即上傳本站檢查。公開文件也可能含個資，請先移除姓名、照片、簽名、聯絡方式及敏感或機密資料。")
upload=st.file_uploader("選擇 PDF（最多 50 MB，即 50,000,000 位元組、500 頁）",type=["pdf"],max_upload_size=50)
key=setting("GEMINI_API_KEY")
enabled=setting("GEMINI_FREE_PDF_ENABLED")=="1" and bool(key)
if not enabled:
    st.info("此站尚未啟用 PDF 分析服務。")
digest=hashlib.sha256(upload.getbuffer()).hexdigest() if upload else ""
validated_id, pdf_error = st.session_state.get("pdf_validation", (None, ""))
if validated_id != digest:
    st.session_state.pop("report",None)
    st.session_state.pop("dashboard",None)
    pdf_error = ""
    if upload:
        try:
            with capacity():
                check_upload_privacy(pages(upload.getvalue()) or ())
        except ValueError as exc:
            pdf_error = str(exc)
    # 驗證完成後才一併保存文件識別碼與結果，避免重新執行時沿用中斷狀態。
    st.session_state.pdf_validation = (digest, pdf_error)
valid_pdf = bool(digest) and not pdf_error
if pdf_error:
    st.error(pdf_error)
st.write("開始分析後，完整 PDF 會送至 AI 平台中分析。免費服務可能使用輸入與回覆改善產品，並由人工審閱。")
with st.expander("隱私與資料處理聲明", expanded=False):
    st.write("使用資格：須年滿 18 歲，目前在台灣以專業用途進行教育活動，並有權將完整文件傳送給第三方 AI 分析服務。免費服務可能保留輸入與回覆，並由人工審閱。")
    st.write("限台灣成年專業使用者，禁止消費用途。本站僅篩查部分文字格式，無法保證辨識姓名、圖像、附件或中繼資料，不會自動遮蔽。請自行確認已完整去識別化，僅加黑框仍可能保留底層文字。")
    st.write("超過 24 MiB 的 PDF 會先分段上傳至第三方暫存。分析完成或失敗時，本站會嘗試刪除已取得識別碼的檔案。若中斷或刪除失敗，服務商會在上傳 48 小時後自動刪除暫存檔。此期限不適用於免費服務另行保留的輸入與回覆。")
    st.markdown("[第三方服務提供者與隱私政策](https://policies.google.com/privacy?hl=zh-TW) · [免費服務條款與資料用途](https://ai.google.dev/gemini-api/terms)")
consent=st.checkbox("本人年滿 18 歲、位於台灣，基於專業教育用途使用，已確認整份 PDF 可公開且不含個資、敏感或機密資訊，並有權且同意依上述聲明傳送完整文件。",key="pdf_consent_"+digest)
if st.button("開始分析",type="primary",disabled=not (enabled and valid_pdf and consent) or "report" in st.session_state):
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
                dashboard = {}
                st.session_state.report=analyze_pdf(upload.getvalue(),key,dashboard=dashboard)
                st.session_state.dashboard = dashboard
        except ValueError as exc:
            st.error(str(exc))
        finally:
            slot.release()
if "report" in st.session_state:
    if st.session_state.get("dashboard"):
        show_dashboard(st.session_state.dashboard)
    else:
        st.text(st.session_state.report)
    st.download_button("下載 Markdown 報告",st.session_state.report,"文件評估.md","text/markdown")
