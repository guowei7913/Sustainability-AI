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


def test_custom_subtotals_separate_incompatible_bases():
    from sustainability.inventory import HEADERS,CUSTOM,audit
    header=HEADERS+CUSTOM
    rows=[header]
    for i,(version,source) in enumerate([("AR4","甲"),("AR6","乙"),("AR6","乙"),("AR6","丙")]):
        rows.append([str(i),"油","甲廠","台灣","2024","1","自訂方法","CUSTOM-CO2e","100","L",version,"","",
                     "2","L","台灣","2024",source,"自訂方法","1",version])
    db=build([(f"盤查!{chr(65+c)}{n}",v) for n,row in enumerate(rows,1) for c,v in enumerate(row) if v])
    detail,sub=audit(db)
    assert [r["重算 tCO2e"] for r in detail]==["0.2"]*4
    assert sorted(sub.values())==["0.2","0.2","0.4"] and any("AR6" in k and "乙" in k and v=="0.4" for k,v in sub.items())


def test_primary_and_independent_components():
    from sustainability.screening import assess
    report=[("第1頁","2025 永續報告書"),("第2頁","目錄：公司治理與重大主題"),("第3頁","本公司創立於1964年。"),
            ("第9頁","本年燃料排放係數、Scope 1 與排放合計 250 公噸。")]
    result=assess(report)
    assert result.primary=="永續報告書" and "碳揭露核對" in result.modes
    assert all("1964" not in q for part in result.evidence.values() for _,q in part)
    appendix=[("第10頁","GHG inventory report"),("第11頁","Organizational boundary covers our plant. Direct emissions: 250 metric tons.")]
    assert assess(appendix).primary=="組織型溫室氣體盤查報告"
    assert assess(report+appendix).primary=="混合型文件"
    for text in ("教材答案：排放源搭配活動數據，每題配分占總成績 15%。","Exam: activity data and emission factors account for 20% of the grade."):
        assert not assess([("段落 1",text)]).modes


def test_delisting_context_and_trace():
    from sustainability.compliance import suggestions
    for correction in ("更正：本公司已終止上市","本公司去年已下市","Our company was delisted in March"):
        evidence=[]
        assert "上市櫃" not in suggestions(build([("封面","本公司為上市公司。"),("附註",correction)]),evidence)
        assert evidence==[("封面","本公司為上市公司"),("附註",correction)]
    assert suggestions(build([("封面","本公司為上櫃公司。客戶已下市。")]))["上市櫃"][0]=="上櫃"


def test_pdf_comparison_fields_and_comparison_table():
    import io
    import pypdfium2 as pdfium
    from pathlib import Path
    from sustainability.compliance import analyze
    from sustainability.reports import pdf, snapshot
    from sustainability.workbench import comparison
    db = build([("第 1 頁", "報導期間為 2024 年 1 月 1 日至 2024 年 12 月 31 日，每年定期編製。")])
    profile = {"所在地": "台灣", "上市櫃": "上市", "報告年度": "2024", "GRI": "自願採用", "版本比對日": "2025-08-01"}
    findings = analyze(db, profile, "2025-08-01")
    raw_pdf = pdf(snapshot(("示範.pdf", "永續報告書", [], []), profile, findings, [], {}))
    doc = pdfium.PdfDocument(io.BytesIO(raw_pdf))
    text = "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
    assert all(marker in text for marker in ("證據程度", "比較", "比較來源"))
    rows = {r["面向"]: r for r in comparison()}
    assert "GHG Protocol Corporate Standard" in rows["排放分類"]["國際來源"]
    assert "ISO 14064-1:2018｜官方 Abstract" in rows["排放分類"]["國際來源"]
    assert "未核對授權條文" in rows["排放分類"]["國際"]
    assert 'toolbarMode = "viewer"' in (Path(__file__).resolve().parents[1] / ".streamlit" / "config.toml").read_text(encoding="utf-8")
