"""將報導目的、內容線索及可用分析分開；定位採文件原文。"""
from collections import defaultdict
from dataclasses import dataclass
import re

STORY = re.compile(r"從前|很久以前|童話|寓言|故事中|神話|once upon a time|fairy tale|in (?:a|the) story|fictional tale", re.I)
SUST = r"永續報告(?:書)?|sustainability\s+report|environmental\s+progress\s+report"
GHG = r"(?:組織型?)?(?:溫室氣體|碳)盤查報告(?:書)?|(?:greenhouse gas|ghg) inventory report"
BOUND = r"組織邊界|盤查邊界|organizational boundary|operational control"
QUANTITY = r"\d[\d,.]*\s*(?:公噸|公斤|tCO|kgCO|kWh|metric ton)"
UNKNOWN = "資訊不足或無法判定"


@dataclass
class Assessment:
    primary: str
    categories: list
    modes: list
    evidence: dict
    uncertainty: str
    choices: tuple = ()


def hit(rows, pattern):
    for loc, text in rows:
        m = re.search(pattern,text,re.I)
        if m:
            return [(loc,text[max(0,m.start()-12):m.end()+30].strip())]
    return []


def inventory_table(rows):
    sheets = defaultdict(lambda: defaultdict(dict))
    for loc,text in rows:
        m = re.fullmatch(r"(.+)!([A-Z]+)(\d+)",loc)
        if m:
            sheets[m[1]][int(m[3])][m[2]]=(loc,text)
    for sheet in sheets.values():
        for n, data in sheet.items():
            quantity_cols = [col for col,(_,v) in data.items() if re.fullmatch(r"活動數據|活動量|用量|activity data|quantity",v,re.I)]
            header = " ".join(v for _,v in data.values())
            if not re.search(r"係數|排放源|emission factor|emission source",header,re.I):
                continue
            for col in quantity_cols:
                for i in range(n+1,n+6):
                    cell=sheet.get(i,{}).get(col)
                    if cell and re.fullmatch(r"\d+(?:\.\d+)?",cell[1]):
                        return [data[col],cell]
    return []


def assess(rows):
    clean = [(loc,t) for loc,t in rows if not STORY.search(t)]
    cover = clean[:3]
    evidence = {}
    title = hit(cover,SUST)
    context = hit(clean,r"報導期間|報告期間|利害關係人|GRI|目錄|fiscal year|stakeholder|table of contents") or hit(cover,r"本公司|股份有限公司")
    data = hit(clean,r"範疇[一二三123]|排放係數|直接排放|scope\s*[123]|ghg emissions")
    boundary = hit(clean,BOUND)
    ledger = inventory_table(clean)
    categories = []
    if data or ledger:
        categories.append("溫室氣體與排放資料")
    if ledger:
        evidence["同欄活動量表頭及實際數值"]=ledger
    components = []
    for i,(loc,t) in enumerate(clean):
        # 封面式獨立標題；敘述提及、目錄頁碼及普通小節不能建立第二個組件。
        first = [line.strip() for line in t.splitlines() if line.strip()][:4]
        heading = next((line for line in first if re.fullmatch(r"(?:附件\s*|附錄\s*|appendix\s+)?(?:\d{4}\s*年?\s*)?(?:"+GHG+r")",line,re.I)),None)
        if heading and hit(clean[i:i+3],BOUND) and hit(clean[i:i+3],QUANTITY):
            components.append((loc,heading))
    inventory_title=hit(cover,r"(?:^|\n)\s*(?:組織|\d{4}年?\s*)?(?:"+GHG+r")")
    if hit(cover[:1],r"(?m)^\s*(?:environmental )?data fact sheet\s*$|^環境數據表$") and data:
        label="環境與排放揭露資料表"
        evidence["資料表標題"]=hit(cover[:1],r"(?m)^\s*(?:environmental )?data fact sheet\s*$|^環境數據表$")
    elif title and context:
        label="混合型文件" if components and components[0][0]!=title[0][0] else "永續報告書"
        evidence["報告標題與報導脈絡"]=title+context
        if label=="混合型文件":
            evidence["另具標題、邊界與量化內容的盤查組件"]=components[:2]
    elif ledger:
        label="碳盤查清冊"
    elif inventory_title and boundary and hit(clean,QUANTITY):
        label="組織型溫室氣體盤查報告"
        evidence["盤查目的與邊界"]=inventory_title+boundary
    else:
        fiction=len(clean)<len(rows)
        label="不相關文件" if fiction else UNKNOWN
        choices=("永續報告書",) if title and not fiction and hit(clean,r"GRI|報導範圍|reporting framework") else ()
        return Assessment(label,categories,[],{"候選標題":title} if title else {},
                          "缺少可獨立識別的報導目的或資料結構。",choices)
    if data:
        evidence["次要內容線索（不決定主類型）"]=data
    modes=["原文查找","規範初審"]
    if data or ledger:
        modes.append("碳揭露核對")
    if ledger:
        modes.append("原始清冊驗算（須符合範本）")
    return Assessment(label,categories,modes,evidence,"依可讀內容初篩；圖表及未擷取頁面仍需人工核對。",(label,))


def screen(rows):
    result = assess(rows)
    return result.primary,result.evidence
