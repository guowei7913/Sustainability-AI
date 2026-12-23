"""離線驗證完整 PDF 邊界及 SDK 的分段上傳、引用和清理。"""
import hashlib
import json
from io import BytesIO
from unittest.mock import MagicMock

import pytest
from google.genai import _api_client, types
from reportlab.pdfgen.canvas import Canvas

from sustainability import pdf_wrapper as pdf


def document(size=None, count=1):
    out = BytesIO()
    canvas = Canvas(out)
    for i in range(count):
        canvas.drawString(20, 100, f"page {i+1}")
        canvas.showPage()
    canvas.save()
    raw = out.getvalue()
    if size is None:
        return raw
    # 在交叉參照表後填入空白，保留頁面、偏移量與 EOF。
    pos = raw.rindex(b"startxref")
    return raw[:pos] + b" " * (size-len(raw)-1) + b"\n" + raw[pos:]


def test_pdf_limits():
    with pytest.raises(ValueError, match="50 MB"):
        pdf.pages(b"%PDF-" + bytes(50_000_001-5))
    with pytest.raises(ValueError, match="格式"):
        pdf.pages(b"not a pdf")
    with pytest.raises(ValueError, match="500"):
        pdf.pages(document(count=501))
    client = MagicMock()
    data = document(24 * 1024**2)
    with pdf._pdf_part(client, data) as part:
        assert part.inline_data.data == data
    client.files.upload.assert_not_called()


def test_maximum_pdf_wire(monkeypatch):
    http = _api_client.httpx or _api_client.httpx2
    data = document(50_000_000, 500)
    received = hashlib.sha256()
    calls = []
    offsets = []
    name = "files/offline"
    uri = "https://generativelanguage.googleapis.com/v1beta/" + name

    def send(self, request, **kwargs):
        cmd = request.headers.get("x-goog-upload-command", "")
        assert request.extensions["timeout"]["read"] == 90
        if cmd == "start":
            calls.append("start")
            assert int(request.headers["x-goog-upload-header-content-length"]) == len(data)
            return http.Response(200, headers={"x-goog-upload-url":uri},json={},request=request)
        if cmd.startswith("upload"):
            offsets.append(int(request.headers["x-goog-upload-offset"]))
            received.update(request.content)
            done = "finalize" in cmd
            payload = {"file":dict(name=name, uri=uri, mimeType="application/pdf",
                                   state="ACTIVE", sizeBytes=str(len(data)))} if done else {}
            return http.Response(200, headers={"x-goog-upload-status":"final" if done else "active"},
                                 json=payload, request=request)
        if request.method == "DELETE":
            calls.append("delete")
            assert request.url.path.endswith(name)
            return http.Response(200, json={}, request=request)
        calls.append("generate")
        body = json.loads(request.content)
        assert len(request.content) < 100_000
        reference = types.FileData.model_validate(body["contents"][0]["parts"][1]["fileData"])
        assert reference.file_uri == uri and reference.mime_type == "application/pdf"
        assert body["generationConfig"]["maxOutputTokens"] == 16384
        assert pdf.MODEL in request.url.path
        part = {"text":json.dumps({"type":"不相關"})}
        return http.Response(200,json={"candidates":[{"finishReason":"STOP","content":{"parts":[part]}}]},
                             request=request)

    monkeypatch.setattr(http.Client, "send", send)
    assert "不相關" in pdf.analyze_pdf(data,"offline-test")
    assert calls == ["start","generate","delete"]
    assert offsets == list(range(0,len(data),8*1024**2))
    assert received.digest() == hashlib.sha256(data).digest()


@pytest.mark.parametrize("scenario,tag", [
    ("processing","TIMEOUT"), ("failed","UPLOAD"), ("short","UPLOAD"), ("generation","TIMEOUT"),
])
def test_remote_cleanup(monkeypatch, caplog, scenario, tag):
    data = document(24 * 1024**2 + 1)
    client = MagicMock()
    monkeypatch.setattr(pdf.genai, "Client", lambda **kw: client)
    monkeypatch.setattr(pdf, "sleep", lambda seconds: None)
    api = client.__enter__.return_value
    remote = types.File(name="files/private-test",uri="https://example.org/private-test",
                        state="PROCESSING",mime_type="application/pdf",size_bytes=len(data))
    api.files.upload.return_value = remote
    api.files.get.return_value = remote.model_copy(update={
        "state": {"processing":types.FileState.PROCESSING, "failed":types.FileState.FAILED}
                 .get(scenario,types.FileState.ACTIVE),
        "size_bytes":len(data)-int(scenario=="short")})
    api.models.generate_content.side_effect = TimeoutError
    if scenario == "generation":
        api.files.delete.side_effect = RuntimeError("private-test")
    with pytest.raises(ValueError, match=tag):
        pdf.analyze_pdf(data,"offline-test")
    assert api.files.upload.call_args.kwargs["file"].closed
    api.files.delete.assert_called_once_with(name=remote.name)
    assert api.models.generate_content.call_count == int(scenario=="generation")
    assert "private-test" not in caplog.text
