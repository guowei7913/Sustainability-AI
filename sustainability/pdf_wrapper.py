"""單次 Gemini PDF 分析；Python 驗證引用並計算自訂分數。"""
import json
import re
import unicodedata
from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium
from google import genai
from google.genai import types

from .catalog import sources

MODEL = "gemini-3.5-flash-lite"
LIMIT = 24 * 1024**2
ROOT = Path(__file__).resolve().parents[1]
REPORT = [
    ("揭露完整性",20,"報導期間與邊界","重大影響與管理"),
    ("環境與碳管理",30,"排放績效與單位","環境措施與量化結果"),
    ("社會責任",15,"對象與實際措施","量化成果與比較"),
    ("公司治理",15,"監督角色與責任","執行紀錄與追蹤"),
    ("目標與改善",10,"基準值、期限及目標值","進度與差距處理"),
    ("數據可信度與可追溯性",10,"方法與數據來源","跨期可比性與查驗範圍"),
]
INVENTORY = [
    ("盤查邊界",20,"組織邊界與整併方法","期間與營運據點"),
    ("排放源涵蓋",20,"排放源分類","排除項目與依據"),
    ("活動量與係數",25,"活動量與單位","係數來源與適用年度"),
    ("計算一致性",20,"方法與換算","明細與分類小計"),
    ("紀錄與查驗",15,"原始紀錄與位置","品質管理與查驗範圍"),
]
RUBRICS = {"永續報告書":REPORT,"溫室氣體盤查":INVENTORY}


def pages(data):
    if not data.startswith(b"%PDF-") or len(data)>LIMIT:
        raise ValueError("請上傳 24 MiB 以內的 PDF。")
    try:
        with pdfium.PdfDocument(data) as doc:
            if not 1<=len(doc)<=500:
                raise ValueError("僅接受 1 至 500 頁的文件。")
            result=[]
            size=0
            for page in doc:
                layer=page.get_textpage()
                try:
                    text=layer.get_text_bounded()
                finally:
                    layer.close()
                    page.close()
                size+=len(text)
                if size>2500000:
                    raise ValueError("文件文字量超過核對上限。")
                result.append(text)
            return result
    except pdfium.PdfiumError:
        raise ValueError("PDF 無法讀取，請確認未加密且檔案完整。") from None


def norm(value):
    return "".join(unicodedata.normalize("NFKC",value).split())


def render(reply, original, registry):
    if not isinstance(reply,dict):
        raise ValueError("模型未提供有效報告。")
    kind=reply.get("type")
    if kind=="不相關":
        return "# Sustainability AI\n\n## 不相關文件\n此文件未辨識為永續報告或溫室氣體盤查，不予評分。"
    if not isinstance(kind,str) or kind not in RUBRICS or not isinstance(reply.get("checks"),list):
        raise ValueError("分類或評分回覆無效。")
    rubric=RUBRICS[kind]
    normalized=[norm(page) for page in original]
    def cited(row):
        if not isinstance(row,dict):
            return False
        page,quote=row.get("page"),row.get("quote")
        return (type(page) is int and 1<=page<=len(original) and isinstance(quote,str)
                and 5<=len(norm(quote))<=220 and norm(quote) in normalized[page-1])
    def short(row,key):
        val=row.get(key)
        return val.strip()[:700] if isinstance(val,str) else ""
    info=reply.get("profile",{})
    lines=[]
    if isinstance(info,dict):
        for label in ("公司","年度","邊界"):
            row=info.get(label)
            lines.append(f"- {label}："+(f"{short(row,'value')}（PDF 第 {row['page']} 頁：{row['quote']}）" if cited(row) else "證據不足"))
    earned=Decimal(0)
    applicable=100
    covered=Decimal(0)
    scores=[]
    for category,weight,*criteria in rubric:
        got=Decimal(0)
        cap=Decimal(weight)
        assessed=Decimal(0)
        lines.append(f"\n### {category}")
        for criterion in criteria:
            matches=[r for r in reply["checks"] if isinstance(r,dict) and r.get("criterion")==criterion]
            row=matches[0] if len(matches)==1 else {}
            status=row.get("status")
            reason,advice=short(row,"reason"),short(row,"advice")
            quote=row.get("quote","")
            heading_only = isinstance(quote,str) and (re.fullmatch(r"(?:FY\d{2,4}\s*)+",quote.strip(),re.I)
                or (re.match(r"^(?:table|figure|表|圖)\s*\d+",quote.strip(),re.I)
                    and not re.search(r"\b\d+[,.]\d+|\d+%",quote)))
            if heading_only or not cited(row) or status not in ("充分","部分","明示缺失","不適用") or not reason or (status in ("部分","明示缺失") and not advice):
                lines.append(f"- {criterion}：證據不足，保留分數。")
                continue
            part=Decimal(weight)/2
            if status=="不適用":
                cap-=part
                applicable-=part
            else:
                assessed+=part
                got+=part*{"充分":1,"部分":Decimal(".5"),"明示缺失":0}[status]
            lines.append(f"- {criterion}｜{status}。{reason}（PDF 第 {row['page']} 頁：「{row['quote']}」）")
            if advice:
                lines.append(f"  - 改善建議：{advice}")
        earned+=got
        covered+=assessed
        scores.append(f"- {category}："+(f"{got:g}／{cap:g}" if assessed==cap and cap else f"已核對權重 {assessed:g}／{cap:g}，不給類別總分"))
    total=f"{earned*100/applicable:.1f}／100" if applicable and covered==applicable else "保留總分"
    lines.append("\n### 台灣與國際規範")
    comparisons=reply.get("comparisons",[])
    usable=False
    for row in comparisons if isinstance(comparisons,list) else []:
        if not cited(row) or not isinstance(row.get("source"),str) or row["source"] not in registry or not short(row,"reason"):
            continue
        src=registry[row["source"]]
        lines.append(f"- {short(row,'reason')}（第 {row['page']} 頁：「{row['quote']}」）。{src['title']}，{src['section']}，{src['version']}，{src['obligation']}。{src['url']}")
        usable=True
    if not usable:
        lines.append("缺乏可核對的適用條件或來源。")
    return "\n".join(["# Sustainability AI",f"## {kind}｜{total}",f"自訂揭露品質評估。已核對權重 {covered:g}／{applicable:g}；其餘保留。非官方 ESG 評等或合規認證。",
                      short(reply,"summary") or "本次分析僅採用可核對引文的指標；各項發現與改善步驟如下。",*scores,*lines,"\n### 限制","引文經文字層比對；僅有圖像且無法交叉核對者不計分。判讀與準則適用性仍有不確定性。"])


def analyze_pdf(data,key):
    if not key:
        raise ValueError("尚未設定分析服務金鑰。")
    original=pages(data)
    registry={f"S{i}":r for i,r in enumerate(sources(),1)}
    context={k:{f:r.get(f) for f in ("title","section","version","audience","obligation","evidence")} for k,r in registry.items()}
    prompt=(ROOT/"pdf_prompt.txt").read_text("utf8")+"\n"+json.dumps({"量表":RUBRICS,"官方來源":context},ensure_ascii=False)
    try:
        with genai.Client(api_key=key,vertexai=False,http_options=types.HttpOptions(
                timeout=90000,retry_options=types.HttpRetryOptions(attempts=1))) as client:
            response=client.models.generate_content(model=MODEL,contents=[prompt,types.Part.from_bytes(data=data,mime_type="application/pdf")],
                config=types.GenerateContentConfig(temperature=0,response_mime_type="application/json",max_output_tokens=10000))
            if not response.candidates or response.candidates[0].finish_reason != types.FinishReason.STOP:
                raise ValueError("模型未完成文件分析。")
            reply=json.loads(response.text)
    except Exception as e:
        code=getattr(e,"code",None)
        raise ValueError({429:"免費額度已滿，請稍後再試。",503:"分析服務暫時無法使用。",403:"分析服務尚未取得使用權限。"}.get(code,"分析逾時、回覆無效或服務不可用。")) from None
    return render(reply,original,registry)
