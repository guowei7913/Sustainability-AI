from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from sustainability.pdf_wrapper import REPORT, INVENTORY, render, analyze_pdf
from sustainability.pdf_dashboard import radar_svg


@pytest.mark.parametrize("kind,rubric",[("永續報告書",REPORT),("溫室氣體盤查",INVENTORY)])
def test_arithmetic_and_deductions(kind,rubric):
    quote="本報告揭露之原始證據"
    rows=[dict(criterion=c,status="充分",reason="有可核對證據",page=1,quote=quote) for _,_,*cs in rubric for c in cs]
    reply={"type":kind,"checks":rows}
    rows[0].update(status="部分",advice="補充基準年度及涵蓋據點")
    assert "95.0／100" in render(reply,[quote],{})
    rows[0]["advice"]=""
    assert "95.0／100" in render(reply,[quote],{})
    rows[0].update(status="不適用",reason="此項排除有原文依據")
    assert "100.0／100" in render(reply,[quote],{})
    rows[-1]["page"]=7
    assert "含未核實佐證" in render(reply,[quote],{})
    rows[-1].update(page=1,quote="未曾存在之原文")
    assert "含未核實佐證" in render(reply,[quote],{})


def test_unmatched_chart_and_missing_page_preserve_findings():
    chart = dict(criterion="排放績效與單位", status="部分", reason="只有合計排放量",
                 advice="分列範疇一及二", page=1, quote="圖表摘述：合計 30 tCO₂e")
    reply = {"type":"永續報告書", "profile":{"年度":{"value":"2024","page":1,"quote":"2024"}},
             "checks":[chart], "comparisons":[dict(chart, source="S1")]}
    registry = {"S1":dict(title="測試規範", section="測試章節", version="2024",
                          obligation="自願", url="https://example.org/standard")}
    report = render(reply, ["2024"], registry)
    for text in ("年度：2024", "未獨立核實", "AI 暫評 7.5／15", "保留總分",
                 "文字相符的權重為 0", "分列範疇一及二", "https://example.org/standard"):
        assert text in report
    chart["page"] = 99
    report = render(reply, ["2024"], registry)
    assert "已評權重 15／100" in report and "PDF 第 99 頁" not in report
    assert "只有合計排放量" in report and "分列範疇一及二" in report


def test_failures():
    assert "不予評分" in render({"type":"不相關"},[],{})
    with pytest.raises(ValueError,match="金鑰"):
        analyze_pdf(b"",None)
    with patch("sustainability.pdf_wrapper.pages",return_value=[""]),patch("sustainability.pdf_wrapper.genai.Client",side_effect=TimeoutError):
        with pytest.raises(ValueError,match="逾時"):
            analyze_pdf(b"%PDF-test","fixture")


@pytest.mark.parametrize("profile,summary,company,year", [
    ({}, "本報告為青禾股份有限公司2024年永續報告書，2025年發行。", "青禾股份有限公司", "2024"),
    ({"公司名稱":"青禾", "報導年度":2024}, "相較2023年減少排放。", "青禾", "2024"),
    ({}, "公司名稱：青禾，報導年度：2024。基準年為2020年。", "青禾", "2024"),
    ({}, "2025 年發行，2030 年達成目標。", None, None),
    ({"公司":"青禾","年度":"2023"}, "春樹2024年永續報告書。", None, None),
    ({}, "青禾2023年永續報告書。春樹2024年永續報告書。", None, None),
])
def test_dashboard_header(profile, summary, company, year):
    data = {}
    render(dict(type="永續報告書", profile=profile, summary=summary, checks=[]), ["原文"], {}, dashboard=data)
    for key, expected in (("公司",company), ("年度",year)):
        assert data["profile"][key] == (expected+"（AI 辨識，未獨立核實）" if expected else "待確認")


def test_wrapper_starts_disabled(monkeypatch):
    monkeypatch.setenv("GEMINI_FREE_PDF_ENABLED","0")
    app=AppTest.from_file(str(Path("pdf_app.py").resolve())).run()
    assert not app.exception and app.button[0].disabled


def test_pdf_rerun_only_reuses_completed_validation(monkeypatch):
    from io import BytesIO
    import streamlit as st
    from reportlab.pdfgen.canvas import Canvas
    from sustainability.pdf_wrapper import pages

    monkeypatch.setenv("GEMINI_FREE_PDF_ENABLED", "0")
    buffer = BytesIO()
    pdf = Canvas(buffer)
    pdf.drawString(20, 50, "PDF validation")
    pdf.save()
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "pdf_app.py")).run()
    assert ".stMain" in app.get("html")[0].proto.body

    def interrupted(data):
        pages(data)
        if not st.session_state.get("interrupted"):
            st.session_state.interrupted = True
            st.rerun()

    with patch("sustainability.pdf_wrapper.pages", side_effect=interrupted) as parser:
        app.get("file_uploader")[0].upload("valid.pdf", buffer.getvalue()).run()
        app.run()
        assert not app.error and not app.exception and parser.call_count == 2
    app.get("file_uploader")[0].upload("invalid.pdf", b"%PDF-1.7 broken", "application/pdf").run()
    assert app.error and app.button[0].disabled


def test_dashboard_separates_score_from_matches_and_withholds_conflicts():
    quote = "2024 全公司用電量 150 MWh"
    rows = [dict(criterion=c, status="充分", reason="已說明年度實績", page=1,
                 quote=quote if i == 0 else "圖表摘述：年度實績")
            for i, (_, _, *criteria) in enumerate(REPORT) for c in criteria]
    rows[2]["quote"] = quote
    metric = dict(label="全公司用電量", value="150 MWh", quote=quote, page=1)
    reply = dict(type="永續報告書", profile={"年度":{"value":"2024"}}, checks=rows,
                 kpis=[metric, dict(metric, value="180 MWh")],
                 comparisons=[dict(rows[0], source="S1")])
    registry = {"S1":dict(title="測試來源",section="第二條",version="2024",
                          obligation="自願",url="https://example.org/standard")}
    data = {}
    # 揭露完整性與環境類各有一項相符，權重分別為 10、15。
    rows[1]["quote"] = "圖表摘述：年度實績"
    report = render(reply, [quote], registry, dashboard=data)
    assert data["score"] == 100 and data["matched"] == 25
    assert data["summary"] in report and "已說明年度實績" in data["summary"]
    assert data["kpis"] == [("全公司用電量","150 MWh",1)]
    app = AppTest.from_string(
        "import streamlit as st\nfrom sustainability.pdf_dashboard import show_dashboard\n"
        "show_dashboard(st.session_state.data)"
    )
    app.session_state.data = data
    app.run()
    assert not app.exception and len(app.get("progress")) == 7
    bar = app.get("html")[0].proto.body
    assert "相符 25" in bar and "未核實 75" in bar and "待評 0" in bar
    full = radar_svg(data["categories"])
    assert full.count("<polygon") == 5 and full.count("100%") == 6
    assert app.get("link_button")[0].proto.url in report
    rows[2]["conflict"] = "內文 150 MWh 與附表 180 MWh 不一致"
    report = render(reply, [quote], {}, dashboard=data)
    assert data["score"] == 100 and data["categories"][1][1] == 100
    assert not data["kpis"] and rows[2]["conflict"] in report
    assert data["earned"] == data["covered"] == 100
    rows[2]["status"] = "證據不足"
    render(reply, [quote], {}, dashboard=data)
    assert data["earned"] == data["covered"] == 85
    partial = radar_svg(data["categories"])
    assert partial.count("<polyline") == 4 and partial.count("<circle") == 5
    app.session_state.data = data
    app.run()
    assert not app.exception and app.metric[0].value == "85 / 85"
    assert "待評 15" in app.get("html")[0].proto.body
