"""離線情境；只保留自製句子與公開數值，不需要企業文件或憑證。"""
from collections import Counter
import pytest

from sustainability.pdf_checks import normalize
from sustainability.pdf_evidence import resolve
from sustainability.pdf_metrics import inconsistencies, performance, quantity, verify_totals
from sustainability.pdf_quality import missing_facets
from sustainability.pdf_wrapper import verify_assessment, markdown


INTRO = """關於報告書
歡迎閱讀範例股份有限公司（股票代碼：9999）永續報告書。
報告期間與範疇
本報告書資訊揭露期間為 2025 年度（1 月 1 日至 12 月 31 日），範疇涵蓋個體財報 100% 營運據點及 5 家重要子公司，
占合併營收 97.36%，以臺灣為主，例外另註明。
撰寫依據
GRI 準則、SASB、TCFD、TNFD。
本報告書係依照臺灣證券交易所《上市公司編製與申報永續報告書作業辦法》辦理。
本報告發行頻率為每年一次。"""
COMPANY = "產業別：電信服務業\n總部位置：臺北\n成立日期：1999 年\n實收資本額：77,574 佰萬元"


def assess(pages, checks=(), summary=""):
    return verify_assessment(dict(type="永續報告書",checks=list(checks),summary=summary),pages,{},require_ids=True)


def test_disclosure_facts_and_rule_dates():
    data = assess([INTRO,COMPANY]+[""]*12+["採用 GHG Protocol。執行 ISO 14064-1 碳盤查。2025 排放量"])
    facts = data["facts"]
    assert facts["所在地"]=="台灣" and facts["規模"]=="77,574佰萬元"
    assert facts["產業"]=="電信服務業" and facts["股票代碼"]=="9999"
    assert facts["報告年度"]==facts["盤查年度"]==2025
    assert {"GRI","SASB","TNFD","TCFD","ISO 14064-1","GHG Protocol"} <= facts.keys()
    assert "97.36%" in facts["組織邊界"] and "例外" in data["profile"]["邊界"]
    rules = {s.split()[0]:s for s in data["screening"]}
    assert len(rules)==37 and all("https://" in line for line in rules.values())
    assert "有條件適用" in rules["TW-02"] and "2026" in rules["TW-02"]
    assert "資訊不足" in rules["ENV-01"] and "資訊不足" in rules["S2-01"]
    assert "初步適用" in rules["GHG-01"] and "揭露充分" in rules["GRI-03"]
    assert "版本比對日" not in facts
    assert "初步適用" not in assess([INTRO.replace("2025","2021")])["screening"][16]


def test_d1_and_unique_spread_or_ambiguous():
    quote = "本報告涵蓋國內外全部營運據點及合併子公司，另排除投資事業。"
    source = ["封面",quote + "\n8 目錄 企業資訊 附錄 9" + "\n表格欄位" * 12]
    row = dict(id="D1",page=2,quote=quote)
    assert "另排除" in assess(source,[row])["profile"]["邊界"]
    for raw in ("8–9", "A-17", 92):
        fixed, (desc, _, ok) = resolve(dict(row,page=raw),source,Counter(),list(map(normalize,source)))
        assert ok and fixed["page"]==2 and str(raw) in desc and "印刷頁 8、9" in desc
    repeated = source+[quote]
    assert not resolve(dict(row,page=8), repeated,Counter(),list(map(normalize,repeated)))[1][2]


def test_unique_table_hint_does_not_confirm():
    quote = "能源管理方案 6,079.3 及 28,815.9"
    source = ["封面","能源管理方案\n輔助欄位\n6,079.3\n其他列\n28,815.9"]
    _,(desc,_,ok) = resolve(dict(page=1,quote=quote),source,Counter(),list(map(normalize,source)))
    assert not ok and "局部支持" in desc and "PDF 第 2 頁" in desc


def test_converted_units_and_cross_section_conflict():
    for value,unit in zip(["100000000","100000","100000","10000","100","100","1"],
                          ["元","千元","仟元","萬元","百萬元","佰萬元","億元"]):
        assert quantity(value,unit)==("元",100000000)
    assert quantity("1","GWh")==quantity("1000","MWh")==quantity("1000000","kWh")==quantity("3600","GJ")
    assert quantity("1","tCO2e")==quantity("1000","kgCO2e")
    assert quantity("1","m3")==quantity("1000","公升")
    assert quantity("1","%")!=quantity("1","百分點")
    original = "2025 年綠色採購金額達新臺幣 24,708 佰萬元。"
    row = dict(id="E2",page=2,quote="已完成設備汰換，節電 36 MWh",status="充分",
               reason="實績有量化",consistency="一致",basis="綠色採購 24,708 仟元")
    data = assess([INTRO,row["quote"],original],[row],original)
    assert "1,000 倍" in data["summary"] and "PDF 第 3 頁" in data["conflicts"][0]
    assert not data["covered"] and not data["sufficient_weight"]
    row["quote"] = "IDC PUE 實績 1.75"
    conflicted = assess([INTRO,row["quote"],original],[row],original)
    assert "部分支持量化實績" in markdown(conflicted) and not conflicted["covered"]
    assert all(p in markdown(data) for p in data["priorities"])
    assert not inconsistencies(original,[dict(row,basis="綠色採購 24,708,000 千元")],[],2025)


@pytest.mark.parametrize("other",["2024 年母公司範疇一排放量","2025 年合併範疇一排放量",
                                  "2025 年母公司範疇二排放量","2025 年母公司範疇三排放量",
                                  "2025 年母公司範疇一預估排放量","2025 年母公司範疇一目標排放量",
                                  "2025 年母公司範疇一基期排放量"])
def test_incompatible_metrics(other):
    assert not inconsistencies("2025 年母公司範疇一排放量 5 tCO2e",
                               [dict(id="E1",basis=other+" 6 tCO2e")],[],2025)


def test_performance_and_partial_evidence():
    q = "IDC PUE 由 2020 年基準年 1.67 降低，2025 年已優化至 1.587"
    assert missing_facets("E2",[q],"")==["執行措施"]
    assert "量化實績" in missing_facets("E2",["預估 PUE 降至 1.587"],"")
    page = """範疇一 + 二排放減少幅度 機房再生能源占比
2025 成果 2030 目標
減少24.49% 減少50%
2025 成果 2030 目標
39.1% 100%
女性主管占比
2025 成果 2030 目標
19.72% 22%
薪酬連動
2025 成果
30%
2030 目標
30%
綠電占比
2025 成果 2025 目標
75% 75%
2025 年綠色採購占總採購金額之 49.82%，接近原訂 50% 目標。"""
    results = performance([page,q],2025)
    for gap in ("25.51","60.9","2.28","0"):
        assert any("未到期" in s and f"差距 {gap} 個百分點" in s for s in results)
    assert any("當年未達標" in s and "0.18 個百分點" in s for s in results)
    assert any("當年達標" in s for s in results)
    assert any("0.083" in s and "4.97%" in s for s in results)
    assert performance([page],None)==[]


def test_recalculate_totals():
    claim = "2025年範疇一及範疇二溫室氣體排放量合計為75 tCO2e（母公司範疇一為15 tCO2e，範疇二為60 tCO2e）"
    page = "2025母公司範疇一及範疇二基準年為2020年,排放量100 tCO2e 15 60 75"
    assert "25.00%" in verify_totals(claim,[page],2025)[0]
    assert not verify_totals(claim,[page.replace("母公司","子公司")],2025)
    assert "矛盾" in verify_totals(claim.replace("75","80"),[page.replace("75","80")],2025)[0]


@pytest.mark.parametrize("intro,year,scope",[
    ("公司全名：示例材料股份有限公司 股票代碼：臺灣證交所上市股票代號 1234\n"
     "本報告書揭露2025年1月1日至2025年12月31日績效。本報告書依合併報表原則設定組織邊界，"
     "涵蓋主要子公司及其他國家或區域。",2025,"其他國家或區域"),
    ("報告書邊界與範疇 本報告書主要報導期間為2025年1月1日至2025年12月31日。"
     "本報告書中以集團角度作為揭露邊界，以海外廠區為主。",2025,"海外廠區"),
    ("報告書範疇 本報告書資訊揭露區間為2024年度（1月1日至12月31日），揭露範疇僅限總部營運據點。",2024,"總部營運據點"),
])
def test_period_variants(intro,year,scope):
    data = assess([intro])
    assert data["facts"]["報告年度"]==year
    assert scope in data["facts"]["組織邊界"]


def test_exclusion_and_negative_adoption():
    data = assess([INTRO+"本公司並非上市公司。未採用 GHG Protocol。",COMPANY])
    assert "上市櫃" not in data["facts"] and "GHG Protocol" not in data["facts"]
    assert "資訊不足" in data["screening"][0]
    other = assess(["本公司為上櫃公司。公司所在地：台灣。"])
    assert "不適用" in other["screening"][0]


def test_negative_impacts_and_performance_limits():
    results = performance(["2025 年無任何裁罰或其他行政處分對財務造成重大影響之事件。\n"
                           "員工離職比率\n2025 成果 2025 目標\n1% 3%"],2025)
    assert len(results)==1 and "不能據此推論完全無裁罰" in results[0]


def test_partial_disclosure_and_irrelevant_quote():
    row = dict(id="E2",status="部分",page=1,reason="有實績但未說明具體措施",advice="核對電費明細")
    valid = "機房 PUE 實測 1.45"
    partial = assess([valid],[dict(row,quote=valid)])
    assert partial["earned"]==7.5 and partial["covered"]==15
    assert not partial["sufficient_weight"] and "部分支持量化實績" in markdown(partial)
    unrelated = "本公司重視永續發展"
    assert not assess([unrelated],[dict(row,quote=unrelated)])["covered"]
