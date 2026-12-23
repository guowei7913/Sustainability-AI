"""以離線傳輸測試實際 SDK 的錯誤轉換與遮蔽。"""
import json

import pytest
from google.genai import _api_client

from sustainability import pdf_wrapper as wrapper


@pytest.mark.parametrize("status,reason,body,tag", [
    (400, None, "API key not valid", "AUTH"),
    (400, None, "Invalid response_json_schema", "REQUEST_SCHEMA"),
    (429, None, "", "HTTP429"),
    (503, None, "", "HTTP503"),
    (None, None, "", "TIMEOUT"),
    (200, "MAX_TOKENS", "{", "TRUNCATED"),
    (200, "SAFETY", "", "INCOMPLETE"),
    (200, None, "", "NO_RESULT"),
    (200, "STOP", "", "EMPTY"),
    (200, "STOP", "{", "JSON"),
    (200, "STOP", '{"type":"永續報告書","checks":{}}', "SCHEMA"),
    (200, "STOP", '{"type":"永續報告書","checks":[]}', "INTERNAL"),
])
def test_offline_failure(monkeypatch, caplog, status, reason, body, tag):
    http = _api_client.httpx or _api_client.httpx2
    sent = []

    def send(self, request, **kwargs):
        sent.append(True)
        assert request.headers["x-goog-api-key"] == "private-test-key"
        assert request.extensions["timeout"]["read"] == 90
        assert json.loads(request.content)["generationConfig"]["maxOutputTokens"] == 16384
        if status is None:
            raise http.ReadTimeout("private-test-timeout")
        if status != 200:
            payload = {"error":{"code":status,"message":body+" private-test-error"}}
        else:
            if tag == "JSON":
                body_text = body+"private-test-quote"
            else:
                body_text = body
            candidate = {"finishReason":reason,"content":{"parts":[{"text":body_text}]}}
            payload = {"candidates":[candidate] if reason else [],
                       "usageMetadata":{"candidatesTokenCount":123}}
        return http.Response(status, json=payload, request=request)

    def broken_render(*args, **kwargs):
        raise RuntimeError("private-test-detail")

    monkeypatch.setattr(http.Client, "send", send)
    monkeypatch.setattr(wrapper, "pages", lambda data: ["private-test-page"])
    monkeypatch.setattr(wrapper, "render", broken_render)
    with pytest.raises(ValueError) as err:
        wrapper.analyze_pdf(b"private-test-pdf", "private-test-key")
    assert sent == [True]
    assert f"（{tag}）" in str(err.value) and f"PDF failure {tag} " in caplog.text
    assert "private-test" not in str(err.value) + caplog.text
    if status == 200:
        assert "candidates_token_count': 123" in caplog.text
        assert (reason or "UNKNOWN") in caplog.text
