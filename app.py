"""企業永續與碳管理分析平台。"""
import streamlit as st
import base64

from sustainability.assessment import rubric_for, calculate
from sustainability.automatic import consolidated, evaluate, semantic
from sustainability.provider import GeminiProvider
from sustainability.reports import export, snapshot
from sustainability.worker import run

st.set_page_config(page_title="Sustainability AI｜企業永續與碳管理分析平台", layout="centered")
st.markdown("""<style>
.stApp {background:linear-gradient(155deg,#edf5ee 0%,#fff 36rem)}
.block-container {max-width:58rem;padding-top:3.2rem}
h1,h2,h3 {color:#164c3f;letter-spacing:-.025em}
[data-testid="stFileUploaderDropzone"] {background:#fff;border:1px dashed #648e74;border-radius:1rem}
@media(max-width:600px){.block-container{padding:1.4rem 1rem} h1{font-size:2.4rem}}
</style>""", unsafe_allow_html=True)
st.title("Sustainability AI")
st.caption("企業永續與碳管理分析平台")
try:
    provider = GeminiProvider(st.secrets, authorized=True)
except FileNotFoundError:
    provider = GeminiProvider(authorized=True)

if "result" not in st.session_state:
    st.header("分析永續報告與碳盤查文件")
    st.write("上傳報告後，查看揭露缺漏、改善建議，以及可以回查的文件原文與規範。")
    upload = st.file_uploader("上傳 PDF、Word 或 Excel，最多 24 MiB",
                              type=["pdf","docx","xlsx"], max_upload_size=24)
    with st.expander("改用公開網址"):
        url = st.text_input("文件網址", placeholder="https://")
    available = bool(provider.key and provider.enabled and provider.allow_uploads)
    consent, invite = False, ""
    if available:
        consent = st.checkbox("我年滿 18 歲、目前在台灣以專業身分使用；文件公開且不含個資或機密。我同意按評分類別抽取公開且不含敏感資料的文字節錄，傳送至 Google Gemini。免費服務可能留存資料供產品改善或人工審閱。")
        if consent and provider.invites:
            invite = st.text_input("受邀使用者的邀請碼",type="password")
    st.caption("未同意外傳或服務不可用時，提供本機規則初審。AI 僅接收節錄；原檔留在本機工作階段。")
    if st.button("開始 AI 分析", type="primary", disabled=not (upload or url.strip())):
        try:
            with st.status("正在讀取文件", expanded=True) as progress:
                raw = upload.getvalue() if upload else None
                doc = run("file", upload.name, raw) if upload else run("url",url.strip())
                progress.write("已讀取文件，正在辨識報告、比對適用規範與驗算排放資料。")
                result = evaluate(doc)
                result.update(ai=None, ai_note="本次為本機規則分析。")
                if consent:
                    progress.write("正在分析文件語意與揭露內容，並核對模型引用的原文。")
                    try:
                        result["ai"] = semantic(provider,doc["rows"],result["findings"],consent=True,invite=invite,
                                                kind=result["document"][1], unreadable=doc.get("coverage",{}).get("未辨識",[]),
                                                state=st.session_state.setdefault("budget",{}))
                        result["ai_note"] = "Gemini 語意分析與本機規則初審。"
                        if result["document"][1] == "資訊不足或無法判定":
                            name, _, evidence, warnings = result["document"]
                            result["document"] = (name,result["ai"]["type"],evidence,warnings)
                    except ValueError as err:
                        result["ai_note"] = str(err)
                result["lines"] = consolidated(result)
                rubric = rubric_for(result["document"][1])
                rating = (result["ai"] or {}).get("rating") or calculate(rubric,[],{}, {c[0]:[] for c in rubric})
                result["rating"] = rating
                result["lines"].append(("文件品質總分",str(rating["total"]) if rating["total"] is not None else "證據不足，暫不評分"))
                if rating.get("provisional") is not None:
                    result["lines"].append(("暫估分數（僅已完整評估類別）",str(rating["provisional"])))
                result["lines"].extend((c, str(v) if v is not None else "證據不足") for c,v in rating["categories"].items())
                result["lines"].append(("評分涵蓋",f"{rating['covered']}／{rating['expected']} 項可核對"))
                for criterion,(grade,loc,q,why) in rating["details"].items():
                    result["lines"].append((criterion,f"{grade}/2　{loc}　{q}　{why}"))
                st.session_state.result = result
                progress.update(label="已整理本次分析結果",state="complete")
            st.rerun()
        except (ValueError,OSError) as err:
            st.error(str(err) if isinstance(err,ValueError) else "文件讀取失敗，請確認格式後重試。")
    st.stop()

r = st.session_state.result
st.header("文件品質評估")
rating = r["rating"]
st.metric("整體評分", f"{rating['total']} / 100" if rating["total"] is not None else "暫不評分")
if rating.get("provisional") is not None:
    st.metric("暫估分數（僅已完整評估類別）",f"{rating['provisional']} / 100")
st.caption("至少八成類別的兩項指標均有可核對證據，且沒有未辨識頁面，才顯示完整類別的等權平均暫估分數。")
st.caption(f"可核對 {rating['covered']}／{rating['expected']} 項。每類等權，兩項指標各占一半；缺任一項、AI 不可用或有未辨識頁面時保留總分。")
st.table([{"評估類別":c,"文件品質分數":str(v) if v is not None else "證據不足"} for c,v in rating["categories"].items()])
with st.expander("評分方法與支持引文"):
    st.write("每項 0 分須有明示缺失或矛盾，1 分為部分揭露，2 分為具體且充分。資料不足留白。總分代表文件品質，無法作為法律合規認證。")
    for criterion,(grade,loc,q,why) in rating["details"].items():
        st.text(f"{criterion}　{grade}/2　{why}\n{loc}　{q}")
st.subheader("整體分析結論")
st.text(f"{r['document'][0]}　｜　{r['document'][1]}")
st.caption(r["ai_note"])
st.write(dict(r["lines"])["整體分析結論"])
st.caption(dict(r["lines"])["文件涵蓋"])
if r["ai"]:
    st.caption(r["ai"]["coverage"])
limits = [*r["document"][3], "本機規則與模型均可能漏讀圖表。適用條件不足或未找到原文時，保留不確定性。"]
if r["ai"] and r["ai"]["limitations"]:
    limits.append(r["ai"]["limitations"])
with st.expander("分析限制與文件涵蓋"):
    for msg in limits:
        st.text(msg)

st.header("缺漏與改善建議")
if r["ai"]:
    for item in r["ai"]["items"]:
        with st.container(border=True):
            st.text(item["issue_type"]+"｜"+item["title"])
            st.text(item["reason"])
            st.text("建議　"+item["recommendation"])
            with st.expander("支持引文與規範"):
                st.text(item["evidence"][0]+"　"+item["quote"])
                st.text(item["source"])
            if item.get("picture"):
                st.image(base64.b64decode(item["picture"]), caption=item["evidence"][0]+"｜原始圖表節錄")
for f in r["findings"]:
    if f["狀態"] in ("疑似不符合","可改善"):
        with st.container(border=True):
            st.write(f["查核項目"]+"｜"+f["狀態"])
            st.text(f["原因"]+"　"+f["改善與證據要求"])
            for loc, quote in f["引文"][:2]:
                st.text(loc+"　"+quote)
if not r["ai"] and not any(f["狀態"] in ("疑似不符合","可改善") for f in r["findings"]):
    st.write("本機查核未取得足以列為疑似不符合或可改善的證據。")
if r["carbon"] or r["subtotals"]:
    st.subheader("碳排放驗算與揭露小計")
    for label, value in r["lines"]:
        if label == "數值不一致":
            st.text(value)
    st.dataframe(r["carbon"] or r["subtotals"], hide_index=True)
with st.expander("逐項查核、改善方向與原文"):
    for f in r["findings"]:
        st.write(f["查核項目"]+"｜"+f["狀態"])
        st.text(f["原因"]+"　"+f["改善與證據要求"])
        for loc, quote in f["引文"][:2]:
            st.text(loc+"　"+quote)
with st.expander("適用規範、版本與官方來源"):
    st.caption("採用有日期的官方來源基準。適用性依文件證據判斷；歷史版本與企業條件不足時保留待確認。")
    st.dataframe([{k:f[k] for k in ("規範","條文","義務性質","適用性說明","版本","生效","來源核對日","官方來源")}
                  for f in r["findings"] if f["狀態"]!="不適用"], hide_index=True,
                 column_config={"官方來源":st.column_config.LinkColumn("官方來源",display_text="查看")})
with st.expander("台灣與國際規範差異"):
    for val in dict.fromkeys(f["比較"] for f in r["findings"]):
        st.write(val)
if st.button("準備 PDF 與 Excel 報告", type="primary"):
    try:
        report=snapshot(r["document"],r["profile"],r["findings"],r["carbon"],r["totals"],r["lines"])
        report["圖像"]=[(item["title"],item["evidence"][0],base64.b64decode(item["picture"]))
                       for item in (r["ai"] or {}).get("items",[]) if item.get("picture")]
        st.session_state.downloads=export(report)
    except (ValueError,OSError):
        st.error("報告目前無法產生，請稍後重試或縮小清冊。")
if "downloads" in st.session_state:
    pdf,xlsx=st.session_state.downloads
    st.download_button("下載 PDF",pdf,"永續分析.pdf","application/pdf")
    st.download_button("下載 Excel",xlsx,"永續分析.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
if st.button("分析另一份文件"):
    st.session_state.pop("result",None)
    st.session_state.pop("downloads",None)
    st.rerun()
