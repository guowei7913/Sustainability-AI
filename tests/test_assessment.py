from pathlib import Path

import pytest

from sustainability.assessment import REPORT, INVENTORY, calculate, collect, rubric_for
from sustainability.automatic import semantic
from sustainability.provider import GeminiProvider


@pytest.mark.parametrize("kind,rubric", [("永續報告書",REPORT),("碳盤查清冊",INVENTORY)])
def test_assessment_pipeline(kind,rubric,monkeypatch):
    rows = [(f"第 {i} 頁", f"{pattern.split('|')[0]}：本年度已揭露措施與成果。") for i,(_,_,_,pattern) in enumerate(rubric,1)]
    refs, candidates = collect(rows,rubric)
    results = []
    for cat,first,second,_ in rubric:
        ref = candidates[cat][0]
        for criterion, grade in [(first,1),(second,2)]:
            results.append(dict(criterion=criterion,grade=grade,evidence_id=ref,
                                quote=refs[ref]["text"],reason="可核對當期的揭露內容。",basis="明示揭露"))
    provider = GeminiProvider({"GEMINI_API_KEY":"fixture","GEMINI_TW_FREE_DEMO":"1","GEMINI_ALLOW_UPLOADS":"1"},authorized=True)
    def reply(packet,prompt,limit,**kw):
        assert kw["pdf"] is None and len(packet["rubric"])==1
        return dict(document_type=kind,items=[],assessments=results)
    monkeypatch.setattr(provider,"_request",reply)
    assert semantic(provider,rows,[],consent=True,kind=kind)["rating"]["total"] == 75
    assert calculate(rubric,results,refs,candidates,incomplete=True)["total"] is None
    results[0]["evidence_id"]="unknown"
    partial=calculate(rubric,results,refs,candidates)
    assert partial["total"] is None and partial["covered"]==9
    assert partial["provisional"]==75
    results[0]["evidence_id"]=candidates[rubric[0][0]][0]
    results[0]["grade"]=0
    assert calculate(rubric,results,refs,candidates)["total"] is None
    results[0]["basis"]="明示缺失"
    assert calculate(rubric,results,refs,candidates)["total"]==70


def test_sampling_and_private_excerpts():
    rows=[(f"第 {i} 頁",f"carbon and environmental performance {i}") for i in range(100)]
    rows.append(("私人頁","carbon billing contact abc@example.org"))
    refs,cats=collect(rows,REPORT)
    assert len(cats["環境與碳管理"])==5
    assert "第 99 頁" in {r["location"] for r in refs.values()}
    assert all("@" not in r["text"] for r in refs.values())
    assert len(rubric_for("混合型文件"))==10 and not rubric_for("不相關文件")
