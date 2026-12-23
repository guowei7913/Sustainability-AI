"""去識別化跨公司回歸：模型矛盾狀態、文件條件與實績分開處理。"""
import pytest

from sustainability.pdf_checks import CRITERIA, CONFLICT_STATES
from sustainability.pdf_evidence import response_schema
from sustainability.pdf_wrapper import verify_assessment, markdown

PERIOD = "2025年報導範圍包含國內營運據點與海外子公司。"


def assess(pages=None, **changes):
    row = dict(id="D1",criterion=CRITERIA["D1"],status="充分",quote=PERIOD,page=1,
               reason="明列年度及納入實體",basis="範圍與期間明列於第1頁",
               review="第1頁完整標示年度與範圍",consistency="與附表同一期間")
    row.update(changes)
    return verify_assessment(dict(type="永續報告書",checks=[row]),pages or [PERIOD],{},require_ids=True)


@pytest.mark.parametrize("detail",[
    "無重大數值或邊界範圍衝突。","無重大數據或內容矛盾","無發現內部數值衝突",
    "無矛盾之處","無數值衝突","無數值或方法衝突","未發現重編後跨表差異",
    "查核後並無基準年差異，未見組織邊界矛盾。",
])
def test_legacy_negative_scope(detail):
    data = assess(conflict=detail)
    assert data["findings"]["D1"]["conflict_status"]=="未發現矛盾"
    assert data["earned"]==10 and not data["conflicts"]


@pytest.mark.parametrize("detail",[
    "第1頁與第2頁合計矛盾","無法排除數據差異","並非沒有數值衝突",
    "沒有證據證明不存在矛盾","未發現差異，但合計數仍有矛盾","無衝突；另有兩種估計待核",
    "不無矛盾","無明顯衝突，惟範疇二數字不一致","兩表分列 50 與 80",
])
def test_legacy_positive_mixed_uncertain(detail):
    data = assess(conflict=detail)
    assert data["covered"]==0 and data["sufficient_weight"]==10
    assert detail in markdown(data) and data["findings"]["D1"]["conflict_status"]=="差異待核"


def test_structured_conflict_and_evidence_are_independent():
    schema = response_schema()["properties"]["checks"]["items"]
    assert "conflict_status" in schema["required"]
    assert schema["properties"]["conflict_status"]["enum"]==list(CONFLICT_STATES)
    for state in ("已確認矛盾","差異待核","資訊不足","未知狀態"):
        data = assess(conflict_status=state,conflict="")
        assert data["covered"]==0 and data["sufficient_weight"]==10
    assert not assess(conflict_status="未發現矛盾",conflict="附表數值矛盾")["covered"]
    missing = assess(["其他資料"],conflict_status="未發現矛盾",page=None,quote="",basis="",review="")
    assert not missing["covered"]
    partial = assess(["報告年度2025年"],status="部分",quote="報告年度2025年",reason="缺範圍",
                     advice="請核對子公司清單",conflict_status="未發現矛盾")
    assert partial["earned"]==5 and partial["sufficient_weight"]==0
    original = "範疇一實際排放100公噸"
    actual = assess([original],id="E1",criterion=CRITERIA["E1"],quote=original,
                    reason="範疇一排放200公噸",conflict_status="未發現矛盾")
    assert actual["conflicts"] and actual["covered"]==0


def test_appendix_and_composite_stock_column():
    intro = "公司總部地址 新竹市範例路1號\n上市時間／股票代號 2020 年 9 月 1 日／ 1234\n產業別 光電業"
    pages = [PERIOD,intro]+["目錄"]*12+["關於本報告書「測試股份有限公司2025年永續報告書」",
             "使用聲明 測試股份有限公司已依循 GRI 準則報導 2025 年"]
    d = assess(pages)
    facts = d["facts"]
    assert (facts["股票代碼"],facts["產業"],facts["所在地"],facts["上市櫃"])==("1234","光電業","台灣","上市")
    assert facts["推定掛牌"] and facts["公司"]=="測試股份有限公司" and facts["報告年度"]==2025
    assert len(d["screening"])==37 and any("GRI-01" in s and "初步適用" in s for s in d["screening"])
    assert any("有條件適用" in s for s in d["screening"])
    assert "PDF 第 16 頁" in markdown(d)
    pages[1]="臺灣營運據點。子公司總部地址：臺北市範例路。上市時間／股票代號 2020 年 9 月 1 日"
    pages[-1]="使用聲明 他人股份有限公司已依循GRI準則報導2025年"
    assert not {"股票代碼","總部","所在地","GRI","上市櫃"}.intersection(assess(pages)["facts"])


def test_verified_alerts_do_not_penalize_disclosure():
    pages = [PERIOD,"關於本報告書「測試股份有限公司2025年永續報告書」",
             "2025 年\n目標\n2025 年\n執行成果\n員工敬業度調查（分） ≧ 4.0 3.9",
             "女性主管比例於2025年達30%之目標，惟2025年女性管理階層比例為28.40%。",
             "類別 2022 2023 2024 2025\n離職員工數 2 3 4 5\n離職率（%） 5 6 8.26 9.93",
             "2025年溫室氣體範疇三之總排放量為233,246 tCO2e，相較前一年度有所增加，未達成每年減少1%之目標，主要原因為碳排放係數更新。統計範疇僅涵蓋合併財務報表母公司。",
             "2025年度稅後虧損新臺幣78億元。本公司於2025年度檢視時，發現2022年度已分配之經濟價值合計數據存在計算錯誤，已於本年度完成更正。"]
    data = assess(pages)
    assert data["earned"]==10 and not data["conflicts"]
    for token in ("差 0.1 分","差 1.60 個百分點","增加 1.67 個百分點","僅母公司","歷史更正","稅後虧損"):
        assert token in data["summary"] and any(token in line and "請" in line for line in data["priorities"])
    assert data["summary"] in markdown(data)
    pages[2]=pages[2].replace("執行成果","預測")
    pages[4]=pages[4].replace(" 6 "," ")
    summary=assess(pages)["summary"]
    assert "敬業度" not in summary and "離職率" not in summary
