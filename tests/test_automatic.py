import pytest
from sustainability.automatic import evaluate, semantic
from sustainability.provider import GeminiProvider
from sustainability.worker import run
from pathlib import Path

def test_auto_report():
    result=evaluate({'source':'test','warnings':[],'rows':[('第 1 頁','2024年永續報告書\n本公司\nGRI\n範疇一排放')]})
    assert len(result['findings'])==37
    assert result['document'][1]=='永續報告書'

def test_reject_story():
    with pytest.raises(ValueError): evaluate({'source':'story','warnings':[],'rows':[('1','從前有一個童話故事')]})

def test_inventory():
    p=Path('assets/inventory-example.xlsx')
    r=evaluate(run('file',p.name,p.read_bytes()))
    rating = r["local_rating"]
    assert rating["categories"]["計算準確與一致性"] == 25
    assert rating["total"] is None and rating["covered"] == 8
    assert {n[2] for n in r["local_notes"]} == {"盤查!A2:M2","盤查!A4:M4","盤查!A5:M5"}

def test_semantic_consent_and_citations(monkeypatch):
    p=GeminiProvider({'GEMINI_API_KEY':'fake','GEMINI_TW_FREE_DEMO':'1','GEMINI_ALLOW_UPLOADS':'1'},authorized=True)
    item = {'title':'已有報導期間','reason':'可界定時間範圍','recommendation':'補充可比較年度',
            'evidence_id':'E1','rule_id':None,'quote':'本年度報導期間'}
    monkeypatch.setattr(p,'_request',lambda *a,**k:{'items':[item]})
    with pytest.raises(ValueError): semantic(p,[('第 1 頁','文字')],[])
    rows = [('第 1 頁','本年度報導期間為一月至十二月')]
    assert semantic(p,rows,[],consent=True)['items'][0]['evidence']==['第 1 頁']
    for field,value in [('quote','不存在的引文'),('rule_id','不存在的法規'),('evidence_id','E8')]:
        monkeypatch.setattr(p,'_request',lambda *a,**k:{'items':[item | {field:value}]})
        with pytest.raises(ValueError, match="未取得可核對"):
            semantic(p,rows,[],consent=True)

def test_index_terms_alone_cannot_score():
    r=evaluate({"source":"試用","warnings":[],"rows":[("封面","本公司 2024 年永續報告書，報導期間。"),("目錄","環境。重大主題。治理。員工。目標。")]})
    assert r["local_rating"]["covered"] == 0
