"""離線驗證逐要件審查、口徑提示與公司資格初篩。"""
from sustainability.pdf_checks import CRITERIA, normalize, check_claim
from sustainability.pdf_evidence import response_schema
from sustainability.pdf_metrics import category_totals, verify_totals
from sustainability.pdf_quality import REQUIREMENTS
from sustainability.pdf_wrapper import render, markdown


def test_late_issuer_direct_evidence_does_not_merge_boundaries():
    intro = ("關於本報告書歡迎閱讀範例股份有限公司（簡稱範例）。"
             "本報告書之報導期間與合併財務報表一致，為2025年1月1日至2025年12月31日。"
             "本報告書以範例股份有限公司為主體編製，永續績效揭露範圍以臺灣營運據點為限，共計7個據點。"
             "其餘子公司未納入；財務數據依合併財務報表編製。本公司之永續報告書乃依循GRI準則。")
    pages = [intro]+[""]*14+[
        "公司簡介範例股份有限公司（股票代號：1234）。本公司為依中華民國公司法設立之股份有限公司，總部位於台北市。",
        "經證券櫃檯買賣中心核准成為上櫃公司。", "TCFD指標對照表依「上櫃公司編製與申報永續報告書作業辦法」",
        "溫室氣體排放盤查之組織邊界，包含新設工廠共8個據點。依據ISO-14064-1進行自我盤查。"]
    data = {}
    report = render(dict(type="永續報告書",checks=[]),pages,{},dashboard=data)
    facts = data["facts"]
    assert facts["公司"]=="範例股份有限公司" and facts["報告年度"]==2025
    assert facts["設立法域"]==facts["所在地"]=="台灣" and "登記地" not in facts
    assert "7個據點" in facts["組織邊界"] and "8個據點" in facts["盤查邊界"]
    assert facts["推定掛牌"] and facts["上市櫃"]=="上櫃" and facts["股票代碼"]=="1234"
    assert "設立法域：台灣（PDF 第 16 頁" in report
    assert len(data["screening"])==37
    assert any(x.startswith("GRI-02") and "合併財報" in x for x in data["screening"])
    assert any(x.startswith("OTC-02") and "有條件適用" in x for x in data["screening"])
    for other in ("子公司總部位於台北市。","本公司登記地為海外。","本公司總部位於台北市。本公司註冊地為日本。"):
        render(dict(type="永續報告書",checks=[]),[intro,other],{},dashboard=data)
        assert data["facts"]["營運地"]=="台灣" and "所在地" not in data["facts"]
        assert not data["facts"].get("上市櫃")


def test_iso_table_excludes_subtotal_and_retains_rounding():
    table = normalize("依據ISO-14064-1進行自我盤查。2025年溫室氣體盤查數據排放源排放當量(公噸CO2e/年)占總排放比例(%)"
                      "(類別1) 10.000 10.00% (類別2) 70.000 70.00% 小計(類別1+類別2) 80.000 80.00%"
                      "(類別3) - 0% (類別4) 20.000 20.00% (類別5) - 0% (類別6) - 0% 總計 100.000 100%")
    note = category_totals([table],2025)[0]
    assert "加總 100.000" in note and "未當作零" in note and "待核對" not in note
    assert not category_totals([table],2024)
    assert not category_totals([table.replace("類別4","類別3")],2025)
    assert "占比原列" in category_totals([table.replace("70.00%","69.99%")],2025)[0]
    assert "可能為顯示精度差異" in category_totals([table.replace("100.000","100.001")],2025)[0]
    assert check_claim(dict(reason="範疇三合計20公噸",quote="類別4排放量20公噸"),CRITERIA["E1"],[])
    summary = "2025年範疇一及範疇二溫室氣體排放量合計為30.01 tCO2e（母公司範疇一為10.00 tCO2e，範疇二為20.00 tCO2e）"
    assert "精度" in verify_totals(summary,["2025母公司範疇一與範疇二 10.00 20.00 30.01 tCO2e"],2025)[0]


def test_one_pass_review_validates_references_and_target_alignment():
    schema = response_schema()["properties"]
    assert list(schema).index("profile") < list(schema).index("checks") < list(schema).index("summary")
    keys = list(schema["checks"]["items"]["properties"])
    assert keys.index("review") < keys.index("requirements") < keys.index("advice")
    actual = "當期用水量為120立方公尺"
    rows = [dict(id=k,criterion=CRITERIA[k],context="年度用水",review="已比對用水附表",
                 target=dict(metric="用水量",unit="立方公尺",boundary="母公司",deadline="2025",
                             baseline="2020年130",goal="100",actual="120"),
                 requirements=[dict(name=n,state="充分揭露",reason=n+"測試",page=1,
                                    quote=actual if k=="T2" and i==0 else "尚未獨立核實的片段")
                               for i,n in enumerate(REQUIREMENTS[k])]) for k in ("T1","T2")]
    rows[1]["advice"] = dict(kind="補證與核對",issue="口徑差異",evidence="據點清冊",action="逐筆勾稽",
                             owner="廠務部",measure="所有據點均可對帳")
    data = {}
    report = render(dict(type="永續報告書",checks=rows),[actual],{},dashboard=data)
    assert data["earned"]==10 and "表述不同" not in report
    assert "引文文字相符" in report and "引文未核實" in report
    assert all(v in report for v in rows[1]["advice"].values())
    rows[1]["target"]["boundary"]="合併集團"
    report = render(dict(type="永續報告書",checks=rows),[actual],{},dashboard=data)
    assert "邊界表述不同" in report and report==markdown(data)
    assert data["earned"]==10
