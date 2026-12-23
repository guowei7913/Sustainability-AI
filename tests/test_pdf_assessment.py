import pytest

from sustainability.pdf_checks import CRITERIA, citation
from sustainability.pdf_wrapper import verify_assessment, markdown, render


def assess(rows, pages, **fields):
    return verify_assessment(dict(type="永續報告書",checks=rows,**fields), pages, {}, require_ids=True)


def check(code, quote, **changes):
    row = dict(id=code, criterion=CRITERIA[code], status="充分", reason="當期揭露具體排放實績與單位",
               basis="範疇一實際排放量與噸數", consistency="與第 1 頁直接排放明細一致",
               page=1,quote=quote)
    return {**row, **changes}


@pytest.mark.parametrize("summary,name,year,boundary",[
    ("本報告書為Example (ESG) Holding Limited發行之2025年永續報告書，報導範圍涵蓋台灣及中國主要生產基地與辦公據點。",
     "Example (ESG) Holding Limited","2025","台灣及中國主要生產基地與辦公據點"),
    ("Green Tech’s 2024 Sustainability Report. Reporting boundary: Taiwan and Japan. Published in 2025.",
     "Green Tech","2024","Taiwan and Japan"),
    ("長興材料於2025年永續報告書中揭露了績效。","長興材料","2025","待確認"),
])
def test_single_metadata_source(summary,name,year,boundary):
    data = {}
    report = render(dict(type="永續報告書",summary=summary),[""],{},dashboard=data)
    assert report == markdown(data)
    for label, value in zip(("公司","年度","邊界"),(name,year,boundary)):
        display = data["profile"][label]
        assert display.startswith(value) and f"{label}：{display}" in report
        if value != "待確認":
            assert "未獨立核實" in display


def test_english_aliases_and_disagreement():
    data = assess([],[""],profile={"company_name":"Example","reporting_year":2023,
                                  "reporting_boundary":"Parent only"},summary="Reporting year: 2024.")
    assert data["profile"]["年度"] == "待確認"
    assert "Parent only" in markdown(data)


def test_identifier_validation_and_unscored_extras():
    quote = "範疇一直接排放 195 公噸二氧化碳當量"
    row = check("E1",quote)
    data = assess([row], [quote])
    assert len(data["findings"]) == len(CRITERIA) == 12
    assert data["earned"] == data["matched"] == 15 and data["score"] is None
    assert data["findings"]["Q2"]["issue"] == "缺漏"
    for rows in ([row,row],[dict(row,criterion="方法與數據來源")],
                 [dict(row,category="公司治理")],[dict(row,id="BAD")],
                 [{k:v for k,v in row.items() if k!="id"}]):
        result = assess(rows,[quote])
        assert result["covered"] == 0 and result["extra"] and quote in markdown(result)


def test_all_twelve_mapped_out_of_order_and_consistent():
    evidence = [
        "2024 年涵蓋母公司與所有子公司", "廢水風險由環安部按月追蹤",
        "範疇一實際排放 35 tCO2e", "汰換設備後實際節省 50 MWh",
        "全體員工完成安全訓練", "訓練平均由 10 小時升至 12 小時",
        "董事會監督永續風險", "董事會每季追蹤改善進度並留存紀錄",
        "2024 年為 35 噸，2030 年目標為 25 噸", "已完成兩項改善並調整落後專案",
        "採電表紀錄與逐月加總方法", "各年邊界固定，確信涵蓋全體用電量",
    ]
    rows = [check(code, quote, reason=quote, basis=quote, consistency="與年度附表一致")
            for code,quote in zip(CRITERIA,evidence,strict=True)]
    data = assess(rows[::-1],["\n".join(evidence)])
    assert data["score"] == data["matched"] == 100
    report = markdown(data)
    for code, finding in data["findings"].items():
        assert f"{code} {finding['criterion']}" in report and finding["citation"] in report


def test_assurance_scope_and_invalid_claim():
    quote = "溫室氣體盤查已通過 ISO 14064 查證"
    data = assess([check("Q2",quote,reason="整份報告書通過查驗")],[quote])
    assert data["covered"] == 0 and "盤查查驗不能證明" in markdown(data)


def test_quote_normalization_preserves_numeric_boundaries():
    original = ["範疇一 │ １２３\n tCO₂e\nScope 2 | 10 | 20\n總量 1,946 公噸"]
    assert "逐字相符" in citation(dict(page=1,quote="總量 1,946 公噸"),original)[0]
    assert "正規化相符" in citation(dict(page=1,quote="範疇一 123 tCO2e"),original)[0]
    for quote in ("Scope 2 1020","946 公噸","圖表摘述：總量 1,946 公噸"):
        assert not citation(dict(page=1,quote=quote),original)[2]


@pytest.mark.parametrize("quote,reason",[
    ("範疇一實際排放 35 tCO2e","實際排放 35 kgCO2e"),
    ("範疇一實際排放 35 tCO2e","實際排放 53 tCO2e"),
    ("Projected benefits: 35 tCO2e","已減排 35 tCO2e"),
    ("正lastKey參考減排進度","報告顯示達標"),
    ("溫室氣體排放","已提及"),
])
def test_no_credit_for_unsupported_or_conflicting_evidence(quote,reason):
    data = assess([check("E1",quote,reason=reason)],[quote])
    assert data["covered"] == 0 and quote in markdown(data)


def test_water_and_averages_not_corrected_by_guessing():
    pages = ["主管 非主管 合計\n合計 49.0 36.1 85.2\n員工教育訓練平均時數",
             "總取水量為 1946立方公尺\n水資源管理 千立方公尺\n總取水量 1,946"]
    data = assess([],pages,summary="總耗水量為1,946千立方公尺，總取水量1,946公噸。")
    assert "85.2 超出" in data["summary"] and "不可加總" in data["summary"]
    assert "PDF 第 2 頁" in data["summary"] and "換算依據" in data["summary"]
    assert data["summary"] in markdown(data)


def test_later_version_and_voluntary_standard():
    from sustainability.catalog import sources
    registry = {r["publisher"]:r for r in sources()[:2]}
    reply = dict(type="永續報告書",profile={"年度":2024},checks=[],
                 comparisons=[dict(source=k,reason="符合規定",page=1,quote="引用準則索引") for k in registry])
    data = verify_assessment(reply,["引用準則索引"],registry)
    report = markdown(data)
    assert "僅作後續改善參考" in report and "上市公司" in report
    assert "自願" in report and "2023-01-01" in report and "符合規定" not in report
    assert all(reason in report for reason,_ in data["comparisons"])
