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
    assert r['carbon']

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
