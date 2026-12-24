"""抽換公司與數值，重現報告邊界、要件引文及同頁表格核對。"""
from unittest.mock import patch

import pytest

from sustainability import pdf_wrapper as w
from sustainability.pdf_evidence import emission_baseline, short_support
from sustainability.pdf_quality import missing_facets
from sustainability.pdf_rules import report_facts


def test_verified_support_is_shared_by_report_and_dashboard():
    company = "測試金融控股股份有限公司"
    scope = "涵蓋測試金控暨旗下2家主要子公司：甲銀行、乙保險，簡稱測試金控，並以國內外營運活動作為本報告書之範疇，涵蓋2025年營業收入比率為83.15%。"
    base = "以2020年範疇一、二合計排放量52,120為基準"
    target = "至2030年範疇一、二排放較2020年減42%"
    measures = "持續增加採購綠電，更新節能燈具及耗能設備"
    governance = "年度執行計畫及成果報告須經公司治理及永續委員會審議後，向上提報至董事會。"
    pages = [
        "報告範疇本報告書財務數據與"+company+"（以下簡稱本公司）合併財報數據邊界一致，環境與社會面向資訊則"+scope+
        "本報告書揭露期間為2025年度（全年）。本報告書依循GRI及臺灣證券交易所「上市公司編製與申報永續報告書作業辦法」規範進行揭露。",
        "公司簡介"+company+"（以下簡稱測試金控）公司沿革測試金控掛牌上市。",
        base+"。較2020年基準年排放量52,120噸CO2e減15%。"+target,
        measures+"。2025年合計使用綠電（外購）520萬度，再生能源使用占用電總量15%。",
        governance+"每半年金控向董事會報告執行情形。",
        "2025年運作情形召開次數平均出席率（%）公司治理及永續委員會負責監督公司風險5 91.2",
    ]
    def check(code, pairs):
        req = [dict(name=name,page=page,quote=quote,state="充分揭露",reason=reason)
               for name,(page,quote,reason) in zip(w.REQUIREMENTS[code],pairs)]
        return dict(id=code,requirements=req,page=req[0]["page"],quote=req[0]["quote"],
                    reason="已說明執行內容與成果",review="已比對執行紀錄")
    rows = [
        check("T1",[(3,base,"以2020年為基期"),(3,target,"目標期限與減量")]),
        check("E2",[(4,measures,"措施"),(4,"2025年合計共使用綠電（外購）520萬度，再生能源使用占用電總量15%。","綠電占比")]),
        check("G2",[(6,"公司治理及永續委員會召開5次，平均出席率91.2%。","會議"),(5,governance,"定期提報")]),
    ]
    profile = {"邊界":dict(value=scope.replace("簡稱測試金控，",""),page=1,quote=scope)}
    data = {}
    output = w.render(dict(type="永續報告書",profile=profile,checks=rows),pages,{},dashboard=data,require_ids=True)
    assert w.markdown(data)==output
    assert "83.15%" in data["profile"]["邊界"] and "未獨立核實" not in data["profile"]["邊界"]
    assert data["facts"]["公司"]==company and data["facts"]["推定掛牌"]
    assert data["covered"]==data["earned"]==data["sufficient_weight"]==27.5
    assert "基期年份不等同" not in output and "52,120噸CO2e" in output
    for key in ("G2","T1","E2"):
        assert data["findings"][key]["sufficient"] and not data["findings"][key]["verified_missing"]
    assert "PDF 第 6 頁 另有原文佐證" in output and "PDF 第 4 頁 另有原文佐證" in output
    for text in ("本公司已終止上市。","本公司已轉上櫃。"):
        facts,_ = report_facts(list(map(w.normalize,pages+[text])),2025,data["profile"])
        assert not facts.get("上市櫃")


def test_no_borrowed_baseline_or_neighboring_committee():
    base = "以2020年範疇一、二合計排放量52,120為基準"
    assert not emission_baseline(base,base+"。2021年基準年排放量52,120噸CO2e")
    assert not emission_baseline(base,base+"。2020年基準年排放量52,120.5噸CO2e")
    quote = "公司治理委員會召開6次，平均出席率95%。"
    page = "2025年運作情形召開次數平均出席率(%)公司治理委員會負責監督5 90審計委員會負責審查6 95"
    assert not short_support("G2",dict(page=1,quote=quote),[page],2025)
    assert "執行措施" in missing_facets("E2",["預計更新節能設備"],"")
    assert "後續追蹤" in missing_facets("G2",["每半年尚未向董事會報告執行情形"],"")
    assert "執行紀錄" in missing_facets("G2",["每半年向董事會報告執行情形"],"")


def test_privacy_blocks_before_client_creation():
    with patch.object(w.genai,"Client") as client, patch.object(w,"pages",return_value=["公開報告 聯絡人：王小明"]):
        with pytest.raises(ValueError,match="未送至"):
            w.analyze_pdf(b"offline","offline")
        client.assert_not_called()
    with pytest.raises(ValueError,match="未送至"):
        w.check_upload_privacy(["私人信箱：person@example.org"])
    w.check_upload_privacy(["public@example.org","聯絡人：永續發展部 公司名稱：範例股份有限公司",
                            "公司地址：臺北市信義區。客服專線：0912-345-678。ESG@company.example"])
    w.check_upload_privacy(["年度報告：發電量 12,400 度"])


def test_baseline_unit_scope_and_period_are_not_interchangeable():
    from sustainability.pdf_evidence import repeated_baseline

    q = "以2020年範疇一、二合計排放量52,120為基準"
    full = q.replace("為基準"," tCO2e為基準")
    assert emission_baseline(q,w.normalize(q+"。2020年基準年排放量52,120 tCO₂e"))
    assert not emission_baseline(q,q+"。範疇三2020年基準年排放量52,120噸CO2e")
    assert repeated_baseline(q,[q,full]) == (2,full)
    for other in ("子公司"+full,full.replace("2020","2021"),full.replace("一、二","三"),
                  full.replace(" tCO2e"," kgCO2e"),full.replace(" tCO2e"," tCO2e/人")):
        assert not repeated_baseline(q,[q,other])
    assert not repeated_baseline(q,[q,full,full])


def test_do_not_apply_future_interim_status_to_other_targets():
    check = {"T2":"人均碳排，2026 年目標減少 1%"}
    for text in ("2025年人均碳排未達2025年目標。","公司碳排放目標未達標。"):
        assert w._current_period(text,check)==text
    assert "期中進度" in w._current_period("人均碳排未達2026年目標。",check)
    assert not missing_facets("E2",["已汰換設備，實際節電15萬度。明年預計安裝太陽能板。"],"")
    assert "量化實績" in missing_facets("E2",["已汰換設備。明年預計節電15萬度。"],"")


def test_unverified_noncompliance_is_not_a_legal_conclusion():
    reply = dict(type="永續報告書",checks=[],comparisons=[
        dict(source="S1",requirement="TW-01",reason="未找到資料，違反作業辦法。")])
    data = {}
    out = w.render(reply,["報告書"],{},dashboard=data)
    assert "尚未證實違規" in out and "來源與條次尚待核對" in out
    assert out==w.markdown(data)
