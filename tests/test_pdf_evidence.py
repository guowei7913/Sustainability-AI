from unittest.mock import patch

import pytest
from google.genai import types

from sustainability.pdf_checks import CRITERIA
from sustainability.pdf_evidence import response_schema
from sustainability.pdf_wrapper import analyze_pdf, verify_assessment, markdown


QUOTE = "2025年納入母公司與合併子公司"


def evaluate(**evidence):
    row = dict(id="D1",criterion=CRITERIA["D1"],status="充分",
               reason="載明年度與合併範圍",basis=QUOTE,consistency="對照合併財報附註，子公司名單一致",
               review="第2頁附註逐一核對，母公司及合併子公司均列入",
               advice="財務部應逐年核對合併名單與報導據點，列示新增或排除原因。")
    row.update(evidence)
    data = verify_assessment({"type":"永續報告書","checks":[row]},["封面",QUOTE,"附錄"],{},require_ids=True)
    output = markdown(data)
    assert len(data["findings"]) == 12
    assert data["findings"]["D1"]["citation"] in output
    return data, output


@pytest.mark.parametrize("evidence",[
    {"page":"2","quote":QUOTE}, {"page":"第 2 頁","quote":QUOTE},
    {"pages":[1,"2"],"quote":QUOTE}, {"page":"1–3","quote":QUOTE},
    {"evidence":{"pdf_page":"2","excerpt":QUOTE}},
    {"evidence":[{"page":1,"text":"封面"},{"page_number":2,"text":QUOTE}]},
    {"page_range":{"start":1,"end":2},"quote":QUOTE},
])
def test_structured_pages(evidence):
    data, report = evaluate(**evidence)
    assert data["covered"] == data["matched"] == 10
    assert "PDF 第 2 頁，逐字相符" in report


@pytest.mark.parametrize("evidence,notice",[
    ({"page":0,"quote":QUOTE},"超出範圍"),
    ({"page":"2-4","quote":QUOTE},"超出範圍"),
    ({"printed_page":2,"quote":QUOTE},"印刷頁碼"),
    ({"quote":QUOTE},"缺少 PDF"),
    ({"page":1},"未提供逐字引文"),
])
def test_no_credit_for_missing_or_invalid_evidence(evidence,notice):
    data, report = evaluate(**evidence)
    assert data["covered"] == data["matched"] == 0
    assert notice in report and "財務部應逐年核對" in report


def test_prose_reference_never_becomes_verified(caplog):
    data, report = evaluate(consistency="與第1至2頁及第2、3頁的名單一致")
    assert data["covered"] == 10 and data["matched"] == 0
    assert "說明提及第 1、2、3 頁，未獨立核實" in report
    assert "no_quote" in caplog.text and QUOTE not in caplog.text


def test_provisional_and_review_gates():
    data, report = evaluate(page=2,quote="圖表摘述：2025年合併範圍為母公司及子公司")
    assert data["earned"] == 10 and data["matched"] == 0
    assert "缺口檢視" in report and "改善建議：財務部" in report
    data, report = evaluate(page=2,quote=QUOTE,review="第2頁未說明排除之子公司對邊界的影響")
    assert data["covered"] == 0 and "未說明排除" in report


def test_schema_sent_and_all_rows_render_without_network():
    schema = response_schema()
    assert {"page","quote","review","advice"} <= set(schema["properties"]["checks"]["items"]["required"])
    import json
    reply = {"type":"永續報告書","summary":"報導期間自2025年1月至12月，邊界涵蓋臺灣母公司及全球主要子公司，並經會計師進行有限確信。",
             "checks":[dict(id=k,criterion=v,status="證據不足",page=None,quote="") for k,v in CRITERIA.items()]}
    data = {}
    with patch("sustainability.pdf_wrapper.pages",return_value=["封面"]),patch("sustainability.pdf_wrapper.genai.Client") as client:
        generate = client.return_value.__enter__.return_value.models.generate_content
        generate.return_value.candidates[0].finish_reason = types.FinishReason.STOP
        generate.return_value.text = json.dumps(reply)
        report = analyze_pdf(b"fixture","local-test",dashboard=data)
        assert generate.call_args.kwargs["config"].response_json_schema == schema
    assert data["profile"]["邊界"] == "臺灣母公司及全球主要子公司（AI 辨識，未獨立核實）"
    assert data["profile"]["邊界"] in report and len(data["findings"]) == 12
    assert data["covered"] == 0
