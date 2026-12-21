from decimal import Decimal
from io import BytesIO

import pypdfium2 as pdfium
import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest
from pathlib import Path

from sustainability.compliance import analyze
from sustainability.interface import extended_template
from sustainability.inventory import calculate, fuel_gases, CUSTOM
from sustainability.provider import reserve_call
from sustainability.reports import export, snapshot
from sustainability.search import build


def activity(code="US-DIESEL2", unit="galUS"):
    return {"憑證編號":"01","排放源":"固定設備","組織邊界":"甲廠","地區":"美國","年度":"2024",
            "Scope":"1","方法":"固定燃燒","排放係數代碼":code,"活動數據":"1000","活動單位":unit,"GWP版本":"AR5"}


@pytest.mark.parametrize("code,unit,expected",[
    ("US-DIESEL2","galUS","10.24268"),("US-GASOLINE","galUS","8.81184"),
    ("US-NATGAS","scf","0.05449534")])
def test_stationary_fuels(code,unit,expected):
    row=activity(code,unit)
    assert calculate(row)[0] == Decimal(expected)
    gas=fuel_gases(row)
    assert calculate(row)[0]*1000 == gas["CO2 kg"]+28*gas["CH4 kg"]+265*gas["N2O kg"]
    if unit=="galUS":
        assert calculate(row|{"活動數據":"3785.411784","活動單位":"L"})[0]==Decimal(expected)
    for wrong in ({"地區":"台灣"},{"方法":"移動燃燒"},{"GWP版本":"AR6"},{"年度":"2025"}):
        with pytest.raises(ValueError):
            calculate(row|wrong)


@pytest.mark.parametrize("code,expected",[("R32-AR5","0.677"),("R410A-AR5","1.924")])
def test_actual_leaked_mass(code,expected):
    assert calculate(activity(code,"kg")|{"活動數據":"1","方法":"直接逸散"})[0]==Decimal(expected)


def test_custom_factor_provenance_and_units():
    row=activity("CUSTOM-CO2e","L")|dict(zip(CUSTOM,["2.5","L","美國","2024","課堂係數說明 A",
                                                       "固定燃燒","1","AR5"]))
    value,source,formula=calculate(row)
    assert value==Decimal("2.5") and source=="課堂係數說明 A" and "未驗證" in formula
    for wrong in ({"係數地區":"其他"},{"係數GWP基準":"AR6"},{"係數來源":""},{"係數分母":"kg"}):
        with pytest.raises(ValueError):
            calculate(row|wrong)
    sheet=load_workbook(BytesIO(extended_template()))["盤查"]
    assert tuple(c.value for c in sheet[1][13:])==CUSTOM


def test_formal_exports():
    db=build([("第 2 頁","本報告書報導期間。本報告書期間為 2024 年 1 月 1 日至 2024 年 12 月 31 日，每年定期編製報告。")])
    profile={"報告年度":"2024","版本比對日":"2025-08-01","GRI":"自願採用"}
    findings=analyze(db,profile)
    carbon=[{"位置":"盤查!A2:M2","排放源":"=1+1","重算 tCO2e":"0.474","差異 tCO2e":"0.074",
             "原報值":"400","原報單位":"kgCO2e"}]
    report=snapshot(("教學報告","永續報告書",{},[],db),profile,findings,carbon,{"台灣 / Scope 2":"0.474"})
    pdf,xlsx=export(report)
    with pdfium.PdfDocument(pdf) as doc:
        texts=[page.get_textpage().get_text_bounded() for page in doc]
        assert len(texts)>1 and all(f"第 {i} 頁" in text for i,text in enumerate(texts,1))
        joined="".join(texts)
        assert all(s in joined for s in ("教學報告","GRI-03","每年定期編製","0.474","第 2 頁"))
    book=load_workbook(BytesIO(xlsx))
    assert book["查核結果"].max_row==38 and book["引文"].max_row>1
    assert book["排放明細"]["B2"].data_type=="s" and book["排放明細"]["B2"].value=="=1+1"
    ws=book["差異公式"]
    assert ws["D2"].value=="=B2-C2" and ws["B2"].value-ws["C2"].value==pytest.approx(.074)
    assert all(sheet.auto_filter.ref for sheet in book)


def test_global_budget(monkeypatch):
    import sustainability.provider as providers
    from collections import deque
    monkeypatch.setattr(providers,"_daily_calls",deque())
    for _ in range(20):
        reserve_call()
    with pytest.raises(ValueError,match="全站"):
        reserve_call()


def test_demo_export_and_clear():
    app=AppTest.from_file(Path("tests/fixtures/workbench_app.py").resolve(),default_timeout=20).run()
    next(b for b in app.button if b.label=="載入台灣企業報告示範").click().run()
    assert app.session_state["document"][1]=="永續報告書"
    app.radio[0].set_value("分析結果").run()
    next(b for b in app.button if b.label=="產生本次報告").click().run()
    assert not app.exception and len(app.get("download_button"))==2
    next(b for b in app.button if b.label=="清除資料並重新開始").click().run()
    assert "document" not in app.session_state and "profile" not in app.session_state
