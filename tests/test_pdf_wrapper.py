from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from sustainability.pdf_wrapper import REPORT, INVENTORY, render, analyze_pdf


@pytest.mark.parametrize("kind,rubric",[("永續報告書",REPORT),("溫室氣體盤查",INVENTORY)])
def test_arithmetic_and_deductions(kind,rubric):
    quote="本報告揭露之原始證據"
    rows=[dict(criterion=c,status="充分",reason="有可核對證據",page=1,quote=quote) for _,_,*cs in rubric for c in cs]
    reply={"type":kind,"checks":rows}
    rows[0].update(status="部分",advice="補充基準年度及涵蓋據點")
    assert "95.0／100" in render(reply,[quote],{})
    rows[0]["advice"]=""
    assert "保留總分" in render(reply,[quote],{})
    rows[0].update(status="不適用",reason="此項排除有原文依據")
    assert "100.0／100" in render(reply,[quote],{})
    rows[-1]["page"]=7
    assert "保留總分" in render(reply,[quote],{})
    rows[-1].update(page=1,quote="未曾存在之原文")
    assert "保留總分" in render(reply,[quote],{})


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
    assert "已評權重 0／100" in report and "PDF 第 99 頁" not in report
    assert "只有合計排放量" in report and "分列範疇一及二" in report


def test_failures():
    assert "不予評分" in render({"type":"不相關"},[],{})
    with pytest.raises(ValueError,match="金鑰"):
        analyze_pdf(b"",None)
    with patch("sustainability.pdf_wrapper.pages",return_value=[""]),patch("sustainability.pdf_wrapper.genai.Client",side_effect=TimeoutError):
        with pytest.raises(ValueError,match="逾時"):
            analyze_pdf(b"%PDF-test","fixture")


def test_wrapper_starts_disabled(monkeypatch):
    monkeypatch.setenv("GEMINI_FREE_PDF_ENABLED","0")
    app=AppTest.from_file(str(Path("pdf_app.py").resolve())).run()
    assert not app.exception and app.button[0].disabled
