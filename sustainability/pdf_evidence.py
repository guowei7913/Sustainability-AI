"""解析模型回覆的頁碼及引文。診斷僅保留欄位類型與筆數。"""
import logging
import re
import unicodedata

from .pdf_checks import citation, field, normalize


PAGE_KEYS = ("page", "pdf_page", "pdfPage", "page_number", "pageNumber",
             "pages", "pdf_pages", "page_numbers", "page_range", "evidence_page", "頁碼")
QUOTE_KEYS = ("quote", "excerpt", "quotation", "evidence_quote", "original_text", "引文")
PAGE_LIST = r"\d{1,4}(?:\s*[-–—~至到、,]\s*\d{1,4})*"
REFERENCE = re.compile(rf"(?:第\s*({PAGE_LIST})\s*頁|(?:\bPDF\s*|\bpp?\.|\bpages?\s+)\s*({PAGE_LIST})(?!\d))", re.I)


def response_schema():
    text = {"type": "string"}
    def record(keys):
        props = {key: text for key in keys.split()}
        props.update(page={"type": ["integer","null"]}, quote=text)
        return {"type":"object","properties":props,"required":list(props)}

    profile = {key:record("value") for key in ("公司","年度","邊界")}
    checks = record("id criterion status reason basis consistency review conflict advice")
    checks["properties"]["support"] = {"type":"array","items":record("purpose"),"maxItems":4}
    checks["required"].append("support")
    checks["properties"]["status"] = {"type":"string","enum":["充分","部分","明示缺失","不適用","證據不足"]}
    properties = {
        "type":{"type":"string","enum":["永續報告書","溫室氣體盤查","不相關"]},
        "summary":text,
        "profile":{"type":"object","properties":profile,"required":list(profile)},
        "checks":{"type":"array","items":checks},
        "comparisons":{"type":"array","items":record("source requirement reason")},
        "kpis":{"type":"array","items":record("label value")},
    }
    return {"type":"object","properties":properties,"required":list(properties)}


def page_numbers(value, count):
    """範圍須完整有效；不把年份或印刷頁序猜成 PDF 頁序。"""
    if type(value) is int:
        return [value] if 1 <= value <= count else []
    if isinstance(value, list):
        return list(dict.fromkeys(p for v in value if not isinstance(v,list)
                                  for p in page_numbers(v,count)))
    if not isinstance(value,str):
        return []
    text = unicodedata.normalize("NFKC",value).strip()
    text = re.sub(r"頁\s*[,、]\s*第", "、", text)
    match = re.fullmatch(rf"(?:PDF\s*)?(?:第|pp?\.?|pages?)?\s*({PAGE_LIST})\s*頁?",text,re.I)
    if not match:
        return []
    result = []
    for part in re.split(r"[,、]",match[1]):
        ends = re.split(r"[-–—~至到]",part)
        first, last = int(ends[0]), int(ends[-1])
        if len(ends)>2 or not 1 <= first <= last <= count:
            return []
        result.extend(range(first,last+1))
    return list(dict.fromkeys(result))


def corroborated(basis, numbers, pages):
    """僅供暫評的最低相關性檢查。局部詞句重合不能算逐字引文。"""
    targets = [normalize(pages[n-1]) for n in numbers]
    for token in re.findall(r"[\u3400-\u9fff]{5,}|[A-Za-z]{6,}|\d+\.\d+%?", normalize(basis)[:600]):
        if token.isascii():
            if any(token in text for text in targets):
                return True
        elif any(token[i:i+5] in text for i in range(len(token)-4) for text in targets):
            return True
    return False


def resolve(row, pages, stats):
    """優先核對結構化引文；說明中的頁碼僅作未核實的定位提示。"""
    nested = row.get("evidence") or row.get("references")
    items = nested if isinstance(nested,list) else [nested]
    refs = [row] + [item for item in items if isinstance(item,dict)]
    if len(refs)>1:
        stats["nested"] += 1
    options = []
    invalid = False
    for item in refs:
        raw = next((item[k] for k in PAGE_KEYS if item.get(k) is not None), None)
        if isinstance(raw,dict):
            raw = f"{raw.get('start')}-{raw.get('end')}"
        if raw is None or raw == "":
            if item is not row and field(item,"quote") and row.get("page") is not None:
                raw = row["page"]
            else:
                continue
        if item.get("printed_page") is not None and not any(item.get(k) for k in ("pdf_page","pdfPage","page")):
            invalid = True
            continue
        stats[type(raw).__name__] += 1
        numbers = page_numbers(raw,len(pages))
        if not numbers:
            invalid = True
            continue
        quote = next((field(item,k) for k in QUOTE_KEYS if field(item,k)), "")
        if not quote:
            quote = field(item,"text") if item is not row else field(row,"evidence")
        if not quote:
            quote = field(row,"quote")
        for number in numbers:
            options.append((number,quote))
    prose = False
    if not options and not invalid and row.get("printed_page") is None:
        for key in ("basis","consistency","reason"):
            for match in REFERENCE.finditer(unicodedata.normalize("NFKC",field(row,key))):
                values = page_numbers(match[1] or match[2],len(pages))
                if not values:
                    invalid = True
                options.extend((p,"") for p in values)
        prose = bool(options)
    if not options:
        stats["invalid" if invalid else "missing"] += 1
        note = "頁碼無效或超出範圍" if invalid else "缺少 PDF 實體頁碼"
        if row.get("printed_page") is not None:
            note = "僅有印刷頁碼，無法確認 PDF 實體頁序"
        quote = next((field(item,k) for item in refs for k in QUOTE_KEYS if field(item,k)), "")
        return row, (note+"，未獨立核實"+("："+quote if quote else ""),False,False)

    numbers = list(dict.fromkeys(p for p,_ in options))
    refs_text = "、".join(map(str,numbers))
    for page, quote in dict.fromkeys(options):
        if not quote:
            continue
        candidate = dict(row,page=page,quote=quote)
        detail, _, matched = citation(candidate,pages)
        if matched:
            stats["matched"] += 1
            if len(numbers)>1:
                detail += f"（候選頁 {refs_text}，僅核對第 {page} 頁引文）"
            return candidate, (detail,True,True)
    stats["unverified"] += 1
    if prose:
        stats["prose"] += 1
    quote = next((q for _,q in options if q), "")
    if not quote:
        stats["no_quote"] += 1
    prefix = "說明提及" if prose else "模型標示"
    detail = f"{prefix}第 {refs_text} 頁，未獨立核實"
    detail += "，模型引文或摘述：" + quote if quote else "，未提供逐字引文"
    if prose and field(row,"quote"):
        detail += "；未定位引文：" + field(row,"quote")
    usable = bool(quote) or corroborated(field(row,"basis"), numbers, pages)
    if not usable:
        detail += "，指定頁未找到足夠對應內容"
    return dict(row,quote=quote), (detail,usable,False)


def log_counts(stats):
    logger = logging.getLogger(__name__)
    level = logging.WARNING if stats["missing"] or stats["invalid"] or stats["no_quote"] or not stats["matched"] else logging.INFO
    logger.log(level,"PDF evidence counts %s",dict(stats))
