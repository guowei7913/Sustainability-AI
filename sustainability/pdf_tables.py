"""利用原始 PDF 字元座標核對表頭與數值，不把跨列拼接當作逐字引文。"""
import re
from decimal import Decimal
from .pdf_metrics import NUMBER, number, quantity


class ReportPages(list):
    def __init__(self):
        super().__init__()
        self.revenue = []
        self.emissions = []


def _positions(layer, word):
    search = layer.search(word)
    if not search:
        return
    try:
        for _ in range(32):
            hit = search.get_next()
            if not hit:
                break
            start, length = hit
            left, bottom, _, top = layer.get_charbox(start)
            right = layer.get_charbox(start+length-1)[2]
            yield (left+right)/2, (top+bottom)/2
    finally:
        search.close()


def read_rows(layer, text, pages):
    """只接受直立、水平且欄位對應唯一的年表。查無座標時仍保留全文。"""
    revenue = "營業收入" in text and "社會投資" in text
    scopes = "母公司" in text and "子公司" in text and "範疇一" in text and "範疇二" in text
    if not revenue and not scopes:
        return
    n = len(pages)+1
    years = [(y,x,h) for y in sorted(set(re.findall(r"\b20\d\d\b",text)))[:12]
             for x,h in _positions(layer,y)]
    if revenue:
        units = [(u,x,h) for u in ("佰萬元","百萬元","仟元","千元") for x,h in _positions(layer,u)]
        for x,h in _positions(layer,"營業收入"):
            for year,cx,cy in years:
                if not (8<cy-h<40 and 20<cx-x<300):
                    continue
                cell = layer.get_text_bounded(cx-40,h-3,cx+40,h+3).strip()
                scale = {u for u,ux,uy in units if 0<uy-cy<50 and abs(ux-cx)<125}
                if re.fullmatch(NUMBER,cell) and len(scale)==1:
                    pages.revenue.append((int(year),n,cell,scale.pop()))
    if not scopes:
        return
    parents = list(_positions(layer,"母公司"))
    children = list(_positions(layer,"子公司"))
    totals = list(_positions(layer,"總排放量"))
    for year,x,h in years:
        pairs = [(a,b,y) for a,y in parents for b,z in children
                 if abs(y-z)<3 and 8<h-y<35 and a<x<b and 30<b-a<120 and abs((a+b)/2-x)<10]
        if len(pairs)!=1:
            continue
        left,right,header = pairs[0]
        for scope in ("範疇一","範疇二","範疇三"):
            for sx,sy in _positions(layer,scope):
                if not (sx<left and 8<header-sy<130):
                    continue
                # 合併儲存格下另有密集度列時，取總排放量的中心高度。
                heights = [ty for tx,ty in totals if sx<tx<left and abs(ty-sy)<14]
                if len(heights)>1:
                    continue
                y = heights[0] if heights else sy
                label = layer.get_text_bounded(sx-18,y-4,sx+130,y+4)
                if not re.search(r"CO[₂2]e",label,re.I) or re.search(r"kg|公斤",label,re.I):
                    continue
                width = (right-left)/2
                cells = [layer.get_text_bounded(cx-width,y-3,cx+width,y+3).strip() for cx in (left,right)]
                if all(re.fullmatch(NUMBER,c) for c in cells):
                    pages.emissions.append((int(year),n,scope,*cells))


def parent_emissions(pages, year):
    """兩列須在同頁同年同一母公司欄，跨頁數值也必須一致。"""
    by_scope = {}
    for y, page, scope, parent, _ in getattr(pages, "emissions", []):
        if y == year:
            by_scope.setdefault(scope, {}).setdefault(number(parent), set()).add(page)
    first, second = (by_scope.get(scope, {}) for scope in ("範疇一", "範疇二"))
    if len(first) != 1 or len(second) != 1:
        return ""
    a, b = next(iter(first)), next(iter(second))
    common = first[a] & second[b]
    if not common:
        return ""
    sources = "、".join(map(str, sorted(common)))
    note = (f"{year} 年母公司範疇一 {a:,f}、範疇二 {b:,f}，合計 {a+b:,f} tCO2e"
            f"（PDF 第 {sources} 頁，未加計子公司）。")
    third = by_scope.get("範疇三", {})
    if len(third) == 1:
        c = next(iter(third))
        note += f"母公司範疇三 {c:,f} tCO2e（PDF 第 {min(third[c])} 頁）。"
    return note


def table_findings(pages, index, year):
    notes, conflicts = [], {}
    if not year:
        return notes,conflicts
    revenues = [(n,value,unit) for y,n,value,unit in getattr(pages,"revenue",[]) if y==year]
    if len(revenues)==1:
        n,value,unit = revenues[0]
        denominator = quantity(value,unit)[1]
        for i,text in enumerate(index,1):
            match = re.search(rf"{year}社會(?:公益)?投資總計[^。]{{0,50}}?({NUMBER})(千元|仟元|佰萬元|百萬元|億元|萬元|元)[佔占]營業收入百分比({NUMBER})%",text)
            if not match or not denominator:
                continue
            amount = quantity(match[1],match[2])[1]
            ratio = amount*100/denominator
            if abs(ratio-number(match[3])) > Decimal("0.5") * Decimal(1).scaleb(number(match[3]).as_tuple().exponent):
                notes.append(f"分母待核實｜{year} 社會投資（PDF 第 {i} 頁）{match[1]} {match[2]}，原圖列 {match[3]}%。"
                             f"若以第 {n} 頁營業收入 {value} {unit} 試算，約 {ratio:.3f}%。未確認兩表涵蓋實體與分母一致，"
                             "保留原值，請財務與公益專案單位核對計算底稿、分母及合併範圍，重算至原表精度。")
    for scope in ("範疇一","範疇二","範疇三"):
        rows = [(n,a,b) for y,n,s,a,b in getattr(pages,"emissions",[]) if y==year and scope==s]
        if len(rows)!=2 or rows[0][0]==rows[1][0]:
            continue
        (n,a,b),(m,c,d) = rows
        if number(a)==number(c) and number(b)!=number(d):
            delta = abs(number(b)-number(d))
            scale = min(number(b),number(d))
            note = (f"{year} {scope}子公司欄：PDF 第 {n} 頁 {b}、第 {m} 頁 {d} tCO2e，"
                    f"相差 {delta} tCO2e。請碳管理單位核對兩表子公司名單、排放方法及查驗底稿，"
                    "確認同口徑後再逐位比對，不逕認缺失。")
            if delta < Decimal("0.01") and delta*1000000 < scale:
                notes.append("微小數差待核｜"+note+"差額低於 0.01 tCO2e 且小於較小值的百萬分之一，"
                             "僅作評分分流，不免除申報精度、門檻與查驗要求。")
            else:
                conflicts["E1"] = "\n".join(filter(None,[conflicts.get("E1"),"原表差異待查｜"+note]))
    return notes,conflicts
