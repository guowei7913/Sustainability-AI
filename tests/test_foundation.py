import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from sustainability.classification import classify
from sustainability.knowledge import initialize
from sustainability.parsing import normalize_text


@pytest.mark.parametrize(("text", "label"), [
    (" ", "缺少文字"),
    ("永續報告書列出重大主題", "永續報告書候選"),
    ("活動數據搭配排放係數", "碳盤查文件候選"),
    ("重大主題", "需人工判讀"),
    ("永續報告書重大主題涉及活動數據與排放係數", "需人工判讀"),
])
def test_screen(text, label):
    result = classify(text)
    assert result.label == label
    assert all(term in text for term in result.evidence)


def test_story():
    story = Path(__file__).with_name("fixtures").joinpath("story.txt").read_text("utf-8")
    assert classify(story).label == "未辨識到相關內容，停止分析"


def test_text():
    assert normalize_text(" 甲\r\n乙\r丙 ") == "甲\n乙\n丙"


def test_fts():
    with closing(sqlite3.connect(":memory:")) as db:
        initialize(db)
        assert db.execute("SELECT count(*) FROM regulation_versions").fetchone() == (0,)
        db.execute("INSERT INTO regulation_versions(body) VALUES (?)", ("testfixture",))
        initialize(db)
        rows = db.execute("SELECT body FROM regulation_versions WHERE regulation_versions MATCH ?",
                          ("testfixture",)).fetchall()
        assert rows == [("testfixture",)]


def test_workbench():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "tests/fixtures/workbench_app.py")).run()
    app.text_area[0].set_value("活動數據搭配排放係數")
    next(b for b in app.button if b.label=="辨識片段").click().run()
    assert any("碳盤查文件候選" in item.value for item in app.markdown)
    for section in app.radio[0].options:
        app.radio[0].set_value(section).run()
        assert not app.exception
        assert section == app.title[-1].value or any(t.value == section for t in app.title)
        assert app.caption and any(c.value for c in app.caption)
