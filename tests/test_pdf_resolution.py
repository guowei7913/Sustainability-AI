"""原文、判讀與計分的離線整合；不需要企業報告原檔。"""
from decimal import Decimal

import pytest

from sustainability.pdf_checks import CRITERIA, normalize
from sustainability.pdf_metrics import reconcile_amounts
from sustainability.pdf_tables import ReportPages, table_findings
from sustainability.pdf_wrapper import verify_assessment, markdown


INTRO = ("報告期間與範疇\n本報告書資訊揭露期間為2025年度（1月1日至12月31日），"
         "範疇涵蓋國內營運據點與三家子公司，佔合併營收98%，例外另列。")


def evaluate(code, quote, pages, summary="", **fields):
    row = dict(id=code,criterion=CRITERIA[code],page=2,quote=quote,status="充分",
               basis="核對原頁及附表的揭露要素",consistency="與相同期間數據勾稽",
               reason="附表有具體項目、數值與適用範圍",review="第2頁未發現排除實體未揭露之情形。")
    row.update(fields)
    return verify_assessment(dict(type="永續報告書",checks=[row],summary=summary),[INTRO,*pages],{},require_ids=True)


def test_recovered_boundary_drives_final_score():
    data = evaluate("D1","表 1",["表 1"])
    item = data["findings"]["D1"]
    assert item["sufficient"] and item["status"]=="充分"
    assert item["points"]==data["covered"]==data["sufficient_weight"]==10
    assert "D1 報導期間與邊界｜AI 判讀：充分｜AI 暫評 10／10" in markdown(data)
    assert data["score"] is None


def test_recovered_location_does_not_override_ai_insufficiency():
    reason = "期間與範圍均有說明，僅因原頁碼無法定位。"
    data = evaluate("D1",INTRO,["其他"],status="證據不足",reason=reason)
    item = data["findings"]["D1"]
    assert item["model_status"] == item["status"] == "證據不足"
    assert item["sufficient"] and data["sufficient_weight"] == 10
    assert item["points"] is None and "AI 暫評 10／10" not in markdown(data)
    gap = evaluate("D1",INTRO,["其他"],status="證據不足",reason=reason+"另有排除項目未說明。")
    assert not gap["covered"]


@pytest.mark.parametrize("review",[
    "第 1 頁未發現必要資訊未揭露之情形，但未說明排除理由。",
    "第 1 頁未揭露子公司排除依據。",
    "第 2 頁未發現差異，仍缺年度重編資訊。",
])
def test_real_gap_not_negated(review):
    data = evaluate("D1",INTRO,[INTRO],review=review)
    assert data["findings"]["D1"]["status"]=="證據不足"
    assert data["covered"]==0


def test_correction_once_no_corporate_order():
    original = "2025年綠色採購金額達新臺幣24,708佰萬元。"
    execution = "完成汰換燈具，實測節電15萬度。"
    wrong = "綠色採購金額 24,708 仟元"
    data = evaluate("E2",execution,[execution,original],summary=original,
                    reason=wrong,basis=wrong,support=[dict(page=3,quote=original)],
                    advice="要求企業修正採購金額")
    report = markdown(data)
    assert report.count("1,000 倍")==report.count("AI 擷取更正")==1
    assert "PDF 第 3 頁" in report and "24,708佰萬元" in data["findings"]["E2"]["reason"]
    assert not data["conflicts"] and not data["gaps"] and "要求企業修正" not in report
    assert data["covered"]==15


def test_ambiguous_source_and_other_entity_left_untouched():
    source = "2025年綠色採購金額達25佰萬元。"
    wrong = "綠色採購金額25千元"
    summary,_,notes = reconcile_amounts(wrong,[],[source,"2025年綠色採購25千元。"],2025)
    assert summary==wrong and not notes
    for context in ("2024年","母公司","預估","2025年基準","子公司","合併"):
        assert not reconcile_amounts(context+wrong,[],[source],2025)[2]
    assert not reconcile_amounts(wrong,[],["綠色採購25佰萬元"],2025)[2]


def test_unresolved_warning_once():
    one,two = "2025年綠色採購金額達4百萬元。","2025年綠色採購金額達4千元。"
    data = evaluate("E2",one,[one,two],summary=one,reason=two,basis=two,
                    support=[dict(page=3,quote=two)])
    assert not data["corrections"] and data["covered"]==0
    assert markdown(data).count("原表差異待查")==1


def test_social_ratio_is_a_scenario_not_a_correction():
    pages = ReportPages()
    pages.revenue.append((2025,10,"236,114","佰萬元"))
    text = normalize("2025 社會公益投資總計 管理費用 27,010 仟元 1,468,691 仟元 占營業收入百分比 3%")
    notes, conflicts = table_findings(pages,[text],2025)
    assert not conflicts and "0.622%" in notes[0] and "原圖列 3%" in notes[0]
    assert "保留原值" in notes[0]
    pages.revenue.append((2025,11,"197,000","佰萬元"))
    assert not table_findings(pages,[text],2025)[0]


def test_table_comparison_requires_same_year_and_scope():
    pages = ReportPages()
    pages.emissions = [(2025,2,"範疇二","2","31.45"),(2024,3,"範疇二","2","31.55")]
    assert not table_findings(pages,[],2025)[1]
    pages.emissions.append((2025,4,"範疇二","2","31.55"))
    assert "0.10 tCO2e" in table_findings(pages,[],2025)[1]["E1"]


@pytest.mark.parametrize("code,quote,source,score",[
    ("S2","近四年離職率：2022年0.86%、2025年0.61%","自2022年至2025年，員工離職率由0.86%降至0.61%。",Decimal("7.5")),
    ("T1","2030年：範疇一、二較基準年2020年減量50%...","2030年\n範疇一、二較基準年2020年減量50%",5),
    ("Q1","使用換算係數：汽油、柴油熱值參考公告資料","1 kWh=0.0036 GJ。汽油、柴油熱值參考主管機關公告值。",5),
    ("Q2","跨期比較以2020年為基準年...本次確信範圍詳見附表。","跨期比較以2020年為基準年。本次確信範圍詳見附表。",None),
])
def test_short_quote_recovery(code,quote,source,score):
    data = evaluate(code,quote,[source])
    assert data["findings"][code]["points"]==score
    if score:
        assert data["sufficient_weight"]==score and "原頁補核" in markdown(data)
    else:
        assert "確信標的與範圍" in data["findings"][code]["missing"]


def test_performance_miss_alone_is_not_a_confirmed_disclosure_defect():
    quote = "採購比例未達年度目標，已列改善措施。"
    data = evaluate("T2",quote,[quote],status="明示缺失")
    assert data["findings"]["T2"]["points"] is None
    assert "明示缺失（原文確認）" not in markdown(data)


@pytest.mark.parametrize("review,expected",[
    ("第2頁確認五家子公司，無重大排除項目未說明之情事。",10),
    ("第2頁查無重大據點未交代之情況。",10),
    ("第2頁未見遺漏但未說明海外實體。",0),
    ("第2頁無法核對境外實體。",0),
    ("第2頁沒有重大異常，仍缺少必要的排除原因。",0),
])
def test_review_scope_does_not_override_boundary(review,expected):
    data = evaluate("D1",INTRO,[INTRO],review=review)
    assert data["covered"] == expected
    assert data["findings"]["D1"]["status"] == ("充分" if expected else "證據不足")


def emissions_case(other):
    pages = ReportPages()
    quote = "2025年母公司範疇一排放18,253.1898公噸CO2e，範疇二排放578,527.4177公噸CO2e。"
    pages.extend([INTRO,quote,"範疇一 + 二碳排放較基準年減少幅度\n2025 成果 2030 目標\n24.49% 50%"])
    pages.emissions = [(2025,n,scope,parent,child)
                       for n,b in [(2,"68,703.3183"),(3,other)]
                       for scope,parent,child in [("範疇一","18,253.1898","2"),("範疇二","578,527.4177",b)]]
    wrong = "母公司18,253.1898公噸，子公司578,527.4177公噸。"
    row = dict(id="E1",criterion=CRITERIA["E1"],status="充分",page=2,quote=quote,
               reason=wrong+"揭露範疇一與範疇二。",basis="已比對排放明細",review="第2頁已列單位",consistency="兩表完全一致")
    return verify_assessment(dict(type="永續報告書",summary="2025年度永續報告書。"+wrong+"減量24.49%，達成50%目標。",
                           checks=[row]),pages,{},require_ids=True)


def test_emissions_and_future_target_are_not_model_prose():
    data = emissions_case("68,703.3138")
    report = markdown(data)
    assert "兩表完全一致" not in report and "兩表仍待核對" in report
    assert "子公司578,527" not in report and "達成50%" not in report
    for term in ("母公司範疇一 18,253.1898、範疇二 578,527.4177","596,780.6075","2030 目標 50%","25.51 個百分點","未到期","0.0045 tCO2e"):
        assert term in data["summary"] and term in report
    assert data["findings"]["E1"]["points"] is not None
    assert emissions_case("68,703.0000")["findings"]["E1"]["points"] is None


def test_small_difference_needs_both_relative_and_absolute_checks():
    from sustainability.pdf_tables import parent_emissions
    pages = ReportPages()
    pages.emissions = [(2025,1,"範疇一","3","0.005"),(2025,2,"範疇一","3","0.001"),
                       (2025,1,"範疇二","5","2"),(2025,2,"範疇二","6","2")]
    assert "E1" in table_findings(pages,[],2025)[1]
    assert not parent_emissions(pages,2025)
