"""活動量重算：先核對係數條件，再分邊界、期間及方法小計。"""
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import re

D = Decimal
POWER = "https://www.moeaea.gov.tw/ecw/populace/content/wHandMenuFile.ashx?file_id=16728"
GWP = "https://www.epa.gov/energy/greenhouse-gas-equivalencies-calculator-revision-history"
HEADERS = ("憑證編號", "排放源", "組織邊界", "地區", "年度", "Scope", "方法", "排放係數代碼",
           "活動數據", "活動單位", "GWP版本", "原報值", "原報單位")


def number(value):
    try:
        n = D(str(value))
    except InvalidOperation:
        raise ValueError("數值無效") from None
    if not n.is_finite() or n < 0 or n > D("1e15") or n.as_tuple().exponent < -15:
        raise ValueError("數值異常或精度超限")
    return n


EPA = "https://www.epa.gov/system/files/documents/2024-02/ghg-emission-factors-hub-2024.pdf"
# EPA 2024 表 1：分別為 kg CO2、g CH4、g N2O／單位。
FUELS = {"US-DIESEL2": ("galUS", "10.21", ".41", ".08"),
         "US-GASOLINE": ("galUS", "8.78", ".38", ".08"),
         "US-NATGAS": ("scf", ".05444", ".00103", ".00010")}
CUSTOM = ("係數值", "係數分母", "係數地區", "係數年度", "係數來源", "係數方法", "係數範疇", "係數GWP基準")


def fuel_gases(row):
    base, co2, ch4, n2o = FUELS[row["排放係數代碼"]]
    if (row["地區"], str(row["年度"]), str(row["Scope"]), row["方法"], row["GWP版本"]) != (
            "美國", "2024", "1", "固定燃燒", "AR5"):
        raise ValueError("此版 EPA 係數僅供美國 2024 固定燃燒、Scope 1、AR5 案例")
    qty = number(row["活動數據"])
    if row["活動單位"] == "L" and base == "galUS":
        qty /= D("3.785411784")
    elif row["活動單位"] != base:
        raise ValueError("燃料活動單位須與表列單位相容")
    return {"CO2 kg": qty*D(co2), "CH4 kg": qty*D(ch4)/1000, "N2O kg": qty*D(n2o)/1000}


def calculate(row):
    missing = [k for k in HEADERS[:11] if not str(row.get(k, "")).strip()]
    if missing:
        raise ValueError("缺少" + "、".join(missing))
    amount = number(row["活動數據"])
    year = str(row["年度"])
    if not re.fullmatch(r"(?:19|20)\d{2}", year):
        raise ValueError("年度無效")
    unit, scope, method = row["活動單位"], str(row["Scope"]), row["方法"]
    code = row["排放係數代碼"]
    if code in FUELS:
        gas = fuel_gases(row)
        total = gas["CO2 kg"] + 28*gas["CH4 kg"] + 265*gas["N2O kg"]
        return total/1000, EPA, "(kg CO₂ + 28 × kg CH₄ + 265 × kg N₂O) ÷ 1000"
    if code == "CUSTOM-CO2e":
        if not all(str(row.get(k,"")).strip() for k in CUSTOM):
            raise ValueError("自訂係數缺少來源、適用條件或數值")
        if (unit, row["地區"], year, method, scope) != tuple(str(row[k]) for k in CUSTOM[1:4]+CUSTOM[5:7]):
            raise ValueError("自訂係數適用條件與活動資料不符")
        if row["GWP版本"] not in ("AR4","AR5","AR6") or row["GWP版本"] != row["係數GWP基準"] or scope not in ("1","2","3"):
            raise ValueError("自訂 kgCO2e 係數須註明與盤查一致的 GWP 基準及有效範疇")
        factor = number(row["係數值"])
        return amount*factor/1000, row["係數來源"], f"使用者未驗證係數：活動量 × {factor} kgCO₂e／{unit} ÷ 1000"
    if code == "TW-ELEC-2024":
        if unit == "MWh":
            amount *= 1000
            unit = "kWh"
        if (row["地區"], year, scope, method, unit, row["GWP版本"]) != (
                "台灣", "2024", "2", "公用售電業", "kWh", "已含CO2e"):
            raise ValueError("外購公用售電係數之地區、年度、方法、範疇、單位或 GWP 不符")
        return amount * D(".474") / 1000, POWER, "活動量換為 kWh（1 MWh = 1000 kWh）× 0.474 ÷ 1000"
    if code in ("HFC134a-AR5", "R32-AR5", "R410A-AR5"):
        if (scope, method) not in {("1", "直接逸散"), ("3", "價值鏈逸散")} or unit not in {"kg", "t"}:
            raise ValueError("需已知實際逸散質量及其歸屬；充填量不能直接代入")
        if row["GWP版本"] != "AR5" or int(year) < 2014:
            raise ValueError("需確認適用 AR5 評估基礎")
        mass = amount / 1000 if unit == "kg" else amount
        gwp = {"HFC134a-AR5":1300, "R32-AR5":677, "R410A-AR5":1924}[code]
        return mass * gwp, EPA, f"{code} 逸散質量（t）× {gwp}"
    raise ValueError("無已驗證之適用係數；市場法需另取供應商或契約證據")


def audit(index):
    cells = defaultdict(dict)
    for loc, val in index.execute("SELECT location, body FROM passages"):
        m = re.fullmatch(r"盤查!([A-U])(\d+)", loc)
        if m:
            cells[int(m[2])][ord(m[1])-65] = val
    if tuple(cells[1].get(i) for i in range(len(HEADERS))) != HEADERS:
        return [], {}
    headers = HEADERS + CUSTOM if tuple(cells[1].get(i) for i in range(13,21)) == CUSTOM else HEADERS
    rows = [(n, {h: data.get(i, "") for i, h in enumerate(headers)})
            for n, data in sorted(cells.items()) if n > 1]
    ids = Counter(r["憑證編號"] for _, r in rows)
    results, totals = [], defaultdict(Decimal)
    for n, r in rows:
        result = {**r, "位置": f"盤查!A{n}:{chr(64+len(headers))}{n}"}
        try:
            if r["憑證編號"] and ids[r["憑證編號"]] > 1:
                raise ValueError("重複憑證編號，該組全部排除")
            value, source, formula = calculate(r)
            delta = None
            if r["原報值"]:
                if r["原報單位"] not in ("kgCO2e", "tCO2e"):
                    raise ValueError("原報值單位無效")
                reported = number(r["原報值"]) / (1000 if r["原報單位"] == "kgCO2e" else 1)
                delta = value - reported
            group = (r["組織邊界"], r["年度"], str(r["Scope"]), r["方法"], r["地區"], r["GWP版本"], r["排放係數代碼"], source)
            if r["排放係數代碼"] == "CUSTOM-CO2e":
                group += ("自訂未驗證", r["係數分母"], str(number(r["係數值"]).normalize()))
            if r["排放係數代碼"] in FUELS:
                result.update({k:str(v) for k,v in fuel_gases(r).items()})
            totals[group] += value
            result.update({"係數驗證": "使用者提供，未驗證" if r["排放係數代碼"]=="CUSTOM-CO2e" else "官方來源版本", "重算 tCO2e": str(value), "差異 tCO2e": None if delta is None else str(delta),
                           "算式": formula, "活動量": r["活動數據"], "單位": r["活動單位"], "來源": source,
                           "狀態": "缺原報值" if delta is None else ("有差異" if abs(delta)>D(".0005") else "一致")})
        except ValueError as exc:
            result["狀態"] = str(exc)
        results.append(result)
    return results, {" / ".join(k): str(v) for k,v in totals.items()}


def disclosed_subtotals(index):
    """核對表頭與逐列欄數完整的年度排放表。只加總揭露值。"""
    from .search import search

    results = []
    for loc, body in search(index, "market-based"):
        lines = [s.strip() for s in body.splitlines() if s.strip()]
        for i, header in enumerate(lines):
            if not re.fullmatch(r"FY\d{2}(?:\s+FY\d{2})+", header) or i == 0:
                continue
            if "mtco2e" not in lines[i-1].lower():
                continue
            values = {}
            for line in lines[i+1:i+8]:
                m = re.fullmatch(r"(Scope 1|Market-based|Location-based|Subtotal emissions \(Scope 1 \+ 2 market-based\))\s+([0-9, ]+)", line, re.I)
                if m and len(m[2].split()) == len(header.split()):
                    values[m[1].lower()] = [int(x.replace(",", "")) for x in m[2].split()]
            total = values.get("subtotal emissions (scope 1 + 2 market-based)")
            if total and "scope 1" in values and "market-based" in values:
                for j, year in enumerate(header.split()):
                    value = values["scope 1"][j] + values["market-based"][j]
                    results.append({"位置": loc, "年度": year, "Scope 1": values["scope 1"][j],
                        "Scope 2 市場法": values["market-based"][j], "揭露小計": total[j],
                        "加總 tCO2e": value, "差異": value-total[j]})
    return results
