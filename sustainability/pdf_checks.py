"""PDF 評估的欄位、引文與數據一致性核對。"""
import re
import unicodedata
from decimal import Decimal


# 保留舊回覆的三個評級與配分。待評及不適用不等同零分。
RATES = {
    "充分": Decimal(1), "大致充分": Decimal("0.75"), "部分": Decimal("0.5"),
    "基本揭露": Decimal("0.25"), "明示缺失": Decimal(0),
}

CRITERIA = {
    "D1": "報導期間與邊界", "D2": "重大影響與管理",
    "E1": "排放績效與單位", "E2": "環境措施與量化結果",
    "S1": "對象與實際措施", "S2": "量化成果與比較",
    "G1": "監督角色與責任", "G2": "執行紀錄與追蹤",
    "T1": "基準值、期限及目標值", "T2": "進度與差距處理",
    "Q1": "方法與數據來源", "Q2": "跨期可比性與查驗範圍",
}
INVENTORY = [
    ("盤查邊界",20,"組織邊界與整併方法","期間與營運據點"),
    ("排放源涵蓋",20,"排放源分類","排除項目與依據"),
    ("活動量與係數",25,"活動量與單位","係數來源與適用年度"),
    ("計算一致性",20,"方法與換算","明細與分類小計"),
    ("紀錄與查驗",15,"原始紀錄與位置","品質管理與查驗範圍"),
]

CORRUPT = re.compile(r"�|\x00|[\u3400-\u9fff][a-z]+[A-Z][a-z]+[\u3400-\u9fff]")
FUTURE = re.compile(r"目標|預計|預估|預期|承諾|規劃|將於|可望|target|projected|expected|commitment|will\b", re.I)


def field(row, key):
    value = row.get(key) if isinstance(row, dict) else None
    return value.strip() if isinstance(value, str) else ""


def normalize(text):
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "").replace("\u200b", "").replace("⻑","長")
    text = re.sub(r"(?<=[A-Za-z])\x02(?=[A-Za-z])", "", text)
    text = re.sub(r"(?<=[a-zA-Z])-\s*\n\s*(?=[a-z])", "", text)
    text = re.sub(r"[\s|│]+", " ", text).strip()
    return re.sub(r"(?<=[\u3400-\u9fff]) | (?=[\u3400-\u9fff])", "", text)


def citation(row, pages):
    page, quote = row.get("page"), field(row, "quote")
    if type(page) is not int or not 1 <= page <= len(pages):
        return "頁碼缺漏或超出範圍，未獨立核實" + ("：" + quote if quote else ""), False, False
    if not quote:
        return f"PDF 第 {page} 頁，缺少佐證，未獨立核實", False, False
    source = pages[page-1]
    label = "AI 摘述或文字未匹配，未獨立核實"
    matched = False
    if CORRUPT.search(quote):
        label = "疑似文字損毀，未獨立核實"
    elif not quote.startswith(("圖表摘述", "摘述", "AI 摘述")) and len(re.sub(r"\s", "", quote)) >= 5:
        # 不允許短數值嵌在較長數字裡，也不把兩欄數字拼成一個數。
        def contains(fragment, text):
            left = r"(?<![\d.,+\-−])" if fragment[0].isdigit() else ""
            if fragment[0].isascii() and fragment[0].isalpha():
                left = r"(?<![A-Za-z])"
            right = r"(?!\d|[.,]\d)" if fragment[-1].isdigit() else ""
            if fragment[-1].isascii() and fragment[-1].isalpha():
                right = r"(?![A-Za-z])"
            return bool(re.search(left + re.escape(fragment) + right, text))
        if contains(quote, source):
            label, matched = "逐字相符", True
        elif normalize(quote) and contains(normalize(quote), normalize(source)):
            label, matched = "正規化相符", True
    return f"PDF 第 {page} 頁，{label}：{quote}", True, matched


def summary_fields(summary):
    result = {"公司": [], "年度": [], "邊界": []}
    year = r"((?:19|20)\d{2})"
    titles = [
        r"^(?:本管理報告審查|本(?:次)?(?:報告書?|評估|分析)(?:為|係|針對|涵蓋|聚焦於|分析)\s*)?《?(.{2,90}?)"
        r"\s*(?:(?:發行|發布)之(?:第\d+[本份冊])?|於|的|之)?\s*《?\s*" + year + r"\s*(?:年度?)?\s*(?:永續(?:發展)?|ESG|企業社會責任|溫室氣體盤查)報告",
        r"^(?:This is (?:the )?)?([A-Z].{1,80}?)(?:['’]s)?\s+(?:FY\s*)?" + year +
        r"\s+(?:corporate )?(?:sustainability|ESG) report\b",
    ]
    text = unicodedata.normalize("NFKC", summary)
    for clause in re.split(r"[。;\n]|(?<!\d),(?!\s*(?:Ltd|Inc)\b)|(?<!Co)\.\s+", text):
        clause = clause.strip().rstrip(".")
        if re.search(r"可能|疑似|推測|並非|尚待|待確認|未知|不明|或|\b(?:or|possibly|unclear|not)\b", clause, re.I):
            continue
        for pattern in titles:
            match = re.match(pattern, clause, re.I)
            if match and not re.search(r"\d{4}|^本報告|^相較|^參考|^依據|^根據|^比較|^(?:see|according|based)\b", match[1], re.I):
                if match[1] not in ("本公司", "本集團", "該公司", "公司"):
                    result["公司"].append(match[1])
                result["年度"].append(match[2])
        subject = re.match(r"^本報告書?(?:涵蓋|揭露|為|係)\s*(.{2,40}?股份有限公司)(?:\s*\([^()]*\))?\s*(?:於|在)?\s*" + year + r"年度?(?:之|的|期間|1月|永續)", clause)
        if subject:
            result["公司"].append(subject[1])
            result["年度"].append(subject[2])
        english = re.fullmatch(r"(?:the )?(?:FY\s*)?"+year+r"\s+(?:corporate )?(?:sustainability|ESG) report (?:of|for|by) (.{2,90})",clause,re.I)
        if english:
            result["公司"].append(english[2])
            result["年度"].append(english[1])
        company = re.fullmatch(r"(?:公司名稱|報導主體|報告主體|公司|company(?: name)?|reporting entity)\s*(?:[:為]|is )\s*(.{2,90})", clause, re.I)
        if company:
            result["公司"].append(company[1])
        period = re.fullmatch(r"(?:報導年度|報告年度|報導期間|報告期間|reporting (?:year|period))\s*(?:[:為是]|is )\s*(?:FY\s*)?" + year + r"(?:年度?)?", clause, re.I)
        if period:
            result["年度"].append(period[1])
    boundary = r"(?:^|[。;,\n]|\.\s+)\s*(?:報導範圍|報告範圍|報告範疇|組織邊界|報導邊界|報告邊界|邊界|(?:the )?reporting (?:scope|boundary))\s*(?:主要)?(?:涵蓋|包括|包含|為|:|covers |includes |is )\s*([^。;\n]{2,250}?)(?=,並(?:經|由|於)|。|;|\n|\.\s|$)"
    for value in re.findall(boundary, text, re.I):
        result["邊界"].append(value.rstrip("."))
    return result


def boundary_statement(pages):
    """只採同一節內的明示範圍，保留排除與章節例外。"""
    candidates = {}
    for number, page in enumerate(pages, 1):
        page = normalize(page)
        if not re.search(r"報[告導]書?(?:期間與)?(?:範[疇圍]|邊界)|本報告書依合併報表|本報告書以[^。]{2,45}為主體(?:編製)?",page):
            continue
        for match in re.finditer(
            r"本報告書?(?:揭露資訊範疇與合併財報一致。包括|財務數據與[^。]{2,70}合併財報數據邊界一致,環境與社會面向資訊則涵蓋|以[^。]{2,45}為主體(?:編製)?|(?:主要)?(?:涵蓋|範圍包括|範疇包括)|資訊揭露[期區]間[^。]{0,70}範疇(?:涵蓋|僅限)"
            r"|依合併報表原則設定組織邊界|中以集團角度[^。]{1,60}揭露邊界)[^。]{5,450}。"
            r"(?:其餘子公司未納入[^。]{1,140}。)?(?:其中[^。]{1,180}揭露範疇。)?(?:若(?:揭露|有)範疇[^。]{1,60}。)?",page):
            statement = match[0]
            if re.search(r"據點|子公司|廠區|營運實體|分公司",statement):
                candidates.setdefault(normalize(statement), (number,statement))
    if len(candidates) == 1:
        page, statement = next(iter(candidates.values()))
        return dict(value=normalize(statement),page=page,quote=statement)


def metadata(info, summary, pages, checks=()):
    aliases = {"公司": ("公司","公司名稱","company","company_name","organization","reporting_entity"),
               "年度": ("年度","報導年度","報告年度","year","reporting_year","report_year"),
               "邊界": ("邊界","報導邊界","組織邊界","報導範圍","報告邊界","boundary","reporting_boundary","scope","reporting_scope")}
    fallback = summary_fields(summary)
    # 同一範圍的簡稱與完整名單不宜用字串全等判定矛盾。
    boundary = boundary_statement(pages)
    if not boundary:
        candidates = {}
        for check in checks:
            if field(check,"id") != "D1":
                continue
            for item in [check] + (check["support"][:4] if isinstance(check.get("support"),list) else []):
                if not isinstance(item,dict) or not citation(item,pages)[2]:
                    continue
                text = normalize(field(item,"quote"))
                if re.search(r"(?:本報告書?|報導範圍|報告邊界|揭露範疇)[^。]{0,75}(?:納入|涵蓋|包含)[^。]{0,90}(?:據點|子公司|廠區|營運實體)",text):
                    candidates[text] = dict(value=text,page=item["page"],quote=item["quote"])
        if len(candidates)==1:
            boundary = next(iter(candidates.values()))
    # 僅從報告說明頁擷取報導者與期間，避免誤用發行年或比較年度。
    direct = {}
    for number, page in enumerate(pages,1):
        text = normalize(page)
        if "關於本報告書" in text:
            for m in re.finditer(r"關於本報告書「([\u3400-\u9fff]{2,35}股份有限公司)(20\d\d)年永續報告書」",text):
                for key,value in (("公司",m[1]),("年度",m[2])):
                    direct.setdefault(key,{})[value] = dict(value=value,page=number,quote=m[0])
        if number > 12:
            continue
        issuer_period = re.search(r"本(?:永續)?報告書為([\u3400-\u9fffA-Za-z]{2,32}股份有限公司)揭露((?:19|20)\d\d)年1月1日至\2年12月31日",text)
        if issuer_period:
            for key,value in (("公司",issuer_period[1]),("年度",issuer_period[2])):
                direct.setdefault(key,{})[value] = dict(value=value,page=number,quote=issuer_period[0])
        if not re.search(r"關於本?報告|報告期間|本報告書|公司全名:",text):
            continue
        for label, pattern in (
            ("公司",r"本報告書財務數據與([\u3400-\u9fffA-Za-z]{2,32}股份有限公司)\(以下簡稱本公司\)合併財報數據邊界一致"),
            ("公司",r"(?:關於本報告書[:：]?(?:歡迎閱讀|本報告書為)?|歡迎閱讀|本報告書為|公司全名:)([\u3400-\u9fffA-Za-z]{2,32}股份有限公司)(?=\(|股票代碼)"),
            ("公司",r"本報告書為([A-Za-z][A-Za-z .,()&-]{2,85}(?:Limited|Inc\.|Corporation))\s*\(以下簡稱"),
            ("年度",r"(?:本報告書揭露期間為|本報告書主要揭露|本報告書資訊揭露[期區]間為|報導期間[:為自]?)[^。;]{0,24}?((?:19|20)\d{2})年度?\("),
            ("年度",r"(?:本報告書揭露|本報告書主要報導期間為|本報告書之?報導期間(?:與合併財務報表一致,)?為)((?:19|20)\d{2})年\d{1,2}月\d{1,2}日至\1年\d{1,2}月\d{1,2}日"),
        ):
            match = re.search(pattern,text)
            if match:
                direct.setdefault(label,{})[match[1]] = dict(value=match[1],page=number,quote=match[0])
    if not fallback["邊界"]:
        for check in checks:
            if field(check,"id") == "D1":
                for key in ("basis","reason"):
                    fallback["邊界"].extend(summary_fields(field(check,key))["邊界"])
    profile, basic = {}, []
    for label, keys in aliases.items():
        options = {}
        for key in keys:
            row = info.get(key) if isinstance(info, dict) else None
            value = row.get("value") if isinstance(row, dict) else row
            if label == "年度" and type(value) is int:
                value = str(value)
            if isinstance(value, str) and value.strip().lower() not in ("","待確認","未知","未提供","證據不足","不詳","n/a","unknown"):
                options[value.strip()] = row
        verified_boundary = label == "邊界" and any(
            isinstance(row,dict) and citation(row,pages)[2] and normalize(value) in normalize(field(row,"quote"))
            for value,row in options.items())
        if label == "邊界" and boundary:
            options = {boundary["value"]:boundary}
        elif not verified_boundary:
            for value in fallback[label]:
                options.setdefault(value.strip(), None)
        choices = {}
        for value, row in options.items():
            key = normalize(value).casefold()
            if label == "年度":
                year = re.fullmatch(r"(?:fy\s*)?((?:19|20)\d{2})(?:年度?)?(?:\([^()]*\))?", key)
                if not year:
                    choices.clear()
                    break
                value = key = year[1]
            if label == "公司":
                key = re.sub(r"(?<=有限公司)\([^()]*\)$","",key)
            choices.setdefault(key, (value, row))
        if len(direct.get(label,{})) == 1:
            name, source = next(iter(direct[label].items()))
            if not choices or normalize(name).casefold() in choices:
                choices = {name:(name,source)}
        value, row = next(iter(choices.values())) if len(choices) == 1 else ("待確認", None)
        if (re.search(r"待確認|不明|未知|可能|\b(?:unclear|unknown)\b",value,re.I)
                or (re.search(r"或|\bor\b", value, re.I) and not (label=="邊界" and boundary))
                or (label == "公司" and re.search(r"與|、|\band\b",value,re.I))
                or CORRUPT.search(value)):
            value, row = "待確認", None
        hint = ""
        if value != "待確認":
            if isinstance(row, dict):
                detail, _, matched = citation(row, pages)
                hint = f"（{detail}）"
                matched = matched and normalize(value) in normalize(field(row,"quote"))
                if not matched and "未獨立核實" not in detail:
                    hint = f"（引文未直接支持欄位值，{detail}）"
            else:
                matched = False
            if not matched:
                value += "（AI 辨識，未獨立核實）"
        profile[label] = value
        basic.append(f"- {label}：{value}{hint}")
    return profile, basic, boundary


def document_warnings(pages, summary):
    warnings = []
    number = r"(\d[\d,]*(?:\.\d+)?)"
    for page, text in enumerate(pages, 1):
        if "平均" in text and "訓練" in text:
            for match in re.finditer(r"(?:主管\s+非主管|男\s+女)\s+合計.{0,180}?合計\s+" +
                                     number + r"\s+" + number + r"\s+" + number, text, re.S):
                if not re.search(r"平均.{0,6}時數", text[max(0,match.start()-80):match.end()+80]):
                    continue
                a, b, total = (Decimal(v.replace(",","")) for v in match.groups())
                if not min(a,b) <= total <= max(a,b):
                    warnings.append(f"PDF 第 {page} 頁：訓練時數合計欄 {total} 超出兩組平均 {a}、{b} 的範圍。不可加總平均值，請核對人數與總時數。")
        if "取水量" in text or "耗水量" in text:
            water = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", normalize(text))
            for value in re.findall(r"(?:取水量|耗水量)(?:為|:)?(\d+(?:\.\d+)?)立方公尺", water):
                if re.search(r"千立方公尺.{0,30}水量"+re.escape(value)+r"(?![\d.])",water):
                    warnings.append(f"PDF 第 {page} 頁：水量 {value} 同頁出現立方公尺與千立方公尺，請核對表頭與註腳，勿直接換算。")
    for value in re.findall(r"水量.{0,8}?"+number+r"\s*千立方公尺", summary):
        if re.search(r"水量.{0,8}?"+re.escape(value)+r"\s*(?:公噸|噸)",summary):
            warnings.append(f"摘要水量 {value} 同時使用千立方公尺及公噸，須確認範圍與換算依據。")
    return list(dict.fromkeys(warnings))


CONFLICT_STATES = ("已確認矛盾", "差異待核", "未發現矛盾", "資訊不足")


def conflict_state(row):
    """以結構狀態為主。舊回覆逐子句辨識極性，保留未能排除的差異。"""
    state = field(row, "conflict_status")
    detail = field(row, "conflict")
    if state in CONFLICT_STATES[:2]:
        return state, detail or state
    if state and state not in CONFLICT_STATES:
        return "差異待核", "矛盾狀態無法辨識，請核對原文"
    if not detail:
        return state or "資訊不足", ""
    clear = False
    # 只接受否定詞管轄完整的單一判斷；雙重否定、混合敘述及未知格式保守待核。
    for clause in re.split(r"[。；，;,\n]|但是?|然而|惟|卻|仍|另有|不過|且|並有", detail):
        part = clause.strip()
        if not part or re.fullmatch(r"(?:第[\d、至 ]+頁|經(?:核對|比對|查核))",part):
            continue
        if re.fullmatch(r"(?:資料|資訊|證據)不足|無法(?:確認|判斷|比對)|未能確認", part):
            state = "資訊不足"
            continue
        if re.fullmatch(r"無|沒有|未發現|無異常|一致|無重大異常|none|no conflicts?",part,re.I):
            clear = True
            continue
        negative = re.search(r"並無|未見|未發現|未查出|沒有|不存在|無(?!法|從|論|關)",part)
        if not negative or re.search(r"不|非|未|難|疑|可能|矛盾|差異|衝突",part[:negative.start()]):
            return "差異待核", detail
        tail = part[negative.end():]
        if (re.search(r"不無|無|非|未|存在|有|出現|另|[0-9]|可能|待核|疑似",tail) or
                not re.fullmatch(r"[^。；]{0,35}?(?:衝突|矛盾|差異|不一致|出入|落差)(?:之處|處|情形|問題|情況)?",tail)):
            return "差異待核",detail
        clear = True
    return ("資訊不足" if state=="資訊不足" or not clear else "未發現矛盾"), ""


def projected(text):
    """達成率是實績欄的比率，不是目標值。預估、未來期限及目標欄仍須排除。"""
    if not FUTURE.search(text):
        return False
    if re.search(r"預計|預估|預期|規劃|將於|可望|預測|目標值|projected|expected|will\b",text,re.I):
        return True
    if re.search(r"達(?:成|標)率\s*[:為達]?\s*\d+(?:\.\d+)?\s*%",normalize(text)):
        return bool(re.search(r"短期目標|中期目標|長期目標|承諾|未來|目標達成率|達成率目標",text)
                    and not re.search(r"實際|實績|已達",text))
    return not re.search(r"實際|已達|實績|已完成|actual|achieved",text,re.I)


def check_claim(row, criterion, warnings):
    reason, quote = field(row,"reason"), field(row,"quote")
    if criterion == "排放績效與單位":
        scope3 = r"(?:範疇[三3]|scope\s*3)"
        if (re.search(scope3,reason,re.I) and not re.search(scope3,quote,re.I)
                and re.search(r"類別\s*[三四五六3-6]",quote)
                and not re.search(r"不能|不等|不可|無法|未換算",reason)):
            return "ISO 間接排放類別不能單獨證明完整 Scope 3，請核對活動對應、邊界及排除。"
    if criterion == "進度與差距處理" and re.search(r"碳費情境|風險情境|情境下|財務影響|scenario|projected financial",quote,re.I):
        return "情境推估或財務影響無法單獨證明當期目標進度與差距處理"
    if CORRUPT.search(quote + " " + reason):
        return "疑似文字損毀，請回查 PDF"
    for warning in warnings:
        if ("訓練時數" in warning and re.search(r"平均.{0,8}(?:時數|受訓|訓練)",reason+quote)
                or "水量" in warning and re.search(r"[取用耗]水量",reason+quote)):
            return warning
    if criterion in ("排放績效與單位","環境措施與量化結果","量化成果與比較","進度與差距處理"):
        if projected(quote):
            return "佐證為目標、承諾或預估，實績待核對"
    if criterion == "跨期可比性與查驗範圍" and re.search(r"14064|盤查查驗",quote) and re.search(r"報告書.{0,5}(?:取得|通過|獲得)",reason):
        return "盤查查驗不能證明整份永續報告已取得確信"
    pattern = r"(?<![\d.])([+-]?\d[\d,]*(?:\.\d+)?)\s*(千立方公尺|立方公尺|公噸二氧化碳當量|公噸|噸|小時|%|m3|kWh|MWh|GWh|kgCO2e|tCO2e|GJ|TJ|hours?|tonnes?)"
    def amounts(value):
        return [(Decimal(num.replace(",","")), unit) for num,unit in re.findall(pattern,unicodedata.normalize("NFKC",value))]
    actual, stated = amounts(quote), amounts(reason)
    if len(actual) == len(stated) == 1 and actual != stated:
        from .pdf_metrics import UNITS, quantity
        for pattern in (r"20\d{2}年度?",r"母公司|子公司|合併|集團",r"範疇[一二三123]|Scope\s*[123]",r"基準年|基期|預估|估算|目標"):
            left, right = re.findall(pattern,quote), re.findall(pattern,reason)
            if left != right and (left and right or "基期" in pattern):
                return ""
        if actual[0][1] in UNITS and stated[0][1] in UNITS:
            a,b = [quantity(str(value),unit) for value,unit in (actual[0],stated[0])]
            if a[0] == b[0] and a[1] == b[1]:
                return ""
        if actual[0][0] == stated[0][0] or actual[0][1] == stated[0][1]:
            return "判讀與引文的數值或單位不一致，請核對年度、範圍與換算依據"
    return ""


def unresolved_gap(review):
    """按子句判斷缺口極性。轉折、並列與新述詞終止前一否定的作用域。"""
    for clause in re.split(r"[，。；,;：！\n]|但是?|惟|然而|仍|卻|並且|同時|另有|以及|且", review):
        for gap in re.finditer(r"缺(?:少|乏)?必要|缺少|未揭露|無法核對|未能確認|重大缺口尚|未說明|未交代|未解釋", clause):
            prefix = clause[:gap.start()]
            negative = re.search(r"(?:未發現|未見|查無|沒有(?:發現)?|不存在|無(?!法|從|論|關))([^無未不]*)$", prefix)
            if not negative or re.search(r"確認|提及|表示|發生|指出|發現|之後|[及與]|為", negative[1]):
                return True
    return bool(re.search(r"仍缺",review))


def full_support(row, code, quotes):
    """查驗暫評是否有實質說明。定位由引文處理，不再從檢視文字猜測頁碼。"""
    basis, review = field(row,"basis"), field(row,"review")
    if not basis or not quotes or ("review" in row and not review) or unresolved_gap(review):
        return False
    if re.search(r"僅提及|無法核對|未能比對|無法確認|not verifiable", field(row,"consistency"), re.I):
        return False
    if not any(len(normalize(q)) >= 6 and not re.fullmatch(
            r"(?:本公司)?(?:重視|關注|提及|揭露).{0,12}[。.]?",q) for q in quotes):
        return False
    if code in ("E1","E2","S2","T1"):
        numbers = re.findall(r"(?<![\dA-Za-z])\d+(?:[.,]\d+)*(?!\d)", "；".join(quotes))
        if not any(not re.fullmatch(r"(?:19|20)\d{2}", n) for n in numbers):
            return False
    return True


def applicability(source, year):
    if not source:
        return "來源未核對，適用性待確認。"
    effective, published = source.get("effective"), source.get("published")
    audience = source.get("audience") or "待確認"
    note = f"{source['obligation']}，適用對象：{audience}。生效日：{effective or '待確認'}。"
    if year and any(date and date[:4].isdigit() and int(date[:4]) > year for date in (effective,published)):
        return note + "此版本晚於報導年度，僅作後續改善參考，當年度須另查歷史版本。"
    return note + "適用性須依報導期間、企業資格及採用條件確認，不能僅憑引用判定合規。"
