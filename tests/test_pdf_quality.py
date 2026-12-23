from sustainability.catalog import sources
from sustainability.pdf_checks import CRITERIA
from sustainability.pdf_wrapper import verify_assessment, markdown


def review(code, primary, extra="", **changes):
    row = dict(id=code, criterion=CRITERIA[code], status="充分", page=1, quote=primary,
               reason="已具體揭露執行方式與紀錄", basis="各據點均提供年度執行紀錄及檢核依據。",
               consistency="與第 2 頁附表一致", review="查閱第 2 頁附註與所列例外，適用範圍清楚。",
               advice="持續強化管理。",support=[])
    if extra:
        row["support"].append(dict(purpose="補充原文",page=2,quote=extra))
    row.update(changes)
    return verify_assessment(dict(type="永續報告書",checks=[row]),[primary,extra],{},require_ids=True)


def test_yageo_generic_statement_and_followup():
    slogan = "國巨強調「人才」是未來發展的重要基石，每位「國巨人」都是公司重要資產。"
    data = review("S1",slogan)
    assert data["quotation_weight"] == 7.5
    assert data["sufficient_weight"] == data["covered"] == 0
    assert "參與人次" in markdown(data) and "持續強化管理" not in markdown(data)
    detail = "本年度員工完成安全培訓 36 人次。"
    supported = review("S1",slogan,detail)
    assert supported["earned"] == supported["sufficient_weight"] == 7.5
    assert "PDF 第 2 頁" in markdown(supported) and "選擇性改善" in markdown(supported)
    invalid = review("S1",slogan,support=[dict(page=2,quote=detail)])
    assert not invalid["covered"]


def test_scope_comparison_needs_separate_assurance_evidence():
    quote = "四年度統計範疇包含台灣與中國各廠區，以 2023 年為基準年。"
    assert not review("Q2",quote)["sufficient_weight"]
    assert not review("Q2",quote,"通過 ISO 14064-1 組織盤查查驗。")["covered"]
    data = review("Q2",quote,"本次有限確信標的限於附表所列之能源指標。")
    assert data["earned"] == 5


def test_boundary_direct_scope_and_exclusions():
    quote = "本報告書主要揭露 2025 年度之績效。"
    page = "報告範疇\n本報告書主要涵蓋台灣總部與四家子公司，未包含其他子公司；社會參與另涵蓋基金會。"
    data = review("D1",quote,page)
    assert "未包含其他子公司" in data["profile"]["邊界"]
    assert "基金會" in markdown(data) and data["earned"] == 10


def test_external_claim_and_regulation_mapping():
    data = review("G1","董事會每季監督永續風險。",consistency="與年報及公開資訊觀測站揭露資訊一致。")
    assert "外部原件未查閱" in markdown(data)
    assert "觀測站揭露資訊一致" not in markdown(data)
    registry = {"S2":sources()[1]}
    comparison = dict(source="S2",requirement="GRI-02",page=1,quote="本期納入母公司。",reason="尚需核對財報邊界。")
    reply = dict(type="永續報告書",checks=[],comparisons=[comparison])
    data = verify_assessment(reply,["本期納入母公司。"],registry)
    assert data["comparisons"][0][1]["section"] == "2-2"
    assert "對照納入名單及財報範圍差異" in markdown(data)
    comparison["requirement"] = "TW-02"
    assert verify_assessment(reply,[""],registry)["comparisons"][0][1] is None
