from pathlib import Path

import streamlit as st

from .compliance import analyze, rules, suggestions
from .presentation import finding
from .provider import GeminiProvider, approved_refs, upload_refs
from .inventory import audit, disclosed_subtotals
from .search import hybrid_search


def comparison():
    table = [
        ("適用對象", "上市、上櫃或另經公告之排放源", "GRI 適用各類組織；ISSB 以報導個體為單位", "TW-01", "GRI-01"),
        ("強制性", "上市櫃規章及公告納管義務各有條件", "自願採用、企業承諾及法域採用須分辨", "ENV-01", "S1-01"),
        ("揭露目的", "盤查登錄提供主管機關排放資料", "ISSB 提供資本提供者決策資訊", "ENV-03", "S1-02"),
        ("重大性", "上市報告揭露經濟、環境及人群之重大影響", "GRI 關注影響；ISSB 關注企業前景", "TW-02", "MAT-01"),
        ("報導邊界", "依核准之設立、登記或營運邊界", "GHG Protocol 須說明組織整併方式", "ENV-01", "GHG-01"),
        ("排放分類", "納管須區分直接及外購電力或蒸汽間接排放", "GHG 採三範疇，ISO 按直接及間接類別區分，無法僅依編號互換", "ENV-01", "S2-01"),
        ("揭露項目", "上市報告須提供 GRI 對照索引", "GRI 3 說明重大主題及管理情形", "TW-03", "MAT-03"),
        ("查驗", "公告指定者需許可機構及合理保證", "GRI 2-5 要求揭露外部確信政策及做法", "ENV-09", "GRI-07"),
        ("生效時間", "盤查辦法本版 2025-12-19 生效", "GRI 2021 版適用於 2023 起發布的報告；ISSB 原版按 2024 起年度期間", "ENV-02", "S1-01"),
    ]
    catalog = {r.id:r for r in rules()}
    def reference(key):
        r=catalog[key]
        timing = r.effective or "無統一法定生效日"
        return f"{r.standard}｜{r.version}｜{r.article}｜對象：{r.condition}｜本版時點：{timing}（早期義務另核）\n{r.url}"
    extras = {"適用對象": ("OTC-02","ENV-01"),"重大性":("S1-02",),"生效時間":("GRI-03",)}

    records = []
    for topic, local, foreign, left, right in table:
        local_refs = [reference(left)]
        intl_refs = [reference(right)]
        for key in extras.get(topic,()):
            (local_refs if key.startswith(("OTC","ENV")) else intl_refs).append(reference(key))
        if topic=="適用對象":
            intl_refs.append(reference("S1-02"))
        if topic=="排放分類":
            foreign="GHG Protocol 分列直接與能源間接排放。ISO 14064-1 的公開摘要涵蓋組織層級排放及移除；未核對授權條文或類別逐項對應。"
            intl_refs=["GHG Protocol Corporate Standard｜2004 修訂版｜第4、9章｜採用者，無統一法定生效日\n"+catalog["GHG-01"].url,
                       "ISO 14064-1:2018｜官方 Abstract｜組織層級｜2018-12 出版；無已核實統一強制時點\nhttps://www.iso.org/standard/66453.html"]
        records.append({"面向":topic,"台灣":local,"國際":foreign,"台灣來源":"\n".join(local_refs),"國際來源":"\n".join(intl_refs)})
    return records


def inventory_page():
    for file, label in [("template","下載空白範本"), ("example","下載測試清冊")]:
        path = Path(__file__).resolve().parents[1] / "assets" / f"inventory-{file}.xlsx"
        st.download_button(label, path.read_bytes(), file_name=path.name)
    st.caption("在首頁匯入清冊，再回此頁驗算。Scope 2 公用售電業與市場法不可合併。冷媒須使用已逸散質量及經確認的 GWP。")
    doc = st.session_state.get("document")
    if doc and doc[1] in ("環境與排放揭露資料表","碳盤查清冊", "混合型文件", "組織型溫室氣體盤查報告", "永續報告書"):
        rows, totals = audit(doc[-1])
        if rows:
            st.dataframe(rows)
            st.table([{"邊界與方法":k,"小計 tCO₂e":v} for k,v in totals.items()]) if totals else st.caption("沒有可列入小計的數值。")
        else:
            st.write("缺少範本格式的原始活動資料，未執行排放量重算。")
            summaries = disclosed_subtotals(doc[-1])
            if summaries:
                st.write("揭露值小計核對")
                st.dataframe(summaries)
    st.caption("ISO 14064-1:2018 以組織排放及移除為範圍；本工具僅引用官方摘要，未查核各分類條文。")
    st.link_button("ISO 公開摘要", "https://www.iso.org/standard/66453.html")


def analysis_page():
    doc = st.session_state.get("document")
    if not doc or doc[1] in ("不相關文件", "資訊不足或無法判定"):
        st.info("請先匯入可辨識的永續或盤查文件。")
        return
    db = doc[-1]
    identity_evidence = []
    hint = suggestions(db,identity_evidence)
    if identity_evidence and "上市櫃" not in hint:
        with st.expander("掛牌身分待確認：相關原文與位置"):
            st.table([{"位置":loc,"原文":q} for loc,q in identity_evidence[:30]])
    confirmed = st.session_state.get("profile",{})
    if hint:
        with st.expander("查看企業條件線索與原文"):
            st.table([{"條件":k,"候選值":v,"位置":loc,"原文":q} for k,(v,loc,q) in hint.items()])
    with st.form("profile_" + st.session_state.get("doc_key", "")):
        p = {}
        for field, options in {"所在地":["台灣","其他"],"上市櫃":["上市","上櫃","其他"],
                "產業":["製造業","非製造業"],"納管":["是","否"],"指定查驗":["是","否"],
                "主張例外":["是","否"], **{k:["自願採用","企業承諾","法域要求（使用者確認）","未採用"]
                                       for k in ("GRI","ISSB","GHG Protocol")}}.items():
            choices = ["", *options]
            candidate = confirmed.get(field,hint.get(field, ("",))[0]).replace("臺灣","台灣")
            p[field] = st.selectbox(field, choices, index=choices.index(candidate) if candidate in choices else 0,
                                    format_func=lambda x:x or "待確認")
        for field in ("報告年度","盤查年度","規模","組織邊界"):
            p[field] = st.text_input(field, value=confirmed.get(field,hint.get(field, ("",))[0]))
        for field, label in [("期間起日","ISSB 年度報導期間起日"),("版本比對日","報告發布／永續報告申報版本比對日"),("盤查申報日","盤查申報版本比對日")]:
            day = st.date_input(label, value=confirmed.get(field) or None)
            p[field] = day.isoformat() if day else None
        submitted = st.form_submit_button("確認條件並查核")
    if submitted:
        if any(p[k] and not (len(p[k])==4 and p[k].isascii() and p[k].isdigit()) for k in ("報告年度","盤查年度")):
            st.error("年度請填四位西元年。")
            st.session_state.pop("profile", None)
        else:
            st.session_state.profile = p
    if "profile" in st.session_state:
        results = analyze(db, st.session_state.profile, st.session_state.get("pending", set()))
        st.dataframe([{k:v for k,v in r.items() if k in ("ID","規範","查核項目","狀態","原因")} for r in results])
        row = st.selectbox("查看原文及查核方法", results, format_func=lambda r:r["ID"]+" "+r["查核項目"])
        finding(row)
        st.caption("上方結果來自本機規則分析。")
        if not row["引文"]:
            with st.expander("以本機混合語意檢索尋找相關段落"):
                candidates = hybrid_search(db, f"{row['查核項目']} {row['改善與證據要求']}", limit=5)
                if candidates:
                    st.caption("本機混合檢索候選（僅供人工複核，不自動判定合規）。")
                    for item in candidates:
                        flag_note = f"｜提示：{'、'.join(item['flags'])}" if item["flags"] else ""
                        st.text(f"{item['location']}（{item['method']}，分數 {item['score']}）{flag_note}")
                        st.text(item["body"])
                else:
                    st.caption("未檢索到語意相近段落，仍維持證據不足或待確認。")
        is_demo = bool(st.session_state.get("public_demo"))
        if is_demo and approved_refs(row):
            semantic_panel(row, allow_uploaded=False)
        elif not is_demo and upload_refs(row):
            semantic_panel(row, allow_uploaded=True)


def semantic_panel(row, *, allow_uploaded=False):
    try:
        provider = GeminiProvider(st.secrets, authorized=True)
    except FileNotFoundError:
        provider = GeminiProvider(authorized=True)
    if allow_uploaded:
        if not (provider.enabled and provider.allow_uploads and provider.key):
            return
        refs = upload_refs(row)
    else:
        if not (provider.enabled and provider.key and provider.invites):
            return
        refs = approved_refs(row)
    title = "Gemini 語意分析（上傳文件候選引文）" if allow_uploaded else "受邀專業使用者：Gemini 語意分析"
    with st.expander(title):
        st.write("送出後 Google 可能保留輸入與輸出供產品改進或人工審閱。只傳送本項規則 ID、查核方法與下列短引文。")
        st.text(row["ID"] + "　" + row["改善與證據要求"])
        for location, quote in refs.values():
            st.text(f"{location}　{quote}")
        with st.form("gemini_" + st.session_state.doc_key + row["ID"], clear_on_submit=True):
            invite = st.text_input("個人邀請碼", type="password") if (not allow_uploaded or provider.invites) else ""
            eligible = st.checkbox("我已年滿十八歲，目前位於台灣，並以專業身分使用。")
            non_conf = st.checkbox("我確認上述引文不含機密、未公開或個人資料。") if allow_uploaded else True
            consent = st.checkbox("我同意本次將上述規則與引文傳送至 Google Gemini。")
            submit = st.form_submit_button("送出本次語意分析")
        if submit:
            try:
                result = provider.review(row, st.session_state.setdefault("ai", {}), invite=invite,
                                         eligible=eligible, consent=consent,
                                         allow_uploaded=allow_uploaded, non_confidential=non_conf)
            except ValueError as error:
                st.info(str(error))
                return
            st.caption("Gemini 語意輔助，請核對原文。正式查核與排放數值仍採本機結果。")
            for label, (message, cites) in zip(("語意分析", "改善建議"), result):
                st.write(label)
                st.text(message)
                for location, quote in cites:
                    st.text(f"{location}　{quote}")
