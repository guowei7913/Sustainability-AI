"""解析模型回覆的頁碼及引文。診斷僅保留欄位類型與筆數。"""
import logging
import re
import unicodedata

from .pdf_quality import REQUIREMENTS, REQUIREMENT_STATES
from .pdf_checks import CRITERIA, INVENTORY, RATES, citation, field, normalize, CONFLICT_STATES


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
    checks = record("id criterion context basis")
    # 同一條績效指標跨 T1/T2 核對，其他子項可省略。
    target = {key:text for key in ("metric","boundary","unit","baseline","deadline","goal","actual")}
    checks["properties"]["target"] = {"type":"object","properties":target,"required":list(target)}
    checks["properties"]["support"] = {"type":"array","items":record("purpose"),"maxItems":4}
    checks["properties"].update(review=text,consistency=text,
        conflict_status={"type":"string","enum":list(CONFLICT_STATES)},conflict=text)
    detail = {
        "name":{"type":"string","enum":[n for names in REQUIREMENTS.values() for n in names]},
        "state":{"type":"string","enum":list(REQUIREMENT_STATES)},
        "reason":text, "page":{"type":["integer","null"]}, "quote":text,
    }
    checks["properties"]["requirements"] = {
        "type":"array","maxItems":2,
        "items":{"type":"object","properties":detail,"required":list(detail)},
    }
    action = {"kind":{"type":"string","enum":["缺失補正","補證與核對","選擇性改善","無"]},
              "issue":text,"evidence":text,"action":text,"owner":text,"measure":text}
    checks["properties"].update(reason=text, advice={"type":"object","properties":action,"required":list(action)})
    checks["required"] = [key for key in checks["properties"] if key!="target"]
    # 文件分類與評估在同一次請求中完成，盤查清冊沿用十個中文識別碼。
    inventory = [name for _,_,*pair in INVENTORY for name in pair]
    for key, values in (("id",list(CRITERIA)), ("criterion",list(CRITERIA.values()))):
        checks["properties"][key] = {"anyOf":[{"type":"string","enum":values},
                                              {"type":"string","enum":inventory}]}
    checks["properties"]["status"] = {"type":"string","enum":[*RATES,"證據不足","不適用"],
                                      "description":"僅限獨立溫室氣體盤查填寫。永續報告書省略此欄。"}
    properties = {
        "type":{"type":"string","enum":["永續報告書","溫室氣體盤查","不相關"]},
        "profile":{"type":"object","properties":profile,"required":list(profile)},
        "kpis":{"type":"array","items":record("label value")},
        "checks":{"type":"array","items":checks},
        "comparisons":{"type":"array","items":record("source requirement reason")},
        "summary":text,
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


def printed(text):
    lines = [l for l in text.splitlines() if l.strip()]
    spreads = set()
    for line in lines:
        spread = re.fullmatch(r"\s*(\d{1,4})\s+目錄.{0,120}?附錄\s+(\d{1,4})(?:\s.*)?",line)
        if spread and int(spread[2]) == int(spread[1])+1:
            spreads.add(f"{spread[1]}、{spread[2]}")
    if spreads:
        return spreads.pop() if len(spreads)==1 else ""
    for line in lines[-2:] + lines[:2]:
        label = re.fullmatch(r"\s*(?:第\s*)?([A-Z]-\d{1,3}|\d{1,4})(?:\s*頁)\s*|\s*([A-Z]-\d{1,3})\s*",line)
        if label:
            return label[1] or label[2]
    return ""


def recover(row, pages, index):
    """跨頁搜尋只接受唯一長引文，不能依固定偏移量或數字片段改頁。"""
    quote = field(row,"quote")
    needle = normalize(quote)
    raw = row.get("page") or row.get("printed_page")
    if not raw or not 18 <= len(needle) <= 2000 or len(re.findall(r"[^\W\d_]",needle)) < 6:
        return
    hits = []
    for n,text in enumerate(index,1):
        if needle in text and citation(dict(page=n,quote=quote),pages)[2]:
            hits.append(n)
            if len(hits)>1:
                return
    if hits:
        return hits[0]


def table_locator(quote, index):
    """表格跨欄排序可能不同。只回報可疑位置，絕不據此核發引文相符。"""
    values = set(re.findall(r"(?<![\d.,+-])\d[\d,]*\.\d+(?!\d)",normalize(quote)))
    if not 2 <= len(values) <= 20:
        return
    labels = re.findall(r"[\u3400-\u9fff]{3,}|[A-Za-z]{4,}",normalize(quote))
    patterns = [re.compile(r"(?<![\d.,+-])"+re.escape(v)+r"(?!\d)") for v in values]
    matches = [n for n,text in enumerate(index,1)
               if all(v in text for v in values) and all(p.search(text) for p in patterns)
               and any(label in text for label in labels)]
    if len(matches)==1:
        return matches[0]


def resolve(row, pages, stats, index=None):
    candidate, result = _resolve(row, pages, stats)
    detail, valid, matched = result
    if not matched and index is not None and field(row,"quote"):
        number = recover(row,pages,index)
        if number:
            stats["recovered"] += 1
            candidate = dict(row,page=number)
            detail, valid, matched = citation(candidate,pages)
            raw = row.get("page") or row.get("printed_page")
            detail += f"（原標示 {str(raw)[:50]}，唯一引文重新定位）"
        elif (n := table_locator(field(row,"quote"),index)):
            label = printed(pages[n-1])
            detail += f"（表格局部支持：PDF 第 {n} 頁" + (f"，印刷頁 {label}" if label else "") + "。數值與部分標籤同頁，欄位對應尚待查證）"
    if matched:
        label = printed(pages[candidate["page"]-1])
        if label:
            detail += f"（印刷頁 {label}）"
    elif valid and field(row,"quote"):
        nums = page_numbers(row.get("page"),len(pages))
        if corroborated(field(row,"quote"),nums,pages):
            detail += "（局部相符，僅供查找）"
    return candidate, (detail,valid,matched)


def _resolve(row, pages, stats):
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
    usable = (bool(quote) and any(pages[n-1].strip() for n in numbers)) or corroborated(field(row,"basis"), numbers, pages)
    if not usable:
        detail += "，指定頁未找到足夠對應內容"
    return dict(row,quote=quote), (detail,usable,False)


_BASE_UNIT = r"\s*(?:公?噸|t)CO2e(?![A-Za-z0-9]|\s*[/／])"
_BASE_SCOPE = r"範疇[一二三、及123]+合計"


def emission_baseline(quote, page):
    """回查相同年份與數字，拒絕其他範疇、強度或目標的單位。"""
    q = normalize(quote)
    m = re.search(rf"(20\d\d)年(基準年|基期|{_BASE_SCOPE})排放量([\d,]+(?:\.\d+)?)(?=為基準|{_BASE_UNIT})",q,re.I)
    if not m or q not in page:
        return ""
    pattern = rf"{m[1]}年(?:基準年|基期|{_BASE_SCOPE})排放量{re.escape(m[3])}{_BASE_UNIT}"
    matches = set()
    for hit in re.finditer(pattern,page,re.I):
        context = re.split(r"[。;:\n]",page[max(0,hit.start()-40):hit.start()])[-1]+hit[0]
        scopes = re.findall(r"範疇[一二三、及123]+",context)
        if any(scope not in re.findall(r"範疇[一二三、及123]+",q) for scope in scopes) or re.search("人均|密集度|強度|預估|目標排放|子公司|母公司|海外|國內|據點",context):
            continue
        matches.add(hit[0])
    return next(iter(matches)) if len(matches)==1 else ""


def repeated_baseline(quote, index):
    """跨頁時要求原句的基期、範疇、數字與基準用途一起重現，禁止只按數字拼接。"""
    q = normalize(quote)
    if not re.fullmatch(rf"以20\d\d年{_BASE_SCOPE}排放量[\d,]+(?:\.\d+)?為基準",q):
        return None
    stem = q.removesuffix("為基準")
    pattern = re.compile(re.escape(stem)+_BASE_UNIT+"為基準",re.I)
    hits = []
    for n,page in enumerate(index,1):
        if stem not in page:
            continue
        for sentence in re.split(r"[。;]",page):
            if stem not in sentence:
                continue
            if not sentence.startswith(stem):
                return None
            match = pattern.match(sentence)
            if match:
                hits.append((n,match[0]))
    return hits[0] if len(hits)==1 else None


def short_support(code, row, index, year=None):
    """從模型引用的附近頁面取回獨立片段；不跨欄合成一句話。"""
    patterns = {
        "E2":rf"截至{year}年底?,累計(?:建置|安裝|完成)[^。]{{0,45}}(?:發電量|節電量)[^。]{{0,40}}。",
        "S2":r"(?:自)?20\d\d年至20\d\d年,?[^。]{1,20}(?:率|比率)由\d+(?:\.\d+)?%(?:降至|升至|增至)\d+(?:\.\d+)?%",
        "T1":r"20\d\d年範疇[一二三、123]+較基準年20\d\d年減量[\d.]+%",
        "Q1":r"(?:1\s*(?:kcal|kWh|GJ)\s*=\s*[\d.]+\s*(?:kWh|GJ|MJ))|[^。;]{2,16}熱值參考[^。;]{3,50}。",
        "Q2":r"[^。;]{0,12}範疇[一二三、及123]+基準年為20\d\d年,排放量[\d,.]+\s*tCO2e|(?:本次|本報告書)[^。]{0,65}確信(?:標的|範圍)(?:限於|涵蓋|包括|不包含)[^。]{3,70}。",
    }
    found = []
    items = row.get("support")
    requirements = row.get("requirements") if code in ("E2","G2") else None
    for item in [row]+(items[:4] if isinstance(items,list) else [])+(requirements[:2] if isinstance(requirements,list) else []):
        if not isinstance(item,dict):
            continue
        quote = normalize(field(item,"quote"))
        if len(quote)<12 or len(quote)>1800:
            continue
        numbers = set(page_numbers(item.get("page"),len(index)))
        hint = table_locator(quote,index)
        if hint:
            numbers.add(hint)
        raw = str(item.get("page",""))
        if raw.isascii() and raw.isdigit() and len(raw)<=4:
            numbers.update(n for n,t in enumerate(index,1) if re.search(
                rf"(?<!\d)(?:{int(raw)}目錄.{{0,100}}附錄{int(raw)+1}|{int(raw)-1}目錄.{{0,100}}附錄{int(raw)})(?!\d)",t))
        for n in sorted(numbers)[:6]:
            text = index[n-1]
            def add(fragment,purpose):
                fragment = fragment.strip()
                if len(fragment)>=10 and not any(fragment in old["quote"] for old in found):
                    found.append(dict(page=n,quote=fragment,purpose=purpose))
            if code=="E2" and year and "使用綠電" in quote:
                # 摘述可能多一個「共」。只回填同一年度、同電量與同占比的原句。
                values = re.search(r"([\d,.]+萬度),再生能源使用占用電總量([\d.]+%)",quote)
                if values and f"{year}年" in quote:
                    fragment = re.search(rf"{year}年合計使用綠電\([^。]{{1,24}}\){re.escape(values[0])}(?!\d)",text)
                    if fragment:
                        add(fragment[0],"量化實績（同頁核對）")
            if code=="G2" and year:
                # 同表頭、同一委員會首列，次數與出席率須同時吻合。
                claim = re.fullmatch(r"([\u3400-\u9fff]{2,20}委員會)召開(?:次數)?(\d+)次?,?平均出席率(\d{1,3}(?:\.\d+)?)%[。.]?",quote)
                if claim and 0<=float(claim[3])<=100:
                    pattern = (rf"{year}年運作情形召開次數平均出席率\(%\){claim[1]}"
                               rf"(?:(?!委員會|。).){{1,180}}?(?<![\d.]){claim[2]} {re.escape(claim[3])}(?![\d.])")
                    cells = list(re.finditer(pattern,text))
                    if len(cells)==1:
                        add(cells[0][0],"執行紀錄（同表核對）")
            if quote in text:
                continue
            for fragment in re.split(r"\.{3,}|…+|[;。]",quote):
                if len(fragment)>=12 and fragment in text and fragment!=quote:
                    add(fragment,"原頁可核對片段")
            if code not in patterns:
                continue
            for m in re.finditer(patterns[code],text):
                values = set(re.findall(r"\d+(?:[.,]\d+)*",m[0]))
                tokens = set(re.findall(r"\d+(?:[.,]\d+)*",quote))
                if code=="E2":
                    related = year and any(term in quote and term in m[0] for term in ("再生能源","太陽能","風力","節電量"))
                elif code=="Q1":
                    related = "換算" in quote and ("係數" in quote or "熱值" in quote)
                elif code=="Q2":
                    related = ("確信" in m[0] and "確信" in quote or "基準年" in quote and
                               "基準年" in m[0] and bool(values & tokens))
                elif code=="S2":
                    related = (len(values & tokens)>=2 and any(term in m[0] and term in quote
                               for term in ("離職率","留任率","流動率","敬業度","參與率","受訓率")))
                else:
                    related = values <= tokens and "範疇" in quote
                if related:
                    add(m[0],"原頁補核")
    return found[:5]


def log_counts(stats):
    logger = logging.getLogger(__name__)
    level = logging.WARNING if stats["missing"] or stats["invalid"] or stats["no_quote"] or not stats["matched"] else logging.INFO
    logger.log(level,"PDF evidence counts %s",dict(stats))
