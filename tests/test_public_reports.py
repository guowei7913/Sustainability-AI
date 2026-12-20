"""預設讀取本機驗收快照；PUBLIC_REPORTS_LIVE=1 可在新環境取得原件。"""
import json
import os
from pathlib import Path

import pytest

from sustainability.compliance import analyze
from sustainability.inventory import audit, disclosed_subtotals
from sustainability.screening import screen
from sustainability.search import build
from sustainability.worker import run

BASE = "https://cdn-dynmedia-1.microsoft.com/is/content/microsoftcorp/microsoft/msc/documents/presentations/CSR/"
URLS = {"tw":"https://www.uk.com.tw/v_comm/inc/download_file.asp?fid=42211&re_id=2174",
        "ms":BASE+"Microsoft-2024-Environmental-Sustainability-Report.pdf",
        "fact":BASE+"2024-Environmental-Sustainability-Report-Data-Fact.pdf"}


@pytest.mark.parametrize("name",list(URLS))
def test_public_report(name):
    path=Path("private/v03")/(name+".json")
    if path.exists():
        doc=json.loads(path.read_text("utf-8"))
    elif os.getenv("PUBLIC_REPORTS_LIVE")=="1":
        doc=run("url",URLS[name])
    else:
        pytest.skip("需要公開原件或啟用 PUBLIC_REPORTS_LIVE")
    assert doc["source"]==URLS[name]
    assert screen(doc["rows"])[0] == {"tw":"永續報告書","ms":"永續報告書","fact":"環境與排放揭露資料表"}[name]
    db=build(doc["rows"])
    originals=dict(doc["rows"])
    if name=="fact":
        actual=next(r for r in disclosed_subtotals(db) if r["年度"]=="FY23")
        assert (actual["位置"], actual["Scope 1"], actual["Scope 2 市場法"],actual["揭露小計"],actual["差異"])==(
            "第 3 頁",144960,393134,538094,0)
        assert audit(db)==([], {})
        return
    # 採用情境用於驗證規則及索引，並非聲稱企業負有採用義務。
    p={"GRI":"自願採用","報告年度":"2024","版本比對日":"2025-08-01"} if name=="tw" else {
        "GHG Protocol":"自願採用","盤查年度":"2023","組織邊界":"企業報告情境"}
    items={r["ID"]:r for r in analyze(db,p)}
    row=items["GRI-03" if name=="tw" else "GHG-02"]
    assert all(q in originals[loc] for loc,q in row["引文"])
    if name=="tw":
        assert row["狀態"]=="符合" and any(loc=="第 4 頁" and "每年定期編製" in q for loc,q in row["引文"])
    else:
        assert row["狀態"]=="證據不足" and any(loc=="第 11 頁" and "Scope 1 and 2" in q for loc,q in row["引文"])
