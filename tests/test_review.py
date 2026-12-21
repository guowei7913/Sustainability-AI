from pathlib import Path

from streamlit.testing.v1 import AppTest

from sustainability.compliance import analyze, suggestions
from sustainability.screening import screen
from sustainability.search import build


def test_genre_and_profile_counterexamples():
    for text in ("從前有一本永續報告書，描述重大主題。故事中有一隻龍排放100公噸。",
                 "Once upon a time a dragon wrote a sustainability report about water. It saved 30%.",
                 "A sustainability report on waste. The wizard promises a 30% decrease."):
        assert screen([("段落 1",text)])[0] in ("不相關文件","資訊不足或無法判定")
    for text in ("本公司並非上市公司。","本公司曾為上市公司。","供應商為上市公司。",
                 "本公司目前為上市公司之供應商。","假設本公司為上市公司。","本公司為上市公司。本公司不再上市。"):
        assert "上市櫃" not in suggestions(build([("段落 1",text)]))
    assert suggestions(build([("第 3 頁","本公司現為上櫃公司。")]))["上市櫃"] == ("上櫃","第 3 頁","本公司現為上櫃公司")


def test_ambiguous_evidence_and_source_hold():
    confirmed={"GRI":"自願採用","報告年度":"2024","版本比對日":"2025-08-01"}
    db=build([("附錄","範例：報告聯絡信箱：someone@example.org")])
    def result(p, pending=()):
        return next(x for x in analyze(db,p,pending) if x["ID"]=="GRI-05")
    assert result({})["狀態"]=="待人工確認"
    f=result(confirmed)
    assert f["狀態"]=="證據不足" and f["引文"] and f["官方來源"]
    assert result(confirmed,{f["官方來源"]})["狀態"]=="待人工確認"


def test_teacher_flow_replacement_failure_and_recovery():
    app=AppTest.from_file(Path("tests/fixtures/workbench_app.py").resolve(),default_timeout=20).run()
    def click(label):
        next(b for b in app.button if b.label==label).click().run()
        assert not app.exception
    def page(name):
        app.radio[0].set_value(name).run()
        assert not app.exception
    click("載入台灣企業報告示範")
    page("永續分析")
    click("確認條件並查核")
    assert app.session_state["profile"]["GRI"]=="自願採用"
    assert app.session_state["profile"]["版本比對日"]=="2025-08-01"
    page("分析結果")
    click("產生本次報告")
    assert len(app.get("download_button"))==2
    page("首頁")
    click("解析並建立索引")
    assert app.error and "document" not in app.session_state and "profile" not in app.session_state
    page("分析結果")
    assert not app.get("download_button")
    page("首頁")
    click("載入錯誤碳清冊示範")
    assert not app.error
    page("碳盤查")
    assert app.dataframe[0].value.iloc[0]["差異 tCO2e"]=="0.074"
    page("分析結果")
    click("產生本次報告")
    assert len(app.get("download_button"))==2
