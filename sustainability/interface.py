"""課堂示範、結果彙整與下載；資料限當前工作階段。"""
from collections import Counter
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import streamlit as st
from openpyxl import load_workbook

from .compliance import analyze
from .inventory import CUSTOM, audit, disclosed_subtotals
from .presentation import fields, finding
from .provider import PUBLIC_DEMO
from .reports import LIMITATION, export, snapshot
from .screening import assess
from .search import build
from .worker import run

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def reset():
    ai_calls = st.session_state.get("ai", {}).get("calls", 0)
    for key in ("document", "reg_index"):
        item = st.session_state.get(key)
        if item is not None:
            (item[-1] if key=="document" else item).close()
    st.session_state.clear()
    if ai_calls:
        st.session_state.ai = {"calls": ai_calls}


def clear_document():
    previous = st.session_state.pop("document", None)
    if previous:
        previous[-1].close()
    if "ai" in st.session_state:
        st.session_state.ai = {"calls": st.session_state.ai.get("calls", 0)}
    for key in ("profile","assessment","confirmed_type","public_demo"):
        st.session_state.pop(key,None)
    st.session_state.doc_key = uuid4().hex


def replace_document(doc):
    clear_document()
    result = assess(doc["rows"])
    st.session_state.assessment = result
    label,evidence = result.primary,result.evidence
    index = build(doc["rows"])
    st.session_state.document = (doc["source"],label,evidence,doc["warnings"],index)


def demo():
    st.caption("以下為自製教學資料。載入後執行本機規則與 Python 計算，會取代本工作階段的文件。")
    if st.button("載入台灣企業報告示範"):
        replace_document({"source":"教學案例｜青禾製造（虛構企業）","warnings":[], "rows":[
            *PUBLIC_DEMO,
            ("第 3 頁","本公司永續報告諮詢信箱：report@example.org")]})
        st.session_state.public_demo = True
        st.session_state.profile = {"所在地":"台灣","上市櫃":"上市","報告年度":"2024","產業":"製造業",
                                   "GRI":"自願採用","版本比對日":"2025-08-01"}
        st.success("已載入教學條件，可開啟分析結果。")
    if st.button("載入錯誤碳清冊示範"):
        clear_document()
        try:
            with st.spinner("讀取示範清冊"):
                doc = run("file","教學案例｜錯誤清冊.xlsx",(ASSETS/"inventory-example.xlsx").read_bytes())
        except (ValueError,OSError):
            st.error("示範清冊未載入，已清除前份文件。請稍後重試或使用碳盤查頁的範本。")
            return
        replace_document(doc)
        st.success("已載入清冊，可開啟碳盤查或分析結果。")
    st.write("規範比較案例：開啟「規範比較」，對照台灣指定查驗與 GRI 外部確信揭露。")


def extended_template():
    book = load_workbook(ASSETS/"inventory-template.xlsx")
    sheet = book["盤查"]
    for i, field in enumerate(CUSTOM,14):
        cell = sheet.cell(1,i,field)
        cell._style = sheet["M1"]._style
        sheet.column_dimensions[cell.column_letter].width = 20
    guide = book["填寫說明"]
    guide.append(["自訂係數","代碼 CUSTOM-CO2e；N:U 填 kgCO2e／活動單位係數、分母、地區、年度、來源、方法、範疇及係數GWP基準。K 欄盤查基準須一致（AR4/5/6）。"])
    guide.append(["固定燃燒","美國 2024、Scope 1、固定燃燒、AR5。US-DIESEL2 或 US-GASOLINE 用 L 或 galUS；US-NATGAS 用 scf。"])
    guide.append(["冷媒","R32-AR5、R410A-AR5 或 HFC134a-AR5 僅接受實際逸散量 kg 或 t。"])
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def results_page():
    doc = st.session_state.get("document")
    if not doc or doc[1] in ("不相關文件","資訊不足或無法判定"):
        st.info("請先匯入可辨識的文件，或從首頁載入示範案例。")
        return
    profile = st.session_state.get("profile",{})
    findings = analyze(doc[-1],profile,st.session_state.get("pending",set())) if profile else []
    rows, totals = audit(doc[-1])
    if not rows:
        rows = disclosed_subtotals(doc[-1])
    st.text(doc[0])
    st.write("文件分類",doc[1])
    if profile:
        with st.expander("已確認企業條件"):
            fields(profile)
    if findings:
        counts = Counter(r["狀態"] for r in findings)
        st.subheader("查核結果分布")
        st.bar_chart([{"狀態":k,"項目數":v} for k,v in counts.items()],x="狀態",y="項目數",color="#17634D",horizontal=True)
        st.subheader("優先複核")
        priority = [r for r in findings if r["狀態"] in ("疑似不符合","可改善")]
        if not priority:
            st.write("目前沒有列為疑似不符合或可改善的項目。證據不足仍需補件。")
        else:
            st.dataframe([{k:r[k] for k in ("ID","查核項目","狀態","原因","改善與證據要求")} for r in priority])
        selected = st.selectbox("逐項查閱證據與來源",findings,format_func=lambda r:r["ID"]+"　"+r["查核項目"])
        finding(selected)
    if rows:
        st.subheader("排放計算與差異")
        st.dataframe(rows)
        if totals:
            st.bar_chart([{"範疇及方法":k,"tCO₂e":float(v)} for k,v in totals.items()],
                         x="範疇及方法",y="tCO₂e",color="#17634D")
    st.caption(LIMITATION)
    if not findings and not rows:
        st.info("尚無分析結果。請先至永續分析確認企業條件。")
        return
    if st.button("產生本次報告",type="primary"):
        report = snapshot(doc,profile,findings,rows,totals)
        with st.spinner("正在產生 PDF 與 Excel"):
            pdf, xlsx = export(report)
        st.download_button("下載 PDF 報告",pdf,"Sustainability-AI.pdf","application/pdf",on_click="ignore")
        st.download_button("下載 Excel 明細",xlsx,"Sustainability-AI.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",on_click="ignore")
