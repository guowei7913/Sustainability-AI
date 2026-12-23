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


def header_profile(info, summary, original):
    """摘要補值只供頁首顯示，不影響 KPI 的年度篩選。"""
    info = info if isinstance(info, dict) else {}
    result = original.copy()
    aliases = {"公司": ("公司", "公司名稱", "company", "company_name"),
               "年度": ("年度", "報導年度", "報告年度", "year", "reporting_year")}
    year = r"((?:19|20)\d{2})"
    title = (r"^(?:本(?:次)?(?:報告書?|評估|分析)(?:為|係|針對|涵蓋|聚焦於|分析)\s*)?《?"
             r"([\u4e00-\u9fffA-Za-z0-9·& -]{2,60}?)(?:\s*\([^()]*\))?\s*的?\s*《?\s*" + year +
             r"\s*(?:年度?)?\s*(?:永續(?:發展)?|ESG|企業社會責任|溫室氣體盤查)報告")
    candidates = {"公司": set(), "年度": set()}
    for clause in re.split(r"[。;\n,]", unicodedata.normalize("NFKC", summary)):
        clause = clause.strip()
        if re.search(r"可能|疑似|推測|不確定|並非|不明|待確認|或|尚待|未知", clause):
            continue
        match = re.match(title, clause)
        if match and not re.search(r"\d{4}|^本報告|^相較|^參考|^依據|^根據|^比較", match[1]):
            if match[1].strip() not in ("本公司", "本集團", "該公司", "本年度", "公司"):
                candidates["公司"].add(match[1].strip())
            candidates["年度"].add(match[2])
        subject = re.match(r"^本報告書?(?:涵蓋|揭露|為|係)\s*(.{2,40}?股份有限公司)(?:\s*\([^()]*\))?\s*(?:於|在)?\s*" + year + r"年度?(?:之|的|期間|1月|永續)", clause)
        if subject:
            candidates["公司"].add(subject[1])
            candidates["年度"].add(subject[2])
        company = re.fullmatch(r"(?:公司名稱|報導主體|報告主體|公司)\s*[:為]\s*([^:、]{2,60})", clause)
        if company:
            candidates["公司"].add(company[1].strip())
        period = re.fullmatch(r"(?:報導年度|報告年度|報導期間|報告期間)\s*[:為是]\s*" + year + r"(?:年度?)?", clause)
        if period:
            candidates["年度"].add(period[1])

    for label, keys in aliases.items():
        values = {}
        for key in keys:
            row = info.get(key)
            value = row.get("value") if isinstance(row, dict) else row
            if label == "年度" and type(value) is int:
                value = str(value)
            if not isinstance(value, str) or value.strip() in ("", "待確認", "未知", "未提供", "證據不足", "不詳", "N/A"):
                continue
            values[norm(value)] = value.strip()
        for value in candidates[label]:
            values.setdefault(norm(value), value)
        if label == "年度":
            periods = [re.fullmatch(r"(?:FY)?"+year+r"(?:年度?)?", v, re.I) for v in values]
            values = {m[1]: m[1] for m in periods if m} if all(periods) else {}
        value = next(iter(values.values())) if len(values) == 1 else ""
        if not value or re.search(r"或|、|與|待確認|不明|未知", value):
            result[label] = "待確認"
        elif original[label] in ("待確認", "未知", "未提供", "證據不足", "不詳", "N/A"):
            result[label] = value + "（AI 辨識，未獨立核實）"
        else:
            result[label] = value
    return result


def render(reply, original, registry, *, dashboard=None):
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
    profile = {}
    categories = []
    gaps, actions, conflicts = [], [], []
    comparison_details = []
    highlights = []
    lines = ["", "## 報告基本資料"]
    for label in ("公司", "年度", "邊界"):
        row = info.get(label) if isinstance(info, dict) else None
        profile[label] = field(row,"value") or (row if isinstance(row,str) and row else "待確認")
        if isinstance(row, dict):
            lines.append(f"- {label}：{field(row,'value') or '待確認'}（{evidence(row)[0]}）")
        else:
            lines.append(f"- {label}：{row if isinstance(row,str) and row else '待確認'}（未獨立核實）")

    basic = lines[2:]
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
        start = len(lines)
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
            conflict = field(row,"conflict")
            if conflict:
                conflicts.append(f"{criterion}｜數值矛盾待查：{conflict}（{citation}）")
            if status in ("部分","明示缺失"):
                gaps.append(f"{criterion}｜{status}：{reason}（{citation}）")
            if advice:
                actions.append(f"{criterion}：{advice}")
            if reason and located and len(highlights) < 3:
                highlights.append(f"{criterion}：{reason}（PDF 第 {row['page']} 頁）")
            quote = field(row,"quote")
            heading = re.fullmatch(r"(?:FY\d{2,4}\s*)+|(?:table|figure|表|圖)\s*\d+[^0-9]*",quote,re.I)
            result = "保留分數"
            if located and not heading and reason and not conflict:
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
            if conflict:
                lines.append(f"  - 數值矛盾待查，暫停計分：{conflict}")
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
        percent = float(got * 100 / cap) if cap and assessed == cap else None
        categories.append((category, percent, scores[-1][2:], lines[start:]))

    extra_start = len(lines)
    for row in checks:
        if norm(field(row,"criterion")) not in used:
            lines.append(f"\n- 未納入計分的分析｜{field(row,'criterion')}：{field(row,'reason')}（{evidence(row)[0]}）")
            if field(row,"advice"):
                lines.append(f"  - 改善建議：{field(row,'advice')}")

    extra = lines[extra_start:]
    total = f"已評小計 {earned:g}／{covered:g}，保留總分待確認" if covered else "尚無可計分項目，保留總分"
    score = None
    if applicable and covered == applicable:
        score = float(earned*100/applicable)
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
        explanation = f"{reason}（{evidence(row)[0]}）"
        comparison_details.append((explanation, src))
        lines.append(f"- {explanation}")
        if src:
            lines.append(f"  - [{src['title']}]({src['url']})，{src['section']}，{src['version']}，{src['obligation']}。")
        else:
            lines.append("  - 官方來源無法核對，法規解讀待確認。")
    if not count:
        lines.append("缺乏可核對的比較資料。")
    summary = field(reply,"summary")
    if not summary or summary in ("未提供摘要。","未提供摘要","無"):
        summary = f"依逐項結果彙整，已評權重 {covered:g}／{applicable:g}。"+ "\n".join(
            (conflicts + gaps + highlights)[:3] + actions[:1])
    limits = "摘要與評分為 AI 判讀。文字相符僅表示該頁出現引文。未獨立核實的圖表或摘述可能納入暫評，請按頁核對。未找到資料不代表確有缺失。本評估不構成官方 ESG 評等或合規認證。"
    kpis = []
    metrics = reply.get("kpis")
    for metric in metrics if isinstance(metrics,list) else []:
        label, value = field(metric,"label"), field(metric,"value")
        quote = field(metric,"quote")
        year = profile["年度"]
        if (re.search(r"排放|用水|取水|能源|用電|耗能|emission|water|energy|electricity",label,re.I)
                and not re.search(r"目標|強度|減量|target|intensity|reduction",quote,re.I)
                and re.fullmatch(r"\d+(?:,\d{3})*(?:\.\d+)?\s*(?:kgCO[2₂]e|tCO[2₂]e|公噸二氧化碳當量|[kMGT]?Wh|[kMGT]?J|度|m[³3]|立方公尺|公秉|ML)",value)
                and re.fullmatch(r"\d{4}",year) and year in quote
                and norm(label+value) in norm(quote) and evidence(metric)[2]
                and not conflicts):
            kpis.append((label,value,metric["page"]))
    if dashboard is not None:
        header = header_profile(info, field(reply,"summary"), profile)
        dashboard.update(kind=kind, profile=header, basic=basic, score=score, covered=covered, earned=earned,
                         matched=matched_weight, applicable=applicable, categories=categories,
                         summary=summary, gaps=gaps, actions=actions, conflicts=conflicts,
                         comparisons=comparison_details, extra=extra,
                         limits=limits, kpis=kpis)
    return "\n".join([
        "# Sustainability AI", "", f"## {kind}｜{total}", "", "## 執行摘要",
        summary, "", "## 揭露品質評分（AI 暫評）",
        f"已評權重 {covered:g}／{applicable:g}，其中引文與指定頁文字相符的權重為 {matched_weight:g}。",
        "各類兩項等權。充分、部分、明示缺失分別計全分、半分、零分。證據不足保留分數，已核對的不適用項目排除後換算。", "",
        *scores, *lines, "", "## 判讀限制",
        limits
    ])


def analyze_pdf(data,key, *, dashboard=None):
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
    return render(reply,original,registry,dashboard=dashboard)
