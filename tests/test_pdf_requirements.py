"""單次回覆的要件判讀、評級換算及輸出一致性（全離線）。"""
import json
from unittest.mock import patch

import pytest
from google.genai import types

from sustainability import pdf_wrapper as app
from sustainability.pdf_checks import CRITERIA
from sustainability.pdf_quality import REQUIREMENTS


def criterion(code, first, second):
    parts = [dict(name=name, state=state, reason=f"{name}的判讀依據", page=1)
             for name,state in zip(REQUIREMENTS[code],(first,second),strict=True)]
    return dict(id=code, criterion=CRITERIA[code], requirements=parts,
                reason="原判說明", quote="未能在本機匹配的引文", page=1)


@pytest.mark.parametrize("first,second,status,points", [
    ("充分揭露","充分揭露","充分",10),
    ("充分揭露","部分揭露","大致充分",7.5),
    ("部分揭露","部分揭露","部分",5),
    ("充分揭露","明示缺失","部分",5),
    ("部分揭露","明示缺失","基本揭露",2.5),
    ("明示缺失","明示缺失","明示缺失",0),
    ("充分揭露","未知","證據不足",None),
    ("未知","明示缺失","證據不足",None),
    ("不適用","部分揭露","部分",5),
    ("不適用","不適用","不適用",None),
])
def test_two_requirement_scale(first,second,status,points):
    row = criterion("D1",first,second)
    row["status"] = "充分"  # 不得蓋過逐要件結果
    data = app.assessment(dict(type="永續報告書",checks=[row]),["封面"],{},require_ids=True)
    item = data["findings"]["D1"]
    assert (item["status"],item["points"]) == (status,points)
    assert data["covered"] == (0 if points is None else 10)
    assert data["applicable"] == (90 if status=="不適用" else 100)
    assert data["matched"] == 0
    report = app.markdown(data)
    assert f"報導期間｜{first}" in report and f"納入實體｜{second}" in report


def test_incomplete_response_cannot_default_to_full_or_zero():
    row = criterion("Q2","充分揭露","充分揭露")
    a,b = row["requirements"]
    for parts in ([],[a],[a,a],[a,dict(b,page=2)],[a,dict(b,reason="")],
                  [a,dict(b,state="無")],[a,dict(b,name="其他")]):
        rows = [dict(row,requirements=parts,status="充分"),
                dict(id="E1",criterion=CRITERIA["E1"],status="充分")]
        data = app.assessment(dict(type="永續報告書",checks=rows),["封面"],{})
        assert data["covered"] == 0 and data["score"] is None
        for code in ("Q2","E1"):
            assert data["findings"][code]["status"] == "證據不足"


def test_single_structured_reply_reaches_dashboard_and_markdown():
    rows = [criterion(code,"充分揭露","充分揭露") for code in CRITERIA]
    rows[2]["requirements"][1]["state"] = "部分揭露"
    rows[9]["requirements"][0]["reason"] = "取水目標降低2%，實績增加1%。"
    rows[9]["requirements"][1]["reason"] = "已說明產量因素及回收設備改善時程。"
    rows[9]["review"] = "當年未達｜取水強度未達標。"
    with patch.object(app,"pages",return_value=["封面"]),patch.object(app.genai,"Client") as client:
        generate = client.return_value.__enter__.return_value.models.generate_content
        generate.return_value.candidates[0].finish_reason = types.FinishReason.STOP
        generate.return_value.text = json.dumps(dict(type="永續報告書",checks=rows))
        data = {}
        output = app.analyze_pdf(b"fixture","offline",dashboard=data)
        generate.assert_called_once()
        args = generate.call_args.kwargs
        schema = args["config"].response_json_schema["properties"]["checks"]["items"]
        assert "requirements" in schema["required"] and "status" not in schema["required"]
        prompt = json.loads(args["contents"][0].splitlines()[-1])
        assert prompt["必要揭露要件"] == REQUIREMENTS
    assert len(REQUIREMENTS)==12 and all(len(pair)==2 for pair in REQUIREMENTS.values())
    assert data["findings"]["T2"]["points"] == 5
    assert data["categories"][1][1] == 87.5 and data["earned"] == 96.25
    assert data["covered"] == 100 and data["matched"] == 0
    assert len(data["screening"]) == 37
    assert app.markdown(data) == output
    assert "排放量與單位｜部分揭露（PDF 第 1 頁）" in output
    assert all(part["reason"] in output for row in rows for part in row["requirements"])
