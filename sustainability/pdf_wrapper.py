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
    def field(row, key):
        value = row.get(key) if isinstance(row, dict) else None
        return value.strip() if isinstance(value, str) else ""

    def evidence(row):
        page = row.get("page")
        quote = field(row, "quote")
        if type(page) is not int or not 1 <= page <= len(original):
            return "頁碼缺漏或超出範圍，未獨立核實", False, False
        location = f"PDF 第 {page} 頁"
        if not quote:
            return f"{location}，缺少佐證，未獨立核實", False, False
        matched = not quote.startswith("圖表摘述") and len(norm(quote)) >= 5 and norm(quote) in normalized[page-1]
        label = "文字相符" if matched else "AI 摘述或文字未匹配，未獨立核實"
        return f"{location}，{label}：{quote}", True, matched

    info = reply.get("profile")
    lines = ["", "## 報告基本資料"]
    for label in ("公司", "年度", "邊界"):
        row = info.get(label) if isinstance(info, dict) else None
        if isinstance(row, dict):
            lines.append(f"- {label}：{field(row,'value') or '待確認'}（{evidence(row)[0]}）")
        else:
            lines.append(f"- {label}：{row if isinstance(row,str) and row else '待確認'}（未獨立核實）")

    earned = covered = matched_weight = Decimal(0)
    applicable = Decimal(100)
    scores = []
    rates = {"充分": Decimal(1), "部分": Decimal("0.5"), "明示缺失": Decimal(0)}
    checks = [r for r in reply["checks"] if isinstance(r, dict)]
    used = set()
    for category, weight, *criteria in rubric:
        got = assessed = Decimal(0)
        cap = Decimal(weight)
        part = cap / 2
        lines.append(f"\n### {category}")
        for criterion in criteria:
            matches = [r for r in checks if norm(field(r,"criterion")) == norm(criterion)]
            if len(matches) != 1:
                lines.append(f"- {criterion}：資料缺漏或重複，保留分數。")
                continue
            row = matches[0]
            used.add(criterion)
            status = field(row,"status")
            reason, advice = field(row,"reason"), field(row,"advice")
            citation, located, matched = evidence(row)
            quote = field(row,"quote")
            heading = re.fullmatch(r"(?:FY\d{2,4}\s*)+|(?:table|figure|表|圖)\s*\d+[^0-9]*",quote,re.I)
            result = "保留分數"
            if located and not heading and reason:
                if status == "不適用" and matched:
                    cap -= part
                    applicable -= part
                    result = "排除權重"
                elif status in rates and (status == "充分" or advice):
                    points = part * rates[status]
                    got += points
                    assessed += part
                    if matched:
                        matched_weight += part
                    result = f"AI 暫評 {points:g}／{part:g}"
            lines.append(f"- {criterion}｜AI 判讀：{status or '待確認'}｜{result}。{reason}")
            lines.append(f"  - 佐證：{citation}")
            if advice:
                lines.append(f"  - 改善建議：{advice}")
        earned += got
        covered += assessed
        if assessed == cap and cap:
            scores.append(f"- {category}：{got:g}／{cap:g}")
        elif assessed:
            scores.append(f"- {category}：已評部分 {got:g}／{assessed:g}，另有 {cap-assessed:g} 權重待確認")
        else:
            scores.append(f"- {category}："+("待確認" if cap else "不適用"))

    for row in checks:
        if norm(field(row,"criterion")) not in used:
            lines.append(f"\n- 未納入計分的分析｜{field(row,'criterion')}：{field(row,'reason')}（{evidence(row)[0]}）")
            if field(row,"advice"):
                lines.append(f"  - 改善建議：{field(row,'advice')}")

    total = "保留總分"
    if applicable and covered == applicable:
        total = f"AI 暫評 {earned*100/applicable:.1f}／100"
        if matched_weight < covered:
            total += "（含未核實佐證，保留總分至人工確認）"
    lines.append("\n## 台灣與國際規範")
    comparisons = reply.get("comparisons")
    count = 0
    for row in comparisons if isinstance(comparisons,list) else []:
        reason = field(row,"reason")
        if not reason:
            continue
        count += 1
        src = registry.get(field(row,"source"))
        lines.append(f"- {reason}（{evidence(row)[0]}）")
        if src:
            lines.append(f"  - [{src['title']}]({src['url']})，{src['section']}，{src['version']}，{src['obligation']}。")
        else:
            lines.append("  - 官方來源無法核對，法規解讀待確認。")
    if not count:
        lines.append("缺乏可核對的比較資料。")
    return "\n".join([
        "# Sustainability AI", "", f"## {kind}｜{total}", "", "## 執行摘要",
        field(reply,"summary") or "未提供摘要。", "", "## 揭露品質評分（AI 暫評）",
        f"已評權重 {covered:g}／{applicable:g}，其中引文與指定頁文字相符的權重為 {matched_weight:g}。",
        "各類兩項等權。充分、部分、明示缺失分別計全分、半分、零分。證據不足保留分數，已核對的不適用項目排除後換算。", "",
        *scores, *lines, "", "## 判讀限制",
        "摘要與評分為 AI 判讀。文字相符僅表示該頁出現引文。未獨立核實的圖表或摘述可能納入暫評，請按頁核對。未找到資料不代表確有缺失。本評估不構成官方 ESG 評等或合規認證。"
    ])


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
                config=types.GenerateContentConfig(temperature=0,response_mime_type="application/json",max_output_tokens=16384))
            if not response.candidates or response.candidates[0].finish_reason != types.FinishReason.STOP:
                raise ValueError("模型未完成文件分析。")
            reply=json.loads(response.text)
    except Exception as e:
        code=getattr(e,"code",None)
        raise ValueError({429:"免費額度已滿，請稍後再試。",503:"分析服務暫時無法使用。",403:"分析服務尚未取得使用權限。"}.get(code,"分析逾時、回覆無效或服務不可用。")) from None
    return render(reply,original,registry)
