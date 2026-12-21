import hashlib
import json
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import pytest

from sustainability import provider
from sustainability.compliance import analyze
from sustainability.search import build


@pytest.fixture
def demo(monkeypatch):
    for key in ("GEMINI_MODEL", "GEMINI_API_KEY", "GEMINI_TW_FREE_DEMO", "GEMINI_INVITE_HASHES"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(provider, "_daily_calls", provider.deque())
    settings = {"GEMINI_API_KEY": "test-only", "GEMINI_TW_FREE_DEMO": "1",
                "GEMINI_INVITE_HASHES": hashlib.sha256(b"fixture").hexdigest()}
    model = provider.GeminiProvider(settings, authorized=True)
    profile = {"GRI": "自願採用", "報告年度": "2024", "版本比對日": "2025-08-01"}
    db = build([*provider.PUBLIC_DEMO, ("附件", "報導期間含私人文字")])
    try:
        row = next(r for r in analyze(db, profile) if r["ID"] == "GRI-03")
    finally:
        db.close()
    return model, row, {"invite": "fixture", "eligible": True, "consent": True}


def response():
    return {"id": "GRI-03",
            "analysis": {"text": "引文同時交代起訖日與編製頻率。", "evidence_ids": ["E2"]},
            "recommendation": {"text": "建議在報告摘要保留完整期間及頻率，以利回查。", "evidence_ids": ["E2"]}}


def test_grounded_semantic_roundtrip(demo):
    model, row, access = demo
    body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(response())}]}}]}
    state = {}
    with patch.object(provider, "build_opener") as transport:
        transport.return_value.open.return_value = BytesIO(json.dumps(body).encode())
        result = model.review(row, state, **access)
        assert result == [(response()[k]["text"], [provider.PUBLIC_DEMO[1]]) for k in ("analysis", "recommendation")]
        assert model.review(row, state, **access) == result
        call = transport.return_value.open.call_args
        packet = json.loads(json.loads(call.args[0].data)["contents"][0]["parts"][0]["text"])
        assert packet["evidence"] == {"E2": provider.PUBLIC_DEMO[1][1]}
        assert set(packet) == {"id", "method", "evidence"}
        assert state["calls"] == transport.call_count == 1
        assert row["狀態"] == "符合"


@pytest.mark.parametrize("change", ["invite", "eligible", "consent", "key", "enabled", "authorized",
                                     "私人引文", "規則暫停", "工作階段額度", "全站額度"])
def test_review_fails_closed(demo, change):
    model, row, access = demo
    state = {}
    if change in access:
        access[change] = "wrong" if change == "invite" else False
    elif change in ("key", "enabled", "authorized"):
        setattr(model, change, False)
    elif change == "私人引文":
        row["引文"] = [("第 2 頁", provider.PUBLIC_DEMO[1][1] + "私人附註")]
    elif change == "規則暫停":
        row["可選取引文"] = False
    elif change == "工作階段額度":
        state["calls"] = 5
    else:
        for _ in range(20):
            provider.reserve_call()
    with patch.object(provider, "build_opener") as transport, pytest.raises(ValueError, match="離線"):
        try:
            model.review(row, state, **access)
        finally:
            transport.assert_not_called()


@pytest.mark.parametrize("bad", ["錯誤規則", "錯誤引文", "缺少引文", "正文偽造", "棄答", "格式錯誤", "429", "逾時"])
def test_unverified_reviews_never_cached(demo, bad):
    model, row, access = demo
    reply = response()
    if bad == "錯誤規則":
        reply["id"] = "GRI-04"
    elif bad == "錯誤引文":
        reply["recommendation"]["evidence_ids"] = ["E3"]
    elif bad == "缺少引文":
        reply["analysis"]["evidence_ids"] = []
    elif bad == "正文偽造":
        reply["analysis"]["text"] = "依據 E99"
    elif bad == "棄答":
        reply["analysis"] = None
    state = {}
    with patch.object(provider, "build_opener") as transport:
        opening = transport.return_value.open
        if bad in ("逾時", "429"):
            opening.side_effect = TimeoutError() if bad == "逾時" else HTTPError("", 429, "", {}, None)
        else:
            part = {"text": json.dumps(reply) if bad != "格式錯誤" else "invalid"}
            opening.return_value = BytesIO(json.dumps({"candidates": [
                {"finishReason": "STOP", "content": {"parts": [part]}}]}).encode())
        with pytest.raises(ValueError, match="離線"):
            model.review(row, state, **access)
        assert not state["reviews"] and state["calls"] == opening.call_count == 1


def test_demo_workbench_requires_explicit_submission(demo, monkeypatch):
    from streamlit.testing.v1 import AppTest

    model, _, _ = demo
    monkeypatch.setenv("GEMINI_API_KEY", model.key)
    monkeypatch.setenv("GEMINI_TW_FREE_DEMO", "1")
    monkeypatch.setenv("GEMINI_INVITE_HASHES", model.invites[0])
    with patch.object(provider, "build_opener") as transport:
        app = AppTest.from_file(Path("tests/fixtures/workbench_app.py").resolve(), default_timeout=15).run()
        next(b for b in app.button if b.label == "載入台灣企業報告示範").click().run()
        app.radio[0].set_value("永續分析").run()
        selector = next(s for s in app.selectbox if s.label == "查看原文及查核方法")
        findings = analyze(app.session_state["document"][-1], app.session_state["profile"])
        selector.set_value(next(r for r in findings if r["ID"] == "GRI-03")).run()

        def send():
            return next(b for b in app.button if b.label == "送出本次語意分析")
        send().click().run()
        transport.assert_not_called()
        assert any("資格" in m.value for m in app.info)
        next(t for t in app.text_input if t.label == "個人邀請碼").set_value("fixture")
        for box in app.checkbox:
            box.check()
        payload = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(response())}]}}]}
        transport.return_value.open.return_value = BytesIO(json.dumps(payload).encode())
        send().click().run()
        assert not app.exception and transport.call_count == 1
        assert any(t.value == response()["recommendation"]["text"] for t in app.text)
