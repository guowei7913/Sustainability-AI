"""以本份報告的明示事實初篩，保留成立條件與原頁。"""
import re
from datetime import date


def report_facts(pages, year, profile, checks=(), summary=''):
    facts, locations = {}, {}
    intro = pages[:12]

    def find(key, pattern, value=None, source=None):
        hits = {}
        for n, text in enumerate(source if source is not None else intro, 1):
            for m in re.finditer(pattern, text, re.I):
                hits.setdefault(value or m[1], n)
        if len(hits) == 1:
            facts[key], locations[key] = next(iter(hits.items()))

    if profile.get("公司") and profile["公司"] != "待確認" and "未獨立核實" not in profile["公司"]:
        facts["公司"] = profile["公司"]
    if year and "未獨立核實" not in profile["年度"]:
        facts["報告年度"] = year
    if profile["邊界"] != "待確認" and "未獨立核實" not in profile["邊界"]:
        facts["組織邊界"] = profile["邊界"]
    # 複合表頭的第一個數字可能是掛牌日期，須對齊第二欄。
    listing = r"(上市|上櫃)(?:時間|日期)/(?:股票代碼|股票代號|證券代號)[:為]?\d{3,4}年\d{1,2}月\d{1,2}日/\s*(\d{4,6})(?!\d)"
    find("股票代碼",r"(?:股票代碼|股票代號|證券代號)[:為]?\s*(\d{4,6})(?!\d|年|[./-]\d)")
    pairs = {(m[1],m[2],n) for n,t in enumerate(intro,1) for m in re.finditer(listing,t)}
    if pairs:
        codes = {code for _,code,_ in pairs}
        if len(codes)==1 and facts.get("股票代碼",next(iter(codes))) in codes:
            facts["股票代碼"] = next(iter(codes))
            locations["股票代碼"] = min(n for _,_,n in pairs)
        else:
            facts.pop("股票代碼",None)
            locations.pop("股票代碼",None)
    find("總部",r"(?<!子)(?<!關係)(?:公司總部地址[:為]?|(?:公司總部|(?<!公司)總部位置|(?<!公司)總部地址)[:為])([^,。; ]{2,42}?)(?=成立日期|上市時間|上櫃時間|公司網址|[,。; ]|$)")
    find("所在地",r"(?<!子)(?<!子公司)(?:公司所在地|登記地|總部位置|總部地址|企業總部)[:為](?:台灣|臺灣|臺北|台北|新北|臺中|台中|高雄|桃園|臺南|台南)", "台灣")
    tw_city = (r"(?:[臺台]灣)?(?:[\u3400-\u9fff]{2,8}園區)?"
               r"(?:新竹|苗栗|彰化|南投|雲林|嘉義|基隆|宜蘭|花蓮|屏東|澎湖|金門|連江|[臺台][東北中南]|桃園|新北|高雄)[市縣]")
    if "總部" in facts and re.match(tw_city,facts["總部"]):
        facts["所在地"],locations["所在地"] = "台灣",locations["總部"]
    # 同一報導者的明示總部及上市身分，不採用廠區或聯絡地址作為總部。
    issuer = re.escape(re.sub(r"股份有限公司$","",facts.get("公司","")))
    if issuer and not facts.get("總部"):
        find("總部",rf"本報告書?主要涵蓋{issuer}在([臺台]灣總部)的營運據點")
        if facts.get("總部") and "所在地" not in facts:
            facts["所在地"],locations["所在地"] = "台灣",locations["總部"]
    # 後段公司簡介只讀報導者自述與具名欄位。營運地不能代替設立地。
    find("營運地",r"(?:主要營運據點為|揭露範圍以)[臺台]灣(?:營運據點|[。;,])","台灣",pages)
    if "營運地" not in facts:
        find("營運地",r"營運涵蓋地區[:為]?[臺台]灣","台灣")
    if "總部" not in facts:
        find("總部",rf"(?<!子公司)(?<!母公司)(?<!關係企業)總公司地址[:為]?({tw_city}[^,。;]{{0,48}}?)(?=營運涵蓋地區|公司官網|[,。;]|$)")
    if issuer and "總部" not in facts:
        find("總部",rf"(?:^|[。;]){issuer}(?:股份有限公司)?設於({tw_city}[^。;]{{0,36}})。總部(?:包含|位於|設於)")
    if issuer:
        find("母公司所在地",rf"本報告書之?邊界為{re.escape(facts['公司'])},營運區域為[臺台]灣母公司(?:、|,|。)","台灣")
        if facts.get("母公司所在地") and not facts.get("所在地"):
            facts["所在地"],locations["所在地"] = "台灣",locations["母公司所在地"]
    find("設立法域",r"本公司(?:為|係)?依(?:據)?中華民國公司法(?:組織)?設立","台灣",pages)
    if issuer:
        find("股票代碼",rf"公司簡介{re.escape(facts['公司'])}\(股票代[號碼]:(\d{{4,6}})(?!\d)",source=pages)
    if "總部" not in facts:
        find("總部",rf"本公司(?:之?總部|(?:為|係)?依中華民國公司法設立[^。;]{{0,65}}?,總部)位於({tw_city}[^,。;]{{0,45}})",source=pages)
    if facts.get("設立法域"):
        facts["所在地"],locations["所在地"] = "台灣",locations["設立法域"]
    elif re.match(tw_city,facts.get("總部","")):
        facts["所在地"],locations["所在地"] = "台灣",locations["總部"]
    find("登記地",r"本公司(?:之)?(?:法定住所|註冊地|登記地)(?:位於|為|:)([^,。;]{2,32})",source=pages)
    if "登記地" in facts:
        if re.match(tw_city+r"|[臺台]灣|中華民國",facts["登記地"]):
            facts["所在地"],locations["所在地"] = "台灣",locations["登記地"]
        else:
            facts.pop("所在地",None)
            locations.pop("所在地",None)
    find("盤查邊界",r"溫室氣體(?:排放)?盤查之?組織邊界[,為:]?(包含[^。;]{2,130}?共\d+個據點)",source=pages)
    find("產業",r"(?:產業別|所屬產業)[:為]?([\u3400-\u9fff]{1,15}?業)")
    find("規模",r"實收資本額[:為]?((?:新[臺台]幣)?[\d,.]+\s*(?:佰萬|百萬|億|萬|千|仟)?元)")
    find("上市櫃",r"(?:本公司(?:目前)?(?:為|係)|股票代碼:[臺台]灣證交所)(上市|上櫃)(?:公司|股票代號)")
    find("編製依據",r"本報告書?[^。]{0,50}依(?:照|據|循)[臺台]灣證券交易所《上市公司編製與申報永續報告書作業辦法》辦理","上市公司規章")
    if issuer and facts.get("股票代碼"):
        code = re.escape(facts["股票代碼"])
        find("上市櫃",rf"公司簡介{issuer}(?:股份有限公司)?\([臺台]灣(上市|上櫃)公司,股票代(?:碼|號):{code}\)")
    if "編製依據" not in facts:
        find("編製依據",r"本報告書?[^。]{0,25}依(?:據|循)[^。]{0,155}[臺台]灣證券交易所公告之「上市公司編製與申報永續報告書作業辦法」進行編撰","上市公司規章")
    if issuer and "上市櫃" not in facts:
        find("編製依據",r"本報告書依循[^。]{1,210}[臺台]灣證券交易所「上市公司編製與申報永續報告書作業辦法」規範進行揭露","上市公司規章")
        # 掛牌沿革需連回同一報導者，並有本期編製依據，不能僅憑法規索引推定。
        if "編製依據" in facts and not any(re.search(r"下市(?!場)|終止上市|轉上櫃|本公司.{0,8}(?:非上市|未上市|上櫃公司)",t) for t in pages):
            for n,t in enumerate(pages,1):
                alias = re.search(rf"公司簡介{issuer}(?:股份有限公司)?\(以下簡稱([\u3400-\u9fff]{{2,12}})\)",t)
                if alias and alias[1] not in ("本公司","本集團") and alias[1]+"掛牌上市" in t:
                    facts["歷史掛牌"],locations["歷史掛牌"] = "上市",n
                    facts["上市櫃"],locations["上市櫃"] = "上市",locations["編製依據"]
                    facts["推定掛牌"] = True
                    break
    if pairs and "股票代碼" in facts and "上市櫃" not in facts and len({market for market,_,_ in pairs})==1:
        facts["上市櫃"], locations["上市櫃"] = min((m,n) for m,_,n in pairs)
        facts["推定掛牌"] = True
    if "股票代碼" in facts and "編製依據" in facts and "上市櫃" not in facts:
        facts["上市櫃"] = "上市"
        locations["上市櫃"] = locations["編製依據"]
        facts["推定掛牌"] = True
    find("歷史掛牌",r"經證券櫃檯買賣中心核准成為上櫃公司","上櫃",pages)
    if issuer and facts.get("股票代碼") and "歷史掛牌" not in facts:
        find("歷史掛牌",rf"股票上市成功[^。]{{0,35}}上市公司,股票代[碼號]:?{facts['股票代碼']}(?!\d)","上市")
    find("申報索引",r"附錄\s*\d+:(上市|上櫃)公司編製與申報永續報告書作業辦法索引表",source=pages)
    if (facts.get("歷史掛牌")==facts.get("申報索引")=="上市" and "上市櫃" not in facts
            and not any(re.search(r"下市(?!場)|終止上市|本公司.{0,6}(?:上櫃公司|非上市|未上市)",t) for t in pages)):
        facts["上市櫃"],locations["上市櫃"] = "上市",locations["申報索引"]
        facts["推定掛牌"] = True
    find("氣候揭露依據",r"指標對照表依「(上市|上櫃)公司編製與申報永續報告書作業辦法」",source=pages)
    if (facts.get("歷史掛牌")==facts.get("氣候揭露依據")=="上櫃" and facts.get("股票代碼")
            and not facts.get("上市櫃") and not any(re.search("轉上市|終止上櫃|下櫃|本公司.{0,6}(?:非上櫃|未上櫃|不是上櫃|上市公司)",t) for t in pages)):
        facts["上市櫃"],locations["上市櫃"] = "上櫃",locations["氣候揭露依據"]
        facts["推定掛牌"] = True
    # 以同代號連結報導者自述和掛牌沿革，單有代號、評鑑或規章名稱均不足。
    if issuer and facts.get("股票代碼") and not facts.get("上市櫃"):
        code = re.escape(facts["股票代碼"])
        find("編製市場",rf"本報告書為{re.escape(facts['公司'])}\(股票代[碼號]:?{code}(?!\d)[^。]{{0,250}}?(?<!未)(?<!不)依循(上市|上櫃)公司編製與申報永續報告書作業辦法")
        market = facts.get("編製市場")
        if market:
            venues = {"上櫃":r"(?:證券)?櫃檯買賣中心","上市":r"(?:[臺台]灣)?證券交易所"}
            records = {(key,n) for key,venue in venues.items() for n,t in enumerate(pages,1)
                       if re.search(rf"(?:^|。|本公司)股票於{venue}掛牌交易\((?:股票)?代[號碼]:?{code}\)",t)}
            if {key for key,_ in records}=={market} and not any(
                    re.search(r"終止上[市櫃]|下櫃|下市(?!場)|轉上市|轉上櫃|本公司.{0,8}(?:未上市櫃|非上櫃|非上市)",t) for t in pages):
                facts["歷史掛牌"],locations["歷史掛牌"] = min(records)
                facts["上市櫃"],locations["上市櫃"] = market,locations["編製市場"]
                facts["推定掛牌"] = True
    # 僅採報導者的直接掛牌陳述，不採評鑑、客戶或附錄引用。
    subject = rf"(?:本公司|{re.escape(facts['公司'])})" if issuer else "本公司"
    direct = set()
    for n,t in enumerate(intro,1):
        for m in re.finditer(rf"{subject}(?:目前)?(?:是|為|係|於|在)(?:[臺台]灣)?(證券櫃檯買賣中心|證券交易所)掛牌交易",t):
            direct.add(("上櫃" if "櫃檯" in m[1] else "上市",n))
        if re.search(rf"{subject}(?:目前)?(?:是|為|係)?未上市(?:亦未上櫃|且未上櫃|櫃)",t):
            direct.add(("未上市櫃",n))
    if direct and len({market for market,_ in direct} | ({facts["上市櫃"]} if "上市櫃" in facts else set()))==1:
        facts["上市櫃"],locations["上市櫃"] = min(direct)
        facts.pop("推定掛牌",None)
    identities = re.findall(r"本公司(?:目前)?(?:為|係)(上市|上櫃)公司"," ".join(intro))
    identities.extend(market for market,_ in direct)
    if "上市櫃" in facts:
        identities.append(facts["上市櫃"])
    if len(set(identities) | {m for m,_,_ in pairs})>1 or any(re.search(r"終止上市|下市(?!場)|並非上市|並非上櫃|更正為|終止上櫃|本公司.{0,8}不(?:是|屬)",t) for t in intro) or (
            "編製依據" in facts and facts.get("上市櫃") == "上櫃"):
        facts.pop("推定掛牌",None)
        facts.pop("上市櫃",None)
        locations.pop("上市櫃",None)
    find("納管",r"本公司(?:屬於|為)公告納管事業","是")
    find("盤查年度",r"盤查年度[:為]((?:19|20)\d{2})年")
    if "盤查年度" not in facts:
        find("盤查年度",r"(20\d\d)年(?:度)?溫室氣體盤查數據排放源",source=pages)
    if "盤查年度" in facts:
        facts["盤查年度"] = int(facts["盤查年度"])
    for key, name in (("GRI","GRI"),("SASB","SASB"),("TCFD","TCFD"),("TNFD","TNFD"),
                      ("ISSB",r"IFRS\s*S1(?:及|與|、)S2")):
        find(key,rf"(?:本(?:公司|報告書?)(?:係|為|內容|撰寫)?(?:依循|依照|採用|遵循|依據|參照)[^。]{{0,90}}|(?:撰寫|編製)依據[^。]{{0,600}}?){name}(?![A-Za-z])","報告編製依據")
    find("GRI",r"本報告書為[^。]{1,120}?(?<!未)(?<!不)依循全球永續性報告書?協會(?:\([^)]{0,85}\))?發布之2021年版GRI準則","報告編製依據")
    find("GRI",r"本報告書非財務資訊內容(?:除)?依循(?:全球永續性報告協會)?\(?GRI\)?準則","報告編製依據")
    find("GRI",r"本公司之永續報告書乃?依循[^。]{0,90}GRI(?:永續性報告準則|準則| Standards)","報告編製依據")
    if facts.get("公司") and facts.get("報告年度"):
        company = re.escape(facts["公司"])
        find("GRI",rf"使用聲明{company}已?依循GRI(?:準則|標準)報導{year}年","報告編製依據",pages)
    find("TWSAE 3000",r"TWSAE\s*3000[^。]{0,80}執行有限確信","有限確信",intro)
    find("GHG Protocol",r"(?:(?:採用|依循|依據)GHG\s*Protocol|GHG\s*Protocol\)?為盤查標準)","盤查依據",pages)
    find("ISO 14064-1",r"(?:執行|導入|採用|依循(?=ISO\s*14064-1[^。]{0,26}盤查))ISO\s*14064-1","盤查依據",pages)
    find("ISO 14064-1",r"(?<!未)依據ISO[- ]?14064-1(?:進行|執行)(?:自我)?盤查","盤查依據",pages)
    for key in ("GRI","SASB","TCFD","TNFD","ISSB","GHG Protocol","ISO 14064-1"):
        if key in facts and any(re.search(r"(?:未|不|停止)(?:採用|依循|導入|使用|遵循)\s*"+re.escape(key),t,re.I) for t in pages):
            facts.pop(key)
            locations.pop(key)
    if "GHG Protocol" in facts and "盤查年度" not in facts and facts.get("報告年度"):
        n = locations["GHG Protocol"]
        if re.search(rf"{year}(?:年度?)?排放量",pages[n-1]):
            facts["盤查年度"], locations["盤查年度"] = year,n
    if "GHG Protocol" in facts:
        n = locations["GHG Protocol"]
        limited = re.search(r"(範疇[一二三123])排放量的?計算方法依循GHG\s*Protocol",pages[n-1],re.I)
        if limited:
            facts["GHG Protocol"] = limited[1]+"計算方法，整體採用待確認"
            if year and "盤查年度" not in facts and re.search(rf"溫室氣體排放量[^。]{{0,180}}(?<!\d){year}(?!\d)",pages[n-1]):
                facts["排放資料年度"],locations["排放資料年度"] = year,n
    # 發行時間、實際申報與盤查申報各自取證，不以發行月份或董事會日期補日。
    for key, prefix in (
        ("版本比對日",r"報告發布日|報告發行日期|(?<!上次)(?<!預定)發行日期"),
        ("報告申報日",r"(?:永續)?報告書申報日期?"),
        ("期間起日",r"本永續報告書為[^。]{2,32}股份有限公司揭露|報導期間自|報告期間自|本報告書之?報導期間與合併財務報表一致,為"),
        ("盤查申報日",r"盤查申報日")):
        dates = {}
        for n,t in enumerate(intro,1):
            for hit in re.finditer(rf"(?:{prefix})[:為]?(\d{{4}})年(\d{{1,2}})月(\d{{1,2}})日",t):
                if re.search(r"預定|預計|預告|上次|前期|下期|期限",t[max(0,hit.start()-10):hit.start()]):
                    continue
                try:
                    day = date(*map(int,hit.groups()))
                except ValueError:
                    continue
                dates.setdefault(day,n)
        if len(dates)==1:
            day,n = next(iter(dates.items()))
            if key=="期間起日" and year and day.year!=year:
                continue
            facts[key],locations[key] = day.isoformat(),n
    notes = [f"- {key}：{facts[key]}（PDF 第 {n} 頁" +
             ("，依報告資料初推，掛牌身分待外部查證" if key=="上市櫃" and facts.get("推定掛牌") else "")+"）"
             for key,n in locations.items()]
    if facts.get("氣候揭露依據")=="上櫃" and any("上市公司編製與申報永續報告書作業辦法" in t for t in intro):
        notes.append("- 同時引用上市與上櫃規章，請以當期掛牌紀錄核實市場及適用版本。")
    if facts.get("營運地") and not facts.get("所在地"):
        notes.append("- 營運地不代表公司登記地，法域待確認。")
    if facts.get("所在地") and not (facts.get("設立法域") or facts.get("登記地")):
        notes.append("- 所在地僅供初篩，未確認法定登記地。")
    # AI 文字只能提供回查線索，不能當作 PDF 已核實的準則或市場資格。
    if not facts.get("GRI") and any(re.search(r"(?<!未)(?<!不)依循GRI(?:20\d\d年版)?準則",re.sub(r"\s+","",str(row.get("context",""))))
                                    for row in checks if row.get("id")=="D1"):
        facts["GRI待核"] = "AI 辨識，未核實"
        notes.append("- GRI：AI 辨識，未核實。請核對編製聲明及採用版本。")
    if not facts.get("上市櫃") and re.search(r"公司治理評鑑[^。]{0,20}上櫃公司",summary):
        notes.append("- 市場別：AI 提及上櫃評鑑，尚無充分掛牌證據。")
    return facts, notes


def screening(rule, facts, pages, evaluate):
    cond = rule.condition
    year = facts.get("報告年度")
    market = cond in ("上市","上櫃")
    filing = facts.get("報告申報日")
    inputs = dict(facts,版本比對日=filing) if market else facts
    applies, reason = evaluate(rule, inputs)
    kind = {"上市":"上市規章","上櫃":"上櫃規章","納管":"法定要求"}.get(cond,"自願框架／另核法定採用")
    status = {True:"初步適用", False:"不適用", None:"資訊不足，待確認"}[applies]
    if applies:
        reason = f"依文件所載{cond}條件初篩，未核實外部資格"
        if cond=="GRI" and not facts.get("版本比對日"):
            reason = "明列編製依據，報導年度已在該版生效後；確切發布日待核"
    if cond=="GRI" and facts.get("GRI待核") and not facts.get("GRI"):
        reason = "AI 提及 GRI，尚缺可核對的編製依據"
    if market:
        listed = facts.get("上市櫃")
        if facts.get("推定掛牌") and listed!=cond:
            status, reason = "資訊不足，待確認", "編製依據指向其他市場，須核實掛牌身分"
        elif listed and listed!=cond and not facts.get("推定掛牌"):
            status, reason = "不適用", f"依文件所載{listed}身分，不屬{cond}市場"
        elif not facts.get("所在地") and facts.get("登記地"):
            status, reason = "資訊不足，待確認", "登記地未確認為台灣，境外發行人須另核掛牌資格與適用條文"
        elif listed==cond and facts.get("所在地")=="台灣" and year and applies is not False:
            if filing and rule.effective and filing<rule.effective:
                status, reason = "資訊不足，待確認", "申報早於此版本，缺少適期歷史版本"
            elif not filing or facts.get("推定掛牌"):
                status = "有條件適用"
                reason = ("掛牌待核，" if facts.get("推定掛牌") else "") + "須核對實際申報日及適期版本，不溯及套用修訂"
                if rule.id=="OTC-01":
                    reason += "，另核資本額與年報專章例外"
    if cond=="GHG Protocol" and "整體採用待確認" in facts.get(cond,"") and applies is not False:
        data_year = facts.get("排放資料年度") or facts.get("盤查年度")
        status = "有條件適用" if data_year and facts.get("組織邊界") else "資訊不足，待確認"
        reason = f"{facts[cond]}，須核對盤查期間與組織邊界"
    detail = "不適用" if status=="不適用" else "證據不足"
    if status=="有條件適用" and cond in ("上市","上櫃"):
        detail = "須先核實當期市場及條文，再對照下列要求"
    if status=="初步適用":
        detail = disclosure(rule.id, pages)
    return (f"{rule.id} {rule.standard} {rule.article}｜{kind}｜{status}：{reason}。"
            f"{detail}｜{rule.method}｜{rule.version}（生效 {rule.effective or '日期待確認'}） {rule.url}")


def disclosure(code, pages):
    # 僅就可定位的揭露要素描述涵蓋，不能從關鍵字推導合規。
    for n,t in enumerate(pages,1):
        if code=="GRI-02" and re.search(r"本報告書以[^。]{1,55}為主體編製[^。]*。其餘子公司未納入[^。]*合併財務報表",t):
            return f"永續與合併財報的涵蓋範圍不同（PDF 第 {n} 頁），應逐一對照合併名單及排除理由"
        if code=="GRI-01" and re.search(r"本公司[^。]{0,80}總部位於[^。]{1,75}主要營運據點",t):
            return f"總部及主要營運地有原文（PDF 第 {n} 頁），另核法律型態及完整營運國家清單"
        if code=="GRI-03" and re.search(r"揭露期間為20\d\d年度?\(\d+月\d+日至\d+月\d+日\)",t) and "發行頻率為每年一次" in t:
            return f"起訖與頻率揭露充分（PDF 第 {n} 頁）"
        if code=="GRI-05" and re.search(r"本報告書?[^。]{0,16}(?:未設|未提供)聯絡窗口",t):
            return f"已確認揭露缺失（文件明示未提供，PDF 第 {n} 頁）"
        if code=="GRI-07" and "有限確信" in t and re.search(r"溫室氣體[^。]{0,22}(?:尚無|未經)第三方",t):
            return f"報告有限確信，溫室氣體另列未查證（PDF 第 {n} 頁），請分別核對政策、簽署日期及確信標的"
        if code=="GRI-07" and re.search(r"本報告書?[^。]{0,100}有限確信",t):
            return f"需外部查證（PDF 第 {n} 頁，核對確信意見書範圍與排除）"
        patterns = {"GRI-01":"總部位置:","GRI-02":"範疇涵蓋[^。]{0,160}子公司",
                    "GRI-05":"永續報告書[^。]{0,40}歡迎聯繫","MAT-02":"鑑別出.{0,16}重大主題",
                    "GHG-02":"範疇.{1,16}基準年20[0-9]{2}"}
        if code in patterns and re.search(patterns[code],t):
            return f"部分揭露（PDF 第 {n} 頁，仍須逐項核對）"
    return "證據不足，需逐項核對"
