"""只比對同一指標、期間、範疇、狀態與計量維度；保留原始數字。"""
from decimal import Decimal as D
import re
import unicodedata

UNITS = {}
for dimension, factors in {
    "元":{"元":1,"千元":1000,"仟元":1000,"萬元":10000,"百萬元":10**6,"佰萬元":10**6,"億元":10**8},
    "MJ":{"kWh":"3.6","度":"3.6","萬度":36000,"MWh":3600,"GWh":3600000,"GJ":1000,"TJ":1000000},
    "kgCO2e":{"kgCO2e":1,"tCO2e":1000,"公噸CO2e":1000,"公噸二氧化碳當量":1000},
    "L":{"L":1,"公升":1,"升":1,"公秉":1000,"m3":1000,"立方公尺":1000,"千立方公尺":10**6,"百萬公升":10**6,"ML":10**6},
    "%":{"%":1},"百分點":{"百分點":1}
}.items():
    UNITS.update({unit:(dimension,D(scale)) for unit,scale in factors.items()})

NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
METRIC = r"綠色採購|總採購|環境管理支出|營收|能源消耗量|再生能源使用量|用電量|耗水量|取水量|排水量|溫室氣體排放量|碳排放量|排放量|女性高階主管占比"
CLAIM = re.compile(rf"({METRIC})(?:金額|占比|比例|總計|合計|總額|實績|實際|達|約|為|:|新臺幣|新台幣|台幣|TWD|\s)*({NUMBER})\s*("+
                   "|".join(sorted(UNITS,key=len,reverse=True))+r")(?![A-Za-z/])")


def number(text):
    return D(text.replace(",",""))


def quantity(value,unit):
    dim, scale = UNITS[unit]
    return dim,number(value)*scale


def claims(text, year, *, positions=False):
    for part in re.finditer(r"[^。；;\n]+",unicodedata.normalize("NFKC",text)):
        clause = part[0]
        if re.search(r"美元|美金|人民幣|港幣|USD|EUR|日圓|歐元",clause):
            continue
        for m in CLAIM.finditer(clause):
            segment = re.split(r"(?<!\d),|,(?!\d)",clause[:m.end()])[-1]
            periods = re.findall(r"((?:19|20)\d\d)\s*年度?",segment)
            bounds = re.findall(r"母公司|子公司|集團|合併|個體",segment)
            scopes = re.findall(r"(?:範疇|Scope)\s*([123一二三](?:[、+及與][123一二三])*)",segment,re.I)
            if len(periods)>1 or len(bounds)>1 or len(scopes)>1 or re.search("基準|基期|去年|前期|同比|預計|約|較|減少|增加|前年|上年度",segment):
                continue
            before = clause[:m.end()-len(segment)]
            if not periods and re.search(r"(?:19|20)\d\d\s*年|母公司|合併|子公司|集團|預估|預測|預計|基期",before):
                continue
            if re.search(r"(?:(?:19|20)\d\d\s*[年/.-]?\s*(?:第?\d+[季月]|Q[1-4])|上半年|下半年|截至|累計)", segment):
                continue
            if re.match(r"\s*(?:目標|上限|以下|以上|/)",clause[m.end():]):
                continue
            period = int(periods[0]) if periods else year
            if not period:
                continue
            mode = "目標" if re.search("目標|承諾",segment) else "估計" if re.search("估|預測|推算",segment) else "實績"
            dim, value = quantity(m[2],m[3])
            method = tuple(re.findall(r"市場基準|地[域區]基準|地點基準|位置基準",segment))
            key = (m[1],dim,period,tuple(bounds),tuple(scopes),method,mode)
            if positions:
                yield key,value,m[2]+m[3],part.start()+m.start(2),part.start()+m.end(3),bool(periods)
            else:
                yield key, value, m[2]+m[3]


def reconcile_amounts(summary, checks, pages, year):
    """只訂正模型敘述的金額倍數。引文、頁碼及原始回覆一律保持原樣。"""
    if not year:
        return summary,checks,{}
    evidence = {}
    for n,text in enumerate(pages,1):
        if "元" not in text:
            continue
        for key,value,raw,_,_,dated in claims(text,year,positions=True):
            if key[1]=="元" and key[2]==year and key[-1]=="實績":
                entries = evidence.setdefault(key,{})
                hits = entries.setdefault(value,[])
                if dated:
                    hits.append((n,raw))
    corrections = {}

    def revise(text,section):
        normalized = unicodedata.normalize("NFKC",text)
        edits = []
        for key,value,raw,start,end,_ in claims(normalized,year,positions=True):
            options = evidence.get(key,{})
            if len(options)!=1 or value in options:
                continue
            actual,hits = next(iter(options.items()))
            if not hits or not actual or not value:
                continue
            page,source = hits[0]
            # 單位錯置須數字本身相同，不用相似數值覆寫疑似口徑差異。
            if number(re.match(NUMBER,raw)[0])!=number(re.match(NUMBER,source)[0]):
                continue
            ratio = max(actual,value)/min(actual,value)
            edits.append((start,end,source))
            note = corrections.setdefault(key,dict(sections=[],page=page,source=source,wrong=raw,ratio=ratio))
            if section not in note["sections"]:
                note["sections"].append(section)
        if not edits:
            return text
        for start,end,source in reversed(edits):
            normalized = normalized[:start]+source+normalized[end:]
        return normalized

    summary = revise(summary,"摘要")
    updated = []
    for row in checks:
        copy = row.copy()
        for name in ("reason","basis","review","consistency","advice"):
            if isinstance(row.get(name),str) and isinstance(row.get("id"),str):
                copy[name] = revise(row[name],row["id"])
        updated.append(copy)
    return summary,updated,corrections


def inconsistencies(summary, checks, pages, year):
    sections = [("摘要",summary)]
    for row in checks:
        if not isinstance(row.get("id"),str):
            continue
        for key in ("reason","basis","consistency","review","quote"):
            if isinstance(row.get(key),str):
                sections.append((row["id"],row[key]))
        if isinstance(row.get("support"),list):
            sections.extend((row["id"],part["quote"]) for part in row["support"][:4]
                            if isinstance(part,dict) and isinstance(part.get("quote"),str))
    groups = {}
    for section,text in sections:
        for k,v,raw in claims(text,year):
            groups.setdefault(k,{}).setdefault(v,{})[section] = raw
    conflicts = {}
    sources = {}
    if any(len(values)>1 for values in groups.values()):
        for n,text in enumerate(pages,1):
            for k,v,raw in claims(text,year):
                if k in groups and v in groups[k]:
                    sources.setdefault(k,{})[n,raw] = v
    for key, values in groups.items():
        if len(values)<2:
            continue
        entries = sources.get(key,{})
        refs = [f"PDF 第 {n} 頁 {raw}" for n,raw in entries]
        ordered = sorted(values)
        ratio = ""
        if ordered[0]>0:
            multiple = ordered[-1]/ordered[0]
            if multiple >= 2:
                ratio = f"（相差 {multiple:,.4f}".rstrip("0").rstrip(".")+" 倍）"
        parts = [f"{s} {raw}" for items in values.values() for s,raw in items.items()]
        kind = "原表差異待查" if len(set(entries.values()))>1 else "AI 摘述待查"
        issue = (f"{kind}｜{key[2]} 年{''.join(key[3]+key[4]+key[5])}{key[0]}{key[-1]}數值矛盾待核對："+"、".join(parts[:6])+ratio+"。"+
                 ("；".join(refs[:3]) or "未定位同口徑原文")+"。先比對原表單位、期間及合併範圍，不逕認企業缺失。")
        for items in values.values():
            for section in items:
                conflicts.setdefault(section,{})[key] = issue
    return {k:"\n".join(v.values()) for k,v in conflicts.items()}


def performance_alerts(original, year):
    """只接受同一原頁上具有明確期間、指標、欄序與方向的觀察，不參與揭露評分。"""
    if not year:
        return []
    alerts = {}

    def add(rank, label, fact, action):
        alerts.setdefault((rank,label),set()).add((fact,n,action))

    for n, raw in enumerate(original,1):
        text = unicodedata.normalize("NFKC",raw)
        compact = re.sub(r"\s+","",text)
        if str(year) not in compact:
            continue
        header = re.search(rf"{year}年目標{year}年執行成果",compact)
        if header:
            row = re.search(r"員工敬業度(?:調查)?\(分\)\s*(?:≧|≥|>=)\s*(\d+(?:\.\d+)?) +(\d+(?:\.\d+)?)(?=\s|$)",text)
            if row and len(re.sub(r"\s+","",text[:row.start()])) >= header.end() and number(row[2]) < number(row[1]):
                add(0,"員工敬業度",f"{year} 年 {row[2]} 分，目標至少 {row[1]} 分，差 {number(row[1])-number(row[2])} 分",
                    "請人資按部門拆解低分題項，訂定改善負責人與期限，下次以同量表複測。")
        m = re.search(rf"女性(?:主管|管理階層)[^。]{{0,38}}?比例於{year}年達({NUMBER})%之目標[^。]{{0,75}}?{year}年[^。]{{0,60}}?女性管理階層比例為({NUMBER})%",compact)
        if m and number(m[2]) < number(m[1]):
            add(0,"女性主管占比",f"{year} 年 {m[2]}%，目標 {m[1]}%，差 {number(m[1])-number(m[2])} 個百分點",
                "請人資依各管理層級核對在職與晉升名冊，按季追蹤相同分母的占比與差距。")
        m = re.search(rf"{year}年(?:溫室氣體)?範疇三之總排放量為({NUMBER})tCO2e,相較前一年度有所增加,未達成每年減少({NUMBER})%之目標",compact)
        if m:
            scope = "（僅母公司）" if "統計範疇僅涵蓋合併財務報表母公司" in compact else ""
            cause = "，報告歸因於係數更新" if compact[m.end():].startswith(",主要原因為碳排放係數更新") else ""
            add(0,"範疇三排放"+scope,f"{year} 年 {m[1]} tCO2e，較前一年增加，未達年減 {m[2]}%{cause}",
                "請碳管理單位按類別列示兩年活動量及係數版本，以同一組係數重算並拆解變動原因。")
        turnover = re.search(rf"(?m)^(?:類別|年度|項目)? *(20\d\d(?: +20\d\d){{1,8}}) *\r?\n(?:離職員工數[^\n]*\n)?離職率\(%\) +([\d.]+(?: +[\d.]+){{1,8}}) *\r?$",text)
        if turnover:
            years, values = turnover[1].split(), turnover[2].split()
            if (len(years)==len(values) and years[-2:]==[str(year-1),str(year)]
                    and all(re.fullmatch(r"\d+(?:\.\d+)?",v) for v in values)):
                before, now = map(number,values[-2:])
                if now > before:
                    add(1,"離職率",f"{year-1} 年 {before}% → {year} 年 {now}%，增加 {now-before} 個百分點",
                        "請人資區分自願與非自願離職，核對年度平均人數及離職清冊，逐季追蹤高流失單位。")
        loss = re.search(rf"{year}年度?稅後虧損(?:新臺幣|新台幣)({NUMBER})(億元|百萬元|仟元|萬元)",compact)
        if loss:
            add(2,"稅後虧損",f"{year} 年新臺幣 {loss[1]} {loss[2]}",
                "請財務核對合併損益表與營運成本變動，量化主要損益因素。")
        correction = re.search(rf"{year}年度[^。]{{0,45}}?發現(20\d\d)年度已分配之經濟價值合計數據存在計算錯誤,已於本年度完成更正",compact)
        if correction and int(correction[1])<year:
            add(3,"分配經濟價值",f"{correction[1]} 年合計計算錯誤已於 {year} 年更正",
                "請財務保留更正前後明細與公式，重算歷年合計及差額供追溯。")
    labels = ("當年未達標","績效惡化","經營風險","歷史更正")
    return [(f"{labels[rank]}｜{label}：{fact}（PDF 第 {page} 頁）。",action)
            for (rank,label),items in sorted(alerts.items()) if len(items)==1
            for fact,page,action in items]


def performance(original,year):
    """只取具名、明示成果與期限的配對，不把不同年度或累計數互相比較。"""
    results = []
    if not year:
        return results

    def add(label, actual, target, due, page):
        if (due < year or not re.search(r"減少|減量|占比|比例|比率|連動|比重|使用率",label)
                or re.search(r"上限|以下|不得超過|少於|低於|離職|事故|職災|違規|不合格|超標率|損失|廢棄率|化石燃料",label)):
            return
        gap = number(target)-number(actual)
        state = ("未到期，追蹤進度" if due>year else "當年未達標" if gap>0 else "當年達標")
        role = ("採購" if "採購" in label else "人資與薪酬" if re.search("主管|薪酬",label) else "永續與營運")
        records = ("採購總帳與綠色產品認證明細" if "採購" in label else
                   "主管名冊及職級定義" if "主管" in label else
                   "獎酬權重表及核定紀錄" if "薪酬" in label else
                   "綠電憑證與總用電帳單" if "再生能源" in label else
                   "基期及當期排放清冊" if "排放" in label else "原始統計表")
        action = "追查未達原因並訂補正期限" if gap>0 and due==year else "逐年核對里程碑與基期"
        results.append(f"{state}｜{label}：{year} 實績 {actual}%，{due} 目標 {target}%，"
                       f"{'差距' if gap>=0 else '超出'} {abs(gap):f} 個百分點（PDF 第 {page} 頁）。"
                       f"請{role}單位以{records}核對同範圍分子、分母並重算至揭露精度，{action}。")

    for n,raw in enumerate(original,1):
        text = unicodedata.normalize("NFKC",raw).replace("\r","")
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        for i,line in enumerate(lines):
            if not i:
                continue
            period = re.fullmatch(rf"{year}\s*年?\s*(?:成果|實績)\s*(20\d\d)\s*年?\s*目標",line)
            if period and i+1<len(lines):
                label = lines[i-1]
                pair = re.fullmatch(r"(?:減少)?\s*(\d+(?:\.\d+)?)%\s+(?:減少)?\s*(\d+(?:\.\d+)?)%",lines[i+1])
                if not pair:
                    continue
                # 雙欄並排時必須同時有兩組完整表頭與數值。
                if lines[i+2:i+3]==[line] and i+3<len(lines):
                    cols = re.fullmatch(r"(.+?(?:幅度|占比|比率))\s+(.+)",label)
                    other = re.fullmatch(r"(\d+(?:\.\d+)?)%\s+(\d+(?:\.\d+)?)%",lines[i+3])
                    if not cols or not other:
                        continue
                    label = cols[1]
                    add(cols[2],*other.groups(),int(period[1]),n)
                if "%" not in label:
                    add(label,*pair.groups(),int(period[1]),n)
            elif re.fullmatch(rf"{year}\s*成果",line) and i+3<len(lines):
                pair = re.fullmatch(r"(\d+(?:\.\d+)?)% (20\d\d)\s*目標 (\d+(?:\.\d+)?)%"," ".join(lines[i+1:i+4]))
                if pair:
                    j=i-1
                    while j>=0 and re.fullmatch(r"(?:[A-Z]+|20\d\d\s*(?:成果|目標))",lines[j]):
                        j-=1
                    if j>=0 and not re.search(r"%|目標",lines[j]):
                        add(re.split(r"評比\s+",lines[j])[-1],pair[1],pair[3],int(pair[2]),n)
        for m in re.finditer(rf"{year}\s*年[^。]{{0,24}}?(綠色採購|在地採購|本地採購)[^。]{{0,42}}?[占佔]總採購[^。]{{0,10}}?(\d+(?:\.\d+)?)%,(?:接近|超過|達成|未達)?(?:原訂|當年)\s*(\d+(?:\.\d+)?)%\s*目標",text):
            add(m[1]+"占比",m[2],m[3],year,n)
        for m in re.finditer(rf"PUE[^。\n]{{0,12}}由\s*(20\d\d)\s*年基準年\s*(\d+\.\d+)[^。\n]{{0,15}}{year}\s*年已(?:優化|降)至\s*(\d+\.\d+)",text):
            base, actual = D(m[2]), D(m[3])
            if base:
                results.append(f"PUE｜{m[1]} 基期 {base}，{year} 實績 {actual}，基期減當期 {base-actual}，相對降幅 {(base-actual)*100/base:.2f}%（PDF 第 {n} 頁）。請機房營運單位核對同範圍總用電及資訊設備電量。")
        limit = re.search(rf"{year}\s*年[^。]{{0,75}}(?:均無|並無|無任何|沒有|未有)[^。]{{0,35}}(?:裁罰|行政處分)[^。]{{0,40}}重大影響[^。]{{0,10}}。",text)
        if limit:
            results.append(f"待核實｜裁罰重大性（PDF 第 {n} 頁）：{limit[0].replace(chr(10),'')} 不能據此推論完全無裁罰。請法遵單位逐案核對處分清冊、金額與重大性門檻，分列重大及非重大件數。")
    return list(dict.fromkeys(results))


def reconcile_highlights(pages, year):
    """對照同年度摘要與明細。保留原單位，不能推定摘要與明細的分母或邊界相同。"""
    disputed = set()
    if not year:
        return {}, disputed
    def unique(pattern):
        hits = [(i,m) for i,t in enumerate(pages,1) for m in re.finditer(pattern,t)]
        return hits[0] if len(hits)==1 else (None,None)

    notes = {}
    a, water = unique(rf"{year}年使用自來水\s*({NUMBER})百萬公升")
    b, intake = unique(rf"{year}年度?總取水量為({NUMBER})噸")
    if water and intake and number(water[1]) == number(intake[1]):
        note = (f"用水口徑待核｜{year} 年 PDF 第 {a} 頁自來水 {water[1]} 百萬公升，"
                f"第 {b} 頁總取水量 {intake[1]} 噸。數字相同但指標與單位不同，不能直接換算或擇一認定。")
        _, revenue = unique(rf"{year}年度?營業收入({NUMBER})(?:佰|百)萬元")
        intensity = re.search(rf"用水密集度方面[^。]{{0,80}}?至{year}年為({NUMBER})噸/百萬元營收",pages[b-1])
        if revenue and intensity and number(revenue[1]):
            ratio = number(intake[1])/number(revenue[1])
            note += (f"若用營業收入 {revenue[1]} 百萬元試算為 {ratio:.3f} 噸／百萬元，"
                     f"原列 {intensity[1]}。請環管與財務核對據點、水費單及營收分母。")
        sites = re.search(r"全台(\d+)個營運據點[^。]{0,12}推動水資源管理",pages[b-1])
        if sites:
            note += f"推動水管理的 {sites[1]} 個據點未必等於取水統計範圍。"
        notes["E2"] = note
        disputed.add(("水",number(water[1])))
    a, headline = unique(rf"{year}年排放\s*([\d,]+\.\d+(?: +\d+)?)\s*公噸\s*/?\s*CO2e")
    pair = rf"\s*{NUMBER}\s+({NUMBER})"
    b, row = unique(rf"項目{int(year)-1}年排放量{year}年排放量類別一{pair}類別二{pair}類別三{pair}"
                    rf"範疇一、二、三合計\(CO2e公噸\){pair}")
    if row:
        amounts = [number(v) for v in row.groups()]
        total = sum(amounts[:3])
        delta = abs(total-amounts[-1])
        note = (f"排放量對照｜PDF 第 {b} 頁 {year} 年類別一至三 "
                f"{row[1]} + {row[2]} + {row[3]} = {total:,f} tCO2e，表列 {row[4]}。")
        if delta:
            note += ("差額在列示精度內。" if delta<=sum(map(_half_unit,amounts)) else "分項與合計差額待查。")
        if headline:
            value = number(headline[1].replace(" ",""))
            if abs(total-value)>_half_unit(value)+sum(map(_half_unit,amounts[:3])):
                disputed.add(("排放",value))
                note += (f"第 {a} 頁列「{headline[1]}」，按連續小數解讀為 {value:,f}，"
                         f"與分項加總相差 {abs(total-value):,f} tCO2e。超出列示精度，請核對盤查清冊、邊界和版本，摘要數字待確認。")
        sites = re.search(rf"{year}年[^。]{{0,32}}溫室氣體排放盤查範圍涵(?:蓋)?旗下(\d+)個營運據點",pages[b-1])
        if sites:
            note += f"營運盤查涵蓋 {sites[1]} 個據點。"
        n, financed = unique(rf"投融資組合溫室氣體排放量為({NUMBER})\(tCO2e\)")
        if financed:
            note += f"第 {n} 頁投融資組合 {financed[1]} tCO2e 另列，不直接合併。"
        notes["E1"] = note+"表列類別不能直接推定完整 Scope 3。"
    n, target = unique(rf"(單位人均碳排量|人均碳排放量)至{year}年(增加|減少)({NUMBER})%\s*\((20\d\d)年為基期\)"
                       rf"[^。]{{0,225}}?\1至(20\d\d)年(減少|降低)({NUMBER})%\s*\(\4年為基期\)")
    if target and int(target[5])>int(year):
        notes["T2"] = (f"期中進度｜PDF 第 {n} 頁，{target[1]}以 {target[4]} 年為基期，"
                       f"{year} 年{target[2]} {target[3]}%，{target[5]} 年目標{target[6]} {target[7]}%。"
                       "期限未到，不能以本期表現判定最終成敗。請核對兩年排放源、人數分母與年度里程碑。")
    n, green = unique(rf"採購(?=[^。]{{0,26}}(?:環保|節能|省電))[^。]{{0,35}}?占全年採購金額({NUMBER})%。\s*{year}年目標為({NUMBER})%")
    if green and f"{year}年績效成果" in pages[n-1] and number(green[1])<number(green[2]):
        notes["procurement"] = (f"當年度落差｜PDF 第 {n} 頁，{year} 年環保採購占全年採購 {green[1]}%，"
                       f"目標 {green[2]}%，差 {number(green[2])-number(green[1])} 個百分點。請採購單位核對認證清單與年度分母。")
    return notes, disputed


def _half_unit(value):
    return D("0.5") * D(1).scaleb(value.as_tuple().exponent)


def category_totals(pages, year):
    """同一年度、單位、欄序明確的 ISO 類別表。略過小計，破折號不補零。"""
    if not year:
        return []
    notes = []
    for n,page in enumerate(pages,1):
        if not re.search(r"ISO[- ]?14064-1(?!\d)",page,re.I):
            continue
        table = re.search(rf"{year}年溫室氣體盤查數據排放源.{{0,40}}?\((公噸CO2e(?:/年)?|tCO2e)\)"
                          rf".{{0,20}}?比例\s*\(\s*%\s*\)(.{{1,900}}?)總計\s*({NUMBER})\s+100(?:\.0+)?%",page)
        if not table or not number(table[3]):
            continue
        rows = re.findall(rf"\(類別\s*([1-6])\s*\)\s*({NUMBER}|[-—])\s+({NUMBER})%",table[2])
        if sorted(i for i,_,_ in rows)!=list("123456"):
            continue
        total = number(table[3])
        values = {i:number(v) for i,v,_ in rows if v not in ("-","—")}
        if not values:
            continue
        subtotal = sum(values.values())
        delta = abs(subtotal-total)
        tolerance = _half_unit(total)+sum(map(_half_unit,values.values()))
        detail = "、".join(f"類別{i} {v:,f}" for i,v in values.items())
        issues = []
        for i,_,pct in rows:
            if i in values and abs(values[i]*100-total*number(pct)) > (
                    total*_half_unit(number(pct))+100*_half_unit(values[i])+number(pct)*_half_unit(total)):
                calculated = values[i]*100/total
                diff = abs(calculated-number(pct))
                issues.append(f"類別{i}占比原列 {pct}%、試算 {calculated:.4f}%（差 {diff:.4f} 個百分點），"
                              + ("差距在末位一單位內，請核對分配及捨入方式" if diff <= 2*_half_unit(number(pct))
                                 else "請核對分母與單位"))
        if delta:
            issues.append(f"差額 {delta}，"+("可能為顯示精度差異" if delta<=tolerance else "需核對未列值及原表口徑"))
        if len(values)<6:
            issues.append("破折號未當作零排放")
        notes.append(f"PDF 第 {n} 頁 ISO 14064-1 類別表｜{year} 年{detail}，"
                     f"已列數值加總 {subtotal:,f}，表列 {total:,f} {table[1]}。"
                     + ("；".join(issues)+"。" if issues else "")+"未換算為 GHG Protocol 範疇三。"
                     + ("請碳管理單位以未捨入數值核對各列分母，逐列記錄差額原因。" if issues else ""))
    return notes


def verify_totals(summary, pages, year):
    """僅驗算摘要明列的同一主體數對，兩數與合計須在同頁連續出現。"""
    if not year:
        return []
    text = re.sub(r"\s+","",unicodedata.normalize("NFKC",summary))
    results = []
    pattern = rf"{year}年範疇一及範疇二溫室氣體排放量合計為({NUMBER})(公噸CO2e|tCO2e)\((母公司|子公司|集團)範疇一為({NUMBER})\2,範疇二為({NUMBER})\2\)"
    for m in re.finditer(pattern,text):
        total, first, second = map(number,(m[1],m[4],m[5]))
        label = m[3]
        for n,page in enumerate(pages,1):
            if not (str(year) in page and label in page and "範疇一" in page and "範疇二" in page and "tCO2e" in page):
                continue
            if not re.search(r"(?<![\d.,])"+r"\s+".join(map(re.escape,(m[4],m[5],m[1])))+r"(?![\d.])",page):
                continue
            note = (f"算術覆核｜{year} {label}範疇一、二（PDF 第 {n} 頁）：{first} + {second} = {first+second} tCO2e。"
                    "僅核對摘要所列數對與原表，非合併總量或獨立查驗。")
            delta = abs(first+second-total)
            if delta and delta <= sum(map(_half_unit,(first,second,total))):
                note += f"差額 {delta} tCO2e 在原表列示精度可解釋範圍內，請核對未捨入值。"
            elif delta:
                note += f"合計與摘要 {total} 矛盾，請碳管理單位逐欄核對至差額為零。"
            else:
                base = re.search(label+rf"範疇一及範疇二基準年為(20\d\d)年,排放量({NUMBER})\s*tCO2e",page)
                if base and number(base[2]) and int(base[1])<year:
                    drop = (1-total/number(base[2]))*100
                    note += f"較 {base[1]} 基期 {base[2]} tCO2e 減量 {drop:.2f}%。"
            results.append(note)
            break
    return results
