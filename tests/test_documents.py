from io import BytesIO
from zipfile import ZipFile

import pytest
import pypdfium2 as pdfium
from docx import Document
from openpyxl import Workbook

from sustainability.catalog import check, sources
from sustainability.documents import extract
from sustainability.public_web import fetch
from sustainability.screening import screen
from sustainability.search import build, search
from sustainability.worker import run


def test_word_positions_and_story():
    doc = Document()
    doc.add_paragraph("從前有隻狐狸，住在森林裡。")
    doc.add_table(1, 1).cell(0, 0).text = "故事"
    f = BytesIO()
    doc.save(f)
    rows = run("file", "永續報告書.docx", f.getvalue())["rows"]
    assert rows[0][0] == "段落 1" and rows[1] == ["表 1 列 1 欄 1", "故事"]
    assert screen(rows)[0] == "不相關文件"


def test_sheet_positions_and_formula():
    book = Workbook()
    book.active.title = "盤查"
    book.active.append(["活動數據", "排放係數", "數量"])
    book.active.append([123, 0.5, "=A2*B2"])
    f = BytesIO()
    book.save(f)
    rows, _ = extract(f.getvalue())
    assert ("盤查!A2", "123") in rows and "盤查!C2" not in dict(rows)
    assert screen(rows)[0] == "碳盤查清冊"


def test_no_ocr():
    doc = pdfium.PdfDocument.new()
    doc.new_page(100, 100)
    f = BytesIO()
    doc.save(f)
    with pytest.raises(ValueError, match="OCR"):
        extract(f.getvalue())


def test_html_and_session_search():
    rows, _ = extract("<meta charset=utf-8><p>組織盤查 Emissions</p><script>hidden</script>".encode(), "text/html")
    first = build(rows)
    assert search(first, "織盤") == rows and search(first, "EMISSIONS") == rows
    assert not search(first, "hidden") and not search(build([]), "盤查")


@pytest.mark.parametrize("text,expected", [
    ("永續報告 廢棄物 排放源 排放係數 100公噸", "資訊不足或無法判定"),
    ("組織溫室氣體盤查報告：本年度組織邊界包含台灣兩廠，合計排放 122 公噸。", "組織型溫室氣體盤查報告"),
    ("本公司永續報告揭露廢棄物減量 20%。", "永續報告書"),
    ("永續報告彙整廢棄物，另附溫室氣體盤查報告與組織邊界，直接排放 23 公噸。", "資訊不足或無法判定"),
])
def test_multisignal(text, expected):
    assert screen([("段落 1", text)])[0] == expected


@pytest.mark.parametrize("url", ["file:///test", "http://127.0.0.1", "http://10.1.1.1",
                                "http://169.254.169.254", "http://[::1]", "http://a:b@example.com"])
def test_destination_policy(url):
    with pytest.raises(ValueError):
        fetch(url)


def test_redirect_policy(monkeypatch):
    from sustainability import public_web as web
    calls = []
    monkeypatch.setattr(web.socket, "getaddrinfo", lambda *a, **kw: [(0, 0, 0, "", ("8.8.8.8", 80))]
                        if a[0] == "example.org" else [(0, 0, 0, "", ("127.0.0.1", 80))])

    class Pool:
        def __init__(self, address, port):
            calls.append(address)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def urlopen(self, *args, **kwargs):
            return self

        status = 302
        headers = {"Location": "http://localhost/"}

        def close(self):
            pass

    monkeypatch.setattr(web.urllib3, "HTTPConnectionPool", Pool)
    with pytest.raises(ValueError, match="非公開"):
        fetch("http://example.org/")
    assert calls == ["8.8.8.8"]


def test_archive_limits():
    f = BytesIO()
    with ZipFile(f, "w") as archive:
        for n in range(3001):
            archive.writestr(str(n), "")
    with pytest.raises(ValueError, match="展開量"):
        extract(f.getvalue())


def test_updates_keep_verified_rules():
    record = sources()[0]
    cache = {}
    old, _ = check(record, cache, lambda *args: {"hash": "old"})
    assert check(record, cache, None)[0] == old
    old["checked"] = "2000-01-01T00:00:00+00:00"

    def unavailable(*args):
        raise ValueError

    assert check(record, cache, unavailable)[0] == old
    new, status = check(record, cache, lambda *args: {"hash": "new"})
    assert "待人工驗證" in status and new["previous"] == "old"
    assert record == sources()[0]



def test_worker_deadline(monkeypatch):
    import subprocess
    from sustainability import worker

    def expired(*args, **kwargs):
        assert kwargs["timeout"] == 30
        raise subprocess.TimeoutExpired("worker", 30)

    monkeypatch.setattr(worker.subprocess, "run", expired)
    with pytest.raises(ValueError, match="30 秒"):
        worker.run("file", "fixture.pdf")


def test_upload_limit(monkeypatch):
    from sustainability import documents
    monkeypatch.setattr(documents, "LIMIT", 4)
    with pytest.raises(ValueError, match="24 MiB"):
        documents.extract(b"12345")
