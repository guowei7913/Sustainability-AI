"""文件品質量表。分數依可回查的準則證據計算，未知永遠保留空值。"""
import re
from decimal import Decimal, ROUND_HALF_UP

REPORT = (
    ("揭露完整性", "報導期間與範圍", "重大主題及其影響", r"期間|邊界|重大|material|reporting period|boundary"),
    ("環境與碳管理", "量化環境績效及單位", "環境管理措施與結果", r"排放|環境|能源|carbon|emission|energy"),
    ("社會責任", "受影響對象與具體措施", "社會績效的可核對結果", r"員工|職安|人權|社區|employee|safety|human rights|community"),
    ("公司治理", "監督與問責的角色", "治理程序及其執行情形", r"董事|治理|風險|board|governance|risk"),
    ("目標與改善", "具期限及基準的目標", "達成進度及後續措施", r"目標|基準|改善|target|baseline|progress"),
)
INVENTORY = (
    ("組織與報導邊界","組織合併與邊界","盤查期間及涵蓋據點",r"邊界|據點|年度|boundary|facilit|period"),
    ("排放源涵蓋","排放源清單與分類","範疇與排除理由",r"排放源|範疇|排除|scope|source|exclusion"),
    ("活動數據與係數","活動量及其單位","係數來源、年度及適用性",r"活動|係數|單位|activity|factor|unit"),
    ("計算準確與一致性","計算方法與換算基礎","明細與小計可核對",r"計算|小計|加總|GWP|total|calculat|reconcil"),
    ("紀錄與透明度","原始紀錄與追溯位置","查驗或品質管理說明",r"憑證|查驗|品質|來源|record|verif|quality|source"),
)


def rubric_for(kind):
    if kind in ("永續報告書", "混合型文件"):
        return REPORT + INVENTORY if kind == "混合型文件" else REPORT
    if kind in ("碳盤查清冊","組織型溫室氣體盤查報告","環境與排放揭露資料表"):
        return INVENTORY
    return ()


def collect(rows, rubric):
    refs, candidates = {}, {}
    headers = {}
    cells = {}
    for loc, text in rows:
        m = re.fullmatch(r"(.+)!([A-Z]+)([0-9]+)",loc)
        if m:
            cells.setdefault((m[1],int(m[3])), []).append((m[2],loc,text))
    table_rows = []
    for (sheet, row), group in cells.items():
        if re.search("說明|指引|instructions",sheet,re.I):
            continue
        if sheet not in headers:
            headers[sheet] = {col:text for col,_,text in group}
            continue
        cells_text = "；".join(f"{headers[sheet].get(col,col)}（{loc}）{text}" for col,loc,text in group)
        table_rows.append((group[0][1]+" 至 "+group[-1][1],cells_text))
    if cells:
        rows = table_rows
    for category, _, _, pattern in rubric:
        hits = []
        for loc, text in rows:
            match = re.search(pattern,text,re.I)
            if match:
                part = text[max(0,match.start()-100):match.end()+300]
                if not re.search(r"[\w.+-]+@[\w.-]+|09\d{8}",part):
                    hits.append((loc,part))
        # 每個主題從前、中、後段抽樣，保留逐字原文與所在位置。
        chosen = [hits[round(i*(len(hits)-1)/max(1,min(5,len(hits))-1))] for i in range(min(5,len(hits)))]
        ids = []
        for ref in chosen:
            if ref not in refs:
                refs[ref] = f"E{len(refs)+1}"
            ids.append(refs[ref])
        candidates[category] = ids
    return {key:{"location":loc,"text":text} for (loc,text),key in refs.items()}, candidates


def calculate(rubric, assessments, refs, candidates, *, incomplete=False):
    scores, details = {}, {}
    for category, first, second, _ in rubric:
        values = []
        for criterion in (first,second):
            matches = [a for a in assessments if isinstance(a,dict) and a.get("criterion")==criterion]
            if len(matches)!=1:
                continue
            a=matches[0]
            key, grade, quote = a.get("evidence_id"),a.get("grade"),a.get("quote")
            if (type(grade) is not int or grade not in (0,1,2) or not isinstance(key,str)
                    or key not in candidates[category] or key not in refs or not isinstance(quote,str)
                    or not quote.strip() or quote not in refs[key]["text"] or not isinstance(a.get("reason"),str)
                    or not a["reason"].strip() or a.get("basis") != ("明示缺失" if grade==0 else "明示揭露")):
                continue
            values.append(grade)
            details[criterion] = (grade,refs[key]["location"],quote,a["reason"])
        scores[category] = sum(values)*25 if len(values)==2 else None
    total = None
    if scores and all(v is not None for v in scores.values()) and not incomplete:
        total = int((Decimal(sum(scores.values()))/len(scores)).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
    full = [v for v in scores.values() if v is not None]
    provisional = None
    if not incomplete and full and len(full)<len(scores) and len(full)*5>=len(scores)*4:
        provisional = int((Decimal(sum(full))/len(full)).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
    return {"total":total,"provisional":provisional,"categories":scores,"details":details,"covered":len(details),"expected":len(rubric)*2}
