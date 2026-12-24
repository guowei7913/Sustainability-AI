"""依實際報告欄位重建的去識別化測試，無外部請求。"""
from sustainability import pdf_wrapper as w

NAME = "甲乙科技股份有限公司"
INTRO = (f"本永續報告書為{NAME}揭露2025年1月1日至2025年12月31日永續績效的第12本報告書。"
         "本報告書非財務資訊內容除依循全球永續性報告協會（GRI）準則、上櫃公司編製與申報永續報告書作業辦法外，另規劃採用IFRS S1。"
         "報告範疇本報告書揭露資訊範疇與合併財報一致。包括甲乙科技股份有限公司、Ex\x02ample Ltd.及其他子公司之環境、社會及治理績效。"
         "若揭露範疇與前述有異，則於該段落註明。")
MARKET = f"{NAME}是證券櫃檯買賣中心掛牌交易的測試公司。甲乙科技設於臺灣新竹縣湖口鄉。總部包含多個廠區。"
SUMMARY = f"本報告為{NAME}發布之第12本2025年度永續報告書，連續獲得上櫃公司評鑑肯定。"


def evaluate(*pages):
    _, registry = w._prepare_prompt()
    url = next(r.url for r in w.rules() if r.id=="TW-01")
    key = next(k for k,v in registry.items() if v["url"]==url)
    reply = dict(type="永續報告書",summary=SUMMARY,checks=[],profile={"公司":NAME},
                 comparisons=[dict(source=key,requirement="TW-01",page=1,reason="上市公司已按規定完成發布。")])
    data = {}
    report = w.render(reply,list(pages),registry,require_ids=True,dashboard=data)
    assert report==w.markdown(data)
    return data,{line.split()[0]:line for line in data["screening"]}


def test_reporter_market_and_limited_framework():
    data, rules = evaluate(INTRO,MARKET,"溫室氣體排放量 2024 2025 0 100。範疇1排放量的計算方法依循GHG Protocol（2004年）")
    facts = data["facts"]
    assert facts["公司"]==data["profile"]["公司"]==NAME
    assert facts["報告年度"]==2025 and facts["期間起日"]=="2025-01-01"
    assert "Example Ltd." in facts["組織邊界"] and "若揭露範疇" in facts["組織邊界"]
    assert facts["所在地"]=="台灣" and facts["上市櫃"]=="上櫃" and "設立法域" not in facts
    assert len(rules)==37 and "不適用" in rules["TW-01"] and "有條件適用" in rules["OTC-02"]
    assert "初步適用" in rules["GRI-01"] and "ISSB" not in facts
    assert "盤查年度" not in facts and "範疇1" in rules["GHG-01"] and "有條件適用" in rules["GHG-01"]
    assert "OTC-02" in data["comparisons"][0][0] and "已按規定完成發布" not in w.markdown(data)


def test_summary_and_framework_mentions_are_not_proof():
    data, rules = evaluate("參考GRI及GHG Protocol。上櫃公司規章。")
    assert data["profile"]["公司"].startswith(NAME+"（AI")
    assert not {"公司","上市櫃","報告年度","GRI","GHG Protocol"}.intersection(data["facts"])
    assert "資訊不足" in rules["GRI-01"]


def test_market_conflict_foreign_and_unlisted():
    data,rules = evaluate(INTRO,MARKET,"本公司目前為上市公司。")
    assert "上市櫃" not in data["facts"] and "資訊不足" in rules["TW-01"]
    _,rules = evaluate(INTRO,"本公司為未上市櫃公司。")
    assert all("不適用" in rules[k] for k in ("TW-01","OTC-02"))
    data,rules = evaluate(INTRO,MARKET,"本公司登記地為日本。")
    assert data["facts"]["登記地"]=="日本" and "境外" in rules["OTC-02"]


def test_filing_is_distinct_from_publication_and_plans():
    tw = MARKET.replace("證券櫃檯買賣中心","臺灣證券交易所")
    data,rules = evaluate(INTRO,tw,"發行日期：2026年8月1日。預計永續報告書申報日期：2026年8月5日。")
    assert data["facts"]["上市櫃"]=="上市" and "報告申報日" not in data["facts"]
    assert "有條件適用" in rules["TW-01"]
    _,rules = evaluate(INTRO,tw,"永續報告書申報日期：2026年5月17日。")
    assert "歷史版本" in rules["TW-01"]
    _,rules = evaluate(INTRO,tw,"永續報告書申報日期：2026年5月18日。")
    assert "初步適用" in rules["TW-01"] and "不適用" in rules["OTC-02"]
