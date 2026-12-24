"""離線執行實際 PDF 入口，攔截外送請求與下載內容。"""
import json
import re
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from google.genai import types
from reportlab.pdfgen.canvas import Canvas
import streamlit as st
from streamlit.testing.v1 import AppTest

from sustainability import pdf_wrapper as pipeline
from sustainability.pdf_checks import CRITERIA
from sustainability.pdf_evidence import response_schema


def test_rule_screen_and_yageo_metadata():
    page = ("關於本報告書\n示例股份有限公司（Example Inc.）\n"
            "本報告書主要揭露示例 2025 年度（2025 年 1 月 1 日至 12 月 31 日）。"
            "報告範疇\n本報告書主要涵蓋台灣總部及子公司，未包含其他子公司。"
            "本報告書依循 GRI 準則。發行日期：2026年8月1日。")
    data = pipeline.assessment(dict(type="永續報告書", checks=[], profile={"公司":"待確認","年度":"待確認"},
                                    summary="本報告書為示例股份有限公司2025年度永續報告書，發行時間為2026年8月。"),[page],{})
    report = pipeline.markdown(data)
    assert data["profile"]["公司"] == "示例股份有限公司"
    assert data["profile"]["年度"] == "2025"
    assert "未包含其他子公司" in data["profile"]["邊界"]
    assert re.search(r"GRI-02 .*初步適用", report)
    assert re.search(r"TW-01 .*待確認", report)
    assert re.search(r"ENV-01 .*待確認", report)


def test_pdf_upload_to_download(monkeypatch):
    monkeypatch.setenv("GEMINI_FREE_PDF_ENABLED","1")
    monkeypatch.setenv("GEMINI_API_KEY","offline-test")
    company = "Example Manufacturing"
    period = "Reporting year: 2025"
    scope = "Reporting boundary includes Taiwan operations"
    projection = "In the carbon fee scenario the projected financial impact is 539.45 million."
    pdf = BytesIO()
    document = Canvas(pdf)
    for line in (company,period,scope,projection):
        document.drawString(30,700,line)
        document.showPage()
    document.save()
    rows = [dict(id=code,criterion=name,status="證據不足",page=None,quote="",reason="資料不足",
                 basis="",review="",consistency="",conflict="",advice="",support=[])
            for code,name in CRITERIA.items()]
    for row in rows:
        if row["id"] in ("D1","T2"):
            row.update(status="充分",reason="文件已說明對應指標",basis="年度與實體範圍可對照附表",
                       review="第3頁附表已列出涵蓋據點及例外",consistency="與當期說明一致",
                       advice="持續改善。",page=4,quote=projection)
    rows[0].update(page=2,quote=period,support=[
        dict(page=3,quote=scope,purpose="納入實體"),
        dict(page=1,quote=company,purpose="報導者")])
    reply = dict(type="永續報告書",summary="Example Manufacturing 2025 Sustainability Report.",
                 profile={name:dict(value=value,page=i,quote=quote) for i,(name,value,quote) in
                          enumerate([("公司",company,company),("年度","2025",period),("邊界",scope,scope)],1)},
                 checks=rows,kpis=[],comparisons=[dict(source="S2",requirement="GRI-02",page=3,
                                                      quote=scope,reason="應確認合併範圍差異")])
    entry = Path(__file__).resolve().parents[1]/"pdf_app.py"
    with patch.object(pipeline.genai,"Client") as client, patch.object(st,"download_button",wraps=st.download_button) as download, \
            patch.object(pipeline,"rule_applicability",wraps=pipeline.rule_applicability) as screen, \
            patch.object(pipeline,"missing_facets",wraps=pipeline.missing_facets) as validate:
        generate = client.return_value.__enter__.return_value.models.generate_content
        generate.return_value.candidates[0].finish_reason = types.FinishReason.STOP
        generate.return_value.text = json.dumps(reply)
        app = AppTest.from_file(str(entry), default_timeout=12).run()
        app.get("file_uploader")[0].upload("sample.pdf",pdf.getvalue(),"application/pdf").run()
        assert app.button[0].disabled
        app.checkbox[0].check().run()
        app.button[0].click().run()
        assert not app.exception and not app.error
        assert client.call_args.kwargs["api_key"] == "offline-test"
        generate.assert_called_once()
        request = generate.call_args.kwargs
        assert request["contents"][0].startswith((entry.parent/"pdf_prompt.txt").read_text("utf8"))
        assert request["contents"][1].inline_data.data == pdf.getvalue()
        assert request["config"].response_json_schema == response_schema()
        assert "support" in request["config"].response_json_schema["properties"]["checks"]["items"]["required"]
        assert len({call.args[0].id for call in screen.call_args_list}) == 37
        assert {call.args[0] for call in validate.call_args_list} == set(CRITERIA)
        data = app.session_state["dashboard"]
        report = download.call_args.args[1]
        assert report == pipeline.markdown(data) == app.session_state["report"]
        assert data["findings"]["T2"]["points"] == 5 and data["findings"]["T2"]["warning"]
        assert data["findings"]["D1"]["points"] == 10
        assert data["quotation_weight"] == 15 and data["sufficient_weight"] == 10
        visible = "\n".join(x.value for x in [*app.text,*app.caption,*app.subheader])
        for item in (pipeline.VERSION,company,"2025",scope,data["coverage"],"補充佐證（報導者）",
                     "補充佐證（納入實體）","GRI-02","差額","AI 判讀：充分",*data["screening"]):
            assert item in report and item in visible, item
        assert data["priorities"]
        assert all(line in report and line in visible for line in data["priorities"])
        app.session_state["analysis_version"] = "old"
        app.run()
        assert "report" not in app.session_state and not app.get("download_button")
        generate.assert_called_once()


def run_regulatory_entry(pdf_bytes, reply):
    """僅攔截外部模型，讓上傳、文件驗證、分析、畫面和下載走正式入口。"""
    import os
    entry = Path(__file__).resolve().parents[1]/"pdf_app.py"
    settings = {"GEMINI_API_KEY":"offline-test","GEMINI_FREE_PDF_ENABLED":"1"}
    with patch.dict(os.environ, settings), patch.object(pipeline.genai,"Client") as client, \
            patch.object(st,"download_button",wraps=st.download_button) as download, \
            patch.object(pipeline,"rule_applicability",wraps=pipeline.rule_applicability) as screen:
        generate = client.return_value.__enter__.return_value.models.generate_content
        generate.return_value.candidates[0].finish_reason = types.FinishReason.STOP
        generate.return_value.text = json.dumps(reply,ensure_ascii=False)
        app = AppTest.from_file(str(entry),default_timeout=60).run()
        app.get("file_uploader")[0].upload("test.pdf",pdf_bytes,"application/pdf").run()
        assert app.button[0].disabled and len(app.checkbox)==1
        app.checkbox[0].check().run()
        assert not app.button[0].disabled and not app.error
        app.button[0].click().run()
        assert not app.error and not app.exception
        generate.assert_called_once()
        assert generate.call_args.kwargs["contents"][1].inline_data.data==pdf_bytes
        data = app.session_state["dashboard"]
        report = download.call_args.args[1]
        assert report==app.session_state["report"]==pipeline.markdown(data)
        visible = "\n".join(x.value for x in [*app.text,*app.caption,*app.subheader])
        assert len(data["screening"])==len({c.args[0].id for c in screen.call_args_list})==37
        for c in screen.call_args_list:
            for key in ("公司","報告年度","上市櫃","所在地","GRI"):
                assert c.args[1].get(key)==data["facts"].get(key)
        for line in [*data["basic"],*data["screening"],data["summary"],*(x[0] for x in data["comparisons"])]:
            assert line in visible and line in report
        return data

def test_reporter_linked_history_and_market_comparison():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont

    company = "測試科技股份有限公司"
    pages = [
        f"關於本報告書本報告書為{company}（股票代號1234）發行的永續報告書，依循全球永續性報告書協會（GRI）發布之2021年版GRI準則及依循上櫃公司編製與申報永續報告書作業辦法。",
        f"本報告書之邊界為{company}，營運區域為台灣母公司、海外子公司。",
        "股票於櫃檯買賣中心掛牌交易（代號：1234）。",
        "本報告書揭露2025年度（2025年1月1日至12月31日）經濟、環境及社會面向的績效資料。",
        "依據ISO 14064-1進行盤查。",
    ]
    pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
    pdf = BytesIO()
    document = Canvas(pdf,pagesize=(1500,600))
    for page in pages:
        document.setFont("MSung-Light",11)
        document.drawString(10,500,page)
        document.showPage()
    document.save()
    reply = dict(type="永續報告書",profile={"年度":dict(value="2025",page=4,quote=pages[3])},
                 summary="數據皆經會計師完成有限確信。",checks=[dict(id="D1",context="依循GRI 2021年版準則")],
                 comparisons=[dict(source="S1",requirement="TW-01",page=1,reason="已發行中文版並完成申報。")])
    data = run_regulatory_entry(pdf.getvalue(),reply)
    facts = data["facts"]
    assert facts["公司"]==company and facts["報告年度"]==2025
    assert facts["推定掛牌"] and facts["上市櫃"]=="上櫃" and facts["所在地"]=="台灣"
    assert facts["GRI"]=="報告編製依據" and "GHG Protocol" not in facts
    assert "OTC-02" in data["comparisons"][0][0] and "並完成申報" not in pipeline.markdown(data)
    assert "有限確信僅涵蓋" in data["summary"]
    for history in ("股票於櫃檯買賣中心掛牌交易（代號：4321）。","本公司已終止上櫃。"):
        other = pipeline.assessment(reply,[pages[0],pages[1],history,*pages[3:]],{})
        assert "上市櫃" not in other["facts"]
    tentative = pipeline.assessment(reply,["公司治理評鑑上櫃公司前5%。",*pages[1:]],{})
    assert "GRI待核" in tentative["facts"] and "GRI" not in tentative["facts"]
    assert "上市櫃" not in tentative["facts"]
    assert all("資訊不足" in x for x in tentative["screening"] if x.startswith("GRI-"))
