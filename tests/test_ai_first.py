"""離線驗證暫評、原文核對及法規初篩在同一份輸出中保持獨立。"""
from sustainability.pdf_checks import CRITERIA, projected
from sustainability.pdf_wrapper import markdown, render


def report(pages, **updates):
    check = dict(id="D1",criterion=CRITERIA["D1"],status="充分",
                 basis="報導年度、涵蓋實體與例外均有交代。",page=1,quote=pages[0],
                 reason="列出年度和報告涵蓋範圍。",
                 review="經檢視期間及排除實體，未發現重大遺漏。",
                 consistency="與合併財務報告相互呼應。",conflict_status="未發現矛盾")
    check.update(updates)
    dashboard = {}
    output = render(dict(type="永續報告書",checks=[check],summary="董事會每季檢視營運風險。"),
                    pages,{},dashboard=dashboard,require_ids=True)
    assert output == markdown(dashboard)
    assert len(dashboard["screening"]) == 37
    return dashboard,output


def test_review_need_not_repeat_pages_or_verify_external_sources():
    period = "本報告書主要揭露2025年度（1月1日至12月31日）實績。"
    scope = "本報告書主要涵蓋範例在台灣總部的營運據點，未包含其他子公司。"
    pages = [period,"報告範疇\n"+scope,"公司簡介範例（台灣上市公司，股票代碼：1234）"]
    profile = "關於本報告書範例股份有限公司（以下簡稱範例）"
    pages[0] = profile+period
    data,output = report(pages,quote=period,conflict_status="資訊不足",support=[dict(page=2,quote=scope)]*3)
    assert data["facts"]["所在地"] == "台灣" and data["facts"]["上市櫃"] == "上市"
    assert data["covered"] == data["sufficient_weight"] == 10
    assert "外部原件未查閱" in output and "相互呼應" not in output
    assert len(data["findings"]["D1"]["references"]) == 1
    assert "本機核對：原文相符" in output


def test_located_chart_support_is_provisional_only():
    primary = "2025年報告期間為一至十二月。"
    support = dict(page=2,quote="圖表摘述：組織範圍涵蓋母公司及三家子公司。")
    data,output = report([primary,"合併範圍圖：母公司與子公司"],support=[support])
    assert data["earned"] == 10 and data["sufficient_weight"] == 0
    assert "部分相符" in output and "未獨立核實" in output
    invalid,_ = report([primary,"圖表"],support=[dict(support,page=99)])
    assert invalid["covered"] == 10 and invalid["findings"]["D1"]["warning"]
    assert not report([primary,"圖表"],support=[support],status="證據不足")[0]["covered"]


def test_achievement_not_projection_and_negative_results_not_penalized():
    actual = "客訴處理目標完成時間(5個工作日)達成率99%"
    assert not projected(actual)
    assert projected("預計客訴處理目標達成率99%")
    advice = "客服主管每月追蹤逾期工單，按受理日重算五日內完成率。"
    data,output = report([actual],id="T2",criterion=CRITERIA["T2"],reason="已揭露達成率，缺少差距處理說明。",
                         status="部分",basis="以客訴工單時限為指標。",advice=advice,
                         review="揭露限制｜第1頁有時限和達成率，未列逾期原因。")
    assert any("逾期原因" in line and advice in line and line in output for line in data["priorities"])
    assert data["earned"] == 2.5 and not data["conflicts"] and advice in output


def test_local_findings_preserve_unrelated_ai_summary():
    intro = "本報告書資訊揭露期間為2025年度（1月1日至12月31日），範疇涵蓋母公司。"
    data,output = report([intro,"2025年度稅後虧損新臺幣3億元。"])
    assert "董事會每季檢視營運風險" in data["summary"]
    assert "稅後虧損" in "\n".join(data["verification"]) and "請財務" in output
    assert data["earned"] == 10


def test_original_grades_survive_strict_review_and_unavailable_verifier(monkeypatch, caplog):
    from sustainability import pdf_wrapper as pipeline

    rows = [dict(id=code,criterion=name,status="充分",reason="模型說明："+name,
                 review="",basis="報告列有當年紀錄。",page=1,quote="每季召開會議。")
            for code,name in CRITERIA.items()]
    risk = "重大風險｜第 2 頁揭露裁罰，須追蹤改善。"
    rows[7].update(review=risk,advice="法遵部應於月底前逐案比對裁處書與結案日。")
    reply = dict(type="永續報告書",summary="當年裁罰需追蹤。",checks=rows)
    pages = ["每季召開會議。","裁罰公告"]
    data = {}
    output = render(reply,pages,{},dashboard=data,require_ids=True)
    assert data["covered"] == data["earned"] == 100
    assert data["sufficient_weight"] < data["covered"]
    assert all(item["status"]=="充分" and item["warning"] for item in data["findings"].values())
    assert all(row["reason"] in output for row in rows)
    assert risk in output and rows[7]["advice"] in output
    assert "每季召開會議" not in output.split("## 本機嚴格核對")[0]
    assert output == markdown(data)

    def unavailable(*args,**kwargs):
        raise RuntimeError("private-payload")
    monkeypatch.setattr(pipeline,"verify_assessment",unavailable)
    fallback = {}
    text = render(reply,pages,{},dashboard=fallback,require_ids=True)
    assert fallback["score"] == data["score"] and fallback["sufficient_weight"] is None
    assert "本機核對未完成" in text and risk in text and "private-payload" not in text+caplog.text
    assert text == markdown(fallback)


def test_schema_prompt_and_rubric_share_ids_and_inventory_names():
    import json
    from sustainability.pdf_wrapper import _prepare_prompt, REPORT, INVENTORY, response_schema

    prompt,_ = _prepare_prompt()
    mapping = json.loads(prompt.splitlines()[-1])["永續子項代碼"]
    fields = response_schema()["properties"]["checks"]["items"]["properties"]
    assert len(mapping) == 12 and mapping == CRITERIA
    assert fields["id"]["anyOf"][0]["enum"] == list(mapping)
    assert fields["criterion"]["anyOf"][0]["enum"] == list(mapping.values()) == [
        name for _,_,*pair in REPORT for name in pair]
    for key in ("id","criterion"):
        assert fields[key]["anyOf"][1]["enum"] == [name for _,_,*pair in INVENTORY for name in pair]


def test_legacy_labels_restore_only_supplied_ratings_and_chart_data():
    legacy = dict(E1="各宣稱範疇的數值與單位", S1="受益對象及執行", S2="數值與同口徑比較",
                  G1="監督角色與職責", G2="執行及後續追蹤")
    rows = [dict(id=code,criterion=legacy.get(code,name),reason="理由"+code,
                 advice="建議"+code,status="部分" if code in legacy else "充分")
            for code,name in CRITERIA.items()]
    data = {}
    output = render(dict(type="永續報告書",checks=rows[::-1]),[""],{},dashboard=data,require_ids=True)
    assert output == markdown(data) and not data["extra"]
    assert data["covered"] == 100 and data["earned"] == 77.5 and data["matched"] == 0
    assert [cat[1] for cat in data["categories"]] == [100,75,50,50,100,100]
    for code in legacy:
        assert f"{code} {CRITERIA[code]}｜AI 判讀：部分" in output
        assert "理由"+code in output and "建議"+code in output
    for row in rows:
        if row["id"] in legacy:
            del row["id"],row["status"]
    render(dict(type="永續報告書",checks=rows),[""],{},dashboard=data,require_ids=True)
    assert data["covered"] == 55 and all(data["findings"][k]["points"] is None for k in legacy)


def test_exact_name_recovery_rejects_conflicts_and_duplicates():
    row = dict(criterion=CRITERIA["E1"],status="部分",reason="未分列",advice="請分列")
    data = {}
    for code in ("","unknown","ｅ１"):
        render(dict(type="永續報告書",checks=[dict(row,id=code)]),[""],{},dashboard=data,require_ids=True)
        assert data["findings"]["E1"]["points"] == 7.5
    for rows in ([row,row], [dict(row,id="E2")], [dict(row,id="E1/S1")],
                 [dict(row,id="排放源分類")], [dict(row,criterion="排放")]):
        output = render(dict(type="永續報告書",checks=rows),[""],{},dashboard=data,require_ids=True)
        assert not data["covered"] and "AI 原判：部分" in output and "請分列" in output
