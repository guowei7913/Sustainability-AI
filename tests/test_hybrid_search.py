import hashlib
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from sustainability.provider import GeminiProvider, upload_refs
from sustainability.search import build, hybrid_search, search


BENCHMARK_CORPUS = [
    ("第 12 頁", "本廠鍋爐與製程設備燃燒天然氣及柴油所產生之直接溫室氣體排放為 1,240 公噸 CO2e。"),
    ("Page 18", "An independent third-party assurance provider performed limited verification of our sustainability disclosures."),
    ("第 15 頁", "外購電力依再生能源憑證及綠電購電協議之契約法計算間接溫室氣體排放量。"),
    ("Page 4", "The reporting period covers January 1 to December 31, 2024, published on an annual cycle."),
    ("第 20 頁", "本公司目前尚未導入第三方溫室氣體確信，亦未取得外部查驗聲明書。"),
    ("第 8 頁", "2021 年曾試辦減碳規劃，惟當時尚未納入正式營運邊界。"),
    ("第 22 頁", "供應商甲公司已設定 2030 年淨零排放目標並通過 SBTi 審查。"),
    ("第 2 頁", "課程教材配分：排放源搭配活動數據與排放係數之計算題占總成績 15%。"),
    ("Page 3", "Table 1A GHG emissions by scope (mtCO2e): FY23 Scope 1 is 144,960 and Scope 2 market-based is 393,134."),
    ("第 4 頁", "本報告書報導期間為 2024 年 1 月 1 日至 2024 年 12 月 31 日，每年定期編製發行。"),
]


def test_hybrid_search_benchmark_vs_fts5():
    db = build(BENCHMARK_CORPUS)
    queries = [
        ("範疇一直接燃料燃燒碳排放量", "第 12 頁"),
        ("external assurance of sustainability report", "Page 18"),
        ("Scope 2 market-based purchased electricity emissions", "第 15 頁"),
        ("永續報告書報導期間與編製頻率", "第 4 頁"),
        ("direct and market-based electricity GHG emissions FY23", "Page 3"),
    ]
    fts_top1 = sum(1 for q, loc in queries if (search(db, q) or [(None, None)])[0][0] == loc)
    hyb_top1 = 0
    hyb_top3 = 0
    for q, expected_loc in queries:
        hits = hybrid_search(db, q, limit=3, use_local_model=False)
        locs = [h["location"] for h in hits]
        if locs and locs[0] == expected_loc:
            hyb_top1 += 1
        if expected_loc in locs:
            hyb_top3 += 1
    assert fts_top1 == 0
    assert hyb_top1 >= 4
    assert hyb_top3 == 5

    # Missing evidence should return empty
    assert hybrid_search(db, "nuclear waste disposal radiation safety", limit=3, use_local_model=False) == []


def test_hybrid_search_context_flags_and_distractor_penalty():
    db = build(BENCHMARK_CORPUS)
    neg_hits = hybrid_search(db, "第三方確信與外部查驗", limit=5, use_local_model=False)
    neg_item = next(h for h in neg_hits if h["location"] == "第 20 頁")
    assert "含否定語境" in neg_item["flags"]

    other_hits = hybrid_search(db, "淨零排放目標 SBTi", limit=5, use_local_model=False)
    other_item = next(h for h in other_hits if h["location"] == "第 22 頁")
    assert "可能指他社／供應商" in other_item["flags"]

    hist_hits = hybrid_search(db, "減碳規劃與營運邊界", limit=5, use_local_model=False)
    hist_item = next(h for h in hist_hits if h["location"] == "第 8 頁")
    assert "含歷史或試辦時點" in hist_item["flags"]

    dist_hits = hybrid_search(db, "排放源 活動數據 排放係數", limit=5, use_local_model=False)
    dist_item = next((h for h in dist_hits if h["location"] == "第 2 頁"), None)
    if dist_item:
        assert "疑似教材／無關干擾" in dist_item["flags"]


def test_uploaded_document_gemini_review_requires_allow_uploads_and_non_confidential(monkeypatch):
    invite = "inv-upload-test"
    digest = hashlib.sha256(invite.encode()).hexdigest()
    monkeypatch.setenv("GEMINI_TW_FREE_DEMO", "1")
    monkeypatch.setenv("GEMINI_ALLOW_UPLOADS", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_INVITE_HASHES", digest)

    finding = {
        "ID": "GRI-03",
        "改善與證據要求": "核對起訖日期及發布頻率",
        "可選取引文": True,
        "引文": [("第 5 頁", "本公司 2024 年永續報告書涵蓋 2024-01-01 至 2024-12-31，每年編製。")],
    }
    assert upload_refs(finding) == {"E1": ("第 5 頁", "本公司 2024 年永續報告書涵蓋 2024-01-01 至 2024-12-31，每年編製。")}

    provider = GeminiProvider(authorized=True)
    with pytest.raises(ValueError):
        provider.review(finding, {}, invite=invite, eligible=True, consent=True, allow_uploaded=True, non_confidential=False)

    payload = json.dumps({
        "candidates": [{
            "finishReason": "STOP",
            "content": {"parts": [{"text": json.dumps({
                "id": "GRI-03",
                "analysis": {"text": "引文 E1 已載明年度起訖與頻率。", "evidence_ids": ["E1"]},
                "recommendation": {"text": "建議於封面頁同步標示發布日期（E1）。", "evidence_ids": ["E1"]},
            })}]},
        }]
    }).encode()

    class _Resp(BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass

    with patch("sustainability.provider.build_opener", return_value=SimpleNamespace(open=lambda *a, **kw: _Resp(payload))):
        res = provider.review(finding, {}, invite=invite, eligible=True, consent=True, allow_uploaded=True, non_confidential=True)
    assert len(res) == 2
    assert res[0][1][0][0] == "第 5 頁"
