from sustainability.compliance import analyze, rules, source_impact
from sustainability.search import build


def test_report_contact_and_assurance_context():
    p={"GRI":"企業承諾","報告年度":"2024","版本比對日":"2026-04-20","所在地":"台灣","納管":"是",
       "指定查驗":"是","盤查年度":"2024","組織邊界":"甲廠","盤查申報日":"2026-04-20"}
    for text,expected in [("客服中心退貨專用聯絡信箱：returns@example.org","證據不足"),
                          ("Contact our sales team: sales@example.org","證據不足"),
                          ("Questions about our sustainability report, contact: esg@example.org","符合")]:
        db=build([("段落8",text),("段落9","查驗教案範例：本次查驗結果為有限保證。")])
        findings={r["ID"]:r for r in analyze(db,p)}
        assert findings["GRI-05"]["狀態"]==expected
        assert findings["ENV-09"]["狀態"]=="證據不足"


def test_each_s2_dependency_blocks_conclusions():
    r=next(r for r in rules() if r.id=="S2-01")
    assert len(r.dependencies)>=3
    p={"報告年度":"2025","期間起日":"2025-01-01","ISSB":"企業承諾"}
    for url in (r.url,*r.dependencies):
        ids,hold=source_impact({"url":url},{},"來源檢查失敗")
        assert hold and "S2-01" in ids
        finding=next(x for x in analyze(build([]),p,{url}) if x["ID"]=="S2-01")
        assert finding["狀態"]=="待人工確認" and not finding["可選取引文"]
