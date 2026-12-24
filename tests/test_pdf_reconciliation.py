"""去識別化跨頁矛盾與摘錄重播。數字為自製測試值。"""
from sustainability.pdf_wrapper import render, markdown, normalize, _rate_requirements
from sustainability.pdf_metrics import reconcile_highlights
from sustainability.pdf_rules import report_facts


def test_report_consistency_and_neutral_scoring():
    pages = [
        "關於本報告書 本報告書為甲乙產物股份有限公司（以下簡稱本公司）。本報告書揭露期間為2024年度（全年）。"
        "本報告書以甲乙產物股份有限公司為主體，報導範疇涵蓋總公司及2家分公司。",
        "股票上市成功，成為上市公司，股票代號1234。總公司地址台北市中山區。營運涵蓋地區台灣。"
        "附錄1：上市公司編製與申報永續報告書作業辦法索引表。情境下市場風險。",
        "2024年排放 62.0 004 公噸／CO2e。2024年使用自來水1,250百萬公升。2024年度營業收入500百萬元。",
        "2024年度總取水量為1,250噸。用水密集度方面降至2024年為3噸/百萬元營收。"
        "項目2023年排放量2024年排放量類別一10 10.0004類別二20 20.0000類別三30 30.0000範疇一、二、三合計(CO2e公噸)60 60.000",
        "2024年績效成果 單位人均碳排量至2024年增加4%（2023年為基期） 單位人均碳排量至2025年減少1%（2023年為基期）。"
        "採購環保認證產品占全年採購金額6%。2024年目標為10%。",
        "微型保險提供保戶基本保障。客戶服務。",
    ]
    checks = [
        dict(id="T1",requirements=[dict(name="基準值",reason="2023年為基期",page=5,state="充分揭露"),
                                    dict(name="期限與目標",reason="明列期限",page=5,state="充分揭露")]),
        dict(id="T2",context="人均碳排量",target=dict(metric="單位人均碳排量",deadline="2025"),
             reason="未達減量目標",review="當年未達｜人均碳排未達標",advice="未達標須改善"),
        dict(id="S1",context="微型保險",quote="微型保險提供保戶基本保障。",page=6),
        dict(id="S2",context="申訴率",quote="金融消費評議中心",page=6),
    ]
    reply = dict(type="永續報告書",checks=checks,
                 summary="本管理報告審查甲乙產物股份有限公司2024年永續報告書。單位人均碳排增加4%，未達成年度減量目標。採購未達標。",
                 kpis=[dict(label="自來水",value="1,250百萬公升",page=3),dict(label="回收水",value="25公秉",page=4)])
    dashboard = {}
    report = render(reply,pages,{},dashboard=dashboard,require_ids=True)
    assert report == markdown(dashboard)
    facts = dashboard["facts"]
    assert facts["公司"]=="甲乙產物股份有限公司" and facts["報告年度"]==2024
    assert facts["推定掛牌"] and facts["所在地"]=="台灣" and "設立法域" not in facts
    assert len(dashboard["screening"])==37 and "有條件適用" in report
    assert "60.0004" in report and "2.0000 tCO2e" in report and "超出列示精度" in report
    assert "1,250 噸" in report and "2.500 噸" in report and "1,250 百萬公升" in report
    assert "自來水：1,250" not in report and "回收水：25公秉" in report
    assert "期中進度" in report and "未達成年度減量目標" not in report and "採購未達標" in report
    assert "差 4 個百分點" in report and "基期年份不等同基準值" in report
    assert dashboard["findings"]["T1"]["points"]==5 and dashboard["findings"]["T2"]["points"] is None
    assert "商品管理單位" in report and "客戶服務單位" in report and "人力資源職能" not in report


def test_no_cross_boundary_or_year_inference():
    pages = ["2024年使用自來水100百萬公升。2023年度總取水量為100噸。營運涵蓋地區台灣。",
             "單位人均碳排量至2024年增加5%(2022年為基期) 單位人均碳排量至2026年減少5%(2023年為基期)"]
    assert reconcile_highlights(pages,2024)==({},set())
    facts,_ = report_facts(pages,2024,{"年度":"2024","邊界":"待確認"})
    assert facts["營運地"]=="台灣" and "所在地" not in facts


def test_recovery_changes_page_not_rating():
    quote = "每季由董事會審議公司年度風險管理政策與重大財務計畫"
    pages = ["其他章節",quote]
    row = dict(id="G1",requirements=[dict(name=name,state="部分揭露",reason="僅列職責",page=1,quote=quote)
                                   for name in ("監督主體","具體職責")])
    result = _rate_requirements(row,pages,list(map(normalize,pages)))
    assert result["status"]=="部分"
    assert "PDF 第 2 頁，原標示 1，引文文字相符" in result["requirement_details"][0]
