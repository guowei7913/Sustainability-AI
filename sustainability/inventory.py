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


def calculate(row):
    missing = [k for k in HEADERS[:11] if not str(row.get(k, "")).strip()]
    if missing:
        raise ValueError("缺少" + "、".join(missing))
    amount = number(row["活動數據"])
    year = str(row["年度"])
    if not re.fullmatch(r"(?:19|20)\d{2}", year):
        raise ValueError("年度無效")
    unit, scope, method = row["活動單位"], str(row["Scope"]), row["方法"]
    if row["排放係數代碼"] == "TW-ELEC-2024":
        if (row["地區"], year, scope, method, unit, row["GWP版本"]) != (
                "台灣", "2024", "2", "公用售電業", "kWh", "已含CO2e"):
            raise ValueError("外購公用售電係數之地區、年度、方法、範疇、單位或 GWP 不符")
        return amount * D(".474") / 1000, POWER, "kWh × 0.474 kgCO₂e/kWh ÷ 1000"
    if row["排放係數代碼"] == "HFC134a-AR5":
        if (scope, method) not in {("1", "直接逸散"), ("3", "價值鏈逸散")} or unit not in {"kg", "t"}:
            raise ValueError("需已知實際逸散質量及其歸屬；充填量不能直接代入")
        if row["GWP版本"] != "AR5" or int(year) < 2014:
            raise ValueError("需確認適用 AR5 評估基礎")
        mass = amount / 1000 if unit == "kg" else amount
        return mass * 1300, GWP, "HFC-134a 逸散質量（t）× AR5 GWP 1300"
    raise ValueError("無已驗證之適用係數；市場法需另取供應商或契約證據")


def audit(index):
    cells = defaultdict(dict)
    for loc, val in index.execute("SELECT location, body FROM passages"):
        m = re.fullmatch(r"盤查!([A-M])(\d+)", loc)
        if m:
            cells[int(m[2])][ord(m[1])-65] = val
    if tuple(cells[1].get(i) for i in range(len(HEADERS))) != HEADERS:
        return [], {}
    rows = [(n, {h: data.get(i, "") for i, h in enumerate(HEADERS)})
            for n, data in sorted(cells.items()) if n > 1]
    ids = Counter(r["憑證編號"] for _, r in rows)
    results, totals = [], defaultdict(Decimal)
    for n, r in rows:
        result = {"位置": f"盤查!A{n}:M{n}", "排放源": r["排放源"]}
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
            group = (r["組織邊界"], r["年度"], str(r["Scope"]), r["方法"])
            totals[group] += value
            result.update({"重算 tCO2e": str(value), "差異 tCO2e": None if delta is None else str(delta),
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
