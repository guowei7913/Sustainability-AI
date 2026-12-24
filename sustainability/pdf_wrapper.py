"""單次 Gemini PDF 分析；Python 驗證引用並計算自訂分數。"""
import json
import logging
from contextlib import contextmanager
from io import BytesIO
from time import monotonic, sleep
import hashlib
import subprocess
import re
import unicodedata
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium
from google import genai
from google.genai import types
from pydantic import ValidationError

from .catalog import sources
from .pdf_rules import report_facts, screening
from .pdf_metrics import NUMBER, number, reconcile_highlights, category_totals, inconsistencies, performance_alerts, performance, verify_totals, reconcile_amounts
from .pdf_tables import ReportPages, read_rows, table_findings, parent_emissions
from .pdf_evidence import emission_baseline, repeated_baseline, log_counts, resolve, response_schema, short_support
from .pdf_quality import (EXTERNAL_LIMIT, FACETS, REQUIREMENTS, REQUIREMENT_STATES,
                          missing_facets, qualify, recommendation)
from .compliance import rules, applicability as rule_applicability
from .pdf_checks import (CRITERIA, INVENTORY, RATES, FUTURE, applicability, check_claim, normalize,
                         citation as check_quote,
                         conflict_state, document_warnings, field, full_support, metadata, unresolved_gap)

MODEL = "gemini-3.5-flash-lite"
INLINE_LIMIT = 24 * 1024**2
LIMIT = 50_000_000  # 官方上限採十進位 MB，避免把 50 MiB 當作 50 MB。
ROOT = Path(__file__).resolve().parents[1]


def implementation_version():
    digest = hashlib.sha256()
    for name in ("sustainability/pdf_tables.py","sustainability/pdf_metrics.py","sustainability/pdf_rules.py","pdf_app.py","pdf_prompt.txt","sustainability/pdf_wrapper.py",
                 "sustainability/pdf_quality.py","sustainability/pdf_checks.py",
                 "sustainability/pdf_evidence.py","sustainability/pdf_dashboard.py",
                 "sustainability/rulebook.json","sustainability/baseline.json","sustainability/compliance.py"):
        digest.update((ROOT/name).read_bytes().replace(b"\r\n",b"\n"))
    try:
        commit = subprocess.check_output(["git","rev-parse","--short=10","HEAD"], cwd=ROOT,
                                         stderr=subprocess.DEVNULL, timeout=2, text=True).strip()
    except (OSError, subprocess.SubprocessError):
        commit = "PDF"
    return f"{commit} · {digest.hexdigest()[:12]}"


VERSION = implementation_version()
REPORT = [
    ("揭露完整性",20,"報導期間與邊界","重大影響與管理"),
    ("環境與碳管理",30,"排放績效與單位","環境措施與量化結果"),
    ("社會責任",15,"對象與實際措施","量化成果與比較"),
    ("公司治理",15,"監督角色與責任","執行紀錄與追蹤"),
    ("目標與改善",10,"基準值、期限及目標值","進度與差距處理"),
    ("數據可信度與可追溯性",10,"方法與數據來源","跨期可比性與查驗範圍"),
]
RUBRICS = {"永續報告書":REPORT,"溫室氣體盤查":INVENTORY}


def pages(data):
    if len(data)>LIMIT:
        raise ValueError("PDF 超過 50 MB（50,000,000 位元組），請選擇符合上限的完整文件。")
    if not data.startswith(b"%PDF-"):
        raise ValueError("不支援此檔案格式，請選擇有效的 PDF。")
    try:
        with pdfium.PdfDocument(data) as doc:
            if not 1<=len(doc)<=500:
                raise ValueError("僅接受 1 至 500 頁的文件。")
            result=ReportPages()
            size=0
            for page in doc:
                layer=page.get_textpage()
                try:
                    text=layer.get_text_bounded()
                    try:
                        read_rows(layer,text,result)
                    except (pdfium.PdfiumError,ValueError,IndexError):
                        # 無法還原表格時不猜測欄位，保留原有完整文字。
                        pass
                finally:
                    layer.close()
                    page.close()
                size+=len(text)
                if size>2500000:
                    raise ValueError("文件文字量超過核對上限。")
                result.append(text)
            return result
    except pdfium.PdfiumError:
        raise ValueError("PDF 無法讀取，請確認未加密且檔案完整。") from None


def norm(value):
    return "".join(unicodedata.normalize("NFKC",value).split())


def _points(status, weight):
    return weight * RATES[status] if status in RATES else None


# 舊提示詞把查核說明列在代碼後，部分回覆逐字拿來當作 criterion。
# 僅接受已知的一對一名稱，不用評語、順序或相似度推測代碼。
_LEGACY_NAMES = {
    "D1":"期間、納入實體與排除", "D2":"重大衝擊及對應措施",
    "E1":"各宣稱範疇的數值與單位", "E2":"措施及量化實績",
    "S1":"受益對象及執行", "S2":"數值與同口徑比較",
    "G1":"監督角色與職責", "G2":"執行及後續追蹤",
    "T1":"基準、期限及目標值", "T2":"實績、差距及處理",
    "Q1":"方法及資料來源", "Q2":"跨年口徑與確信標的及排除",
}


def _target_checks(rows):
    """只比對模型提出的口徑，提醒讀者回查，不替代原頁查證或改動評級。"""
    pairs = [next((row for row in rows if field(row,"id")==code),{}) for code in ("T1","T2")]
    if not any("target" in row for row in pairs):
        return {}
    labels = {"metric":"指標","boundary":"邊界","unit":"單位與分母","baseline":"基期",
              "deadline":"期限","goal":"目標","actual":"實績"}
    targets = [row.get("target") for row in pairs]
    different, unknown = [], []
    for key,label in labels.items():
        left,right = (norm(field(t,key)) for t in targets)
        if not left or not right:
            unknown.append(label)
        elif left!=right:
            different.append(label)
    notes = []
    if different:
        notes.append("T1、T2 的"+"、".join(different)+"表述不同，核實前勿合併判定達標。")
    if unknown:
        notes.append("目標對照缺少"+"、".join(unknown)+"，請核對原始指標表。")
    return {code:(" ".join(f"{label}：{field(t,key)}" for key,label in labels.items() if field(t,key)),
                  "".join(notes)) for code,t in zip(("T1","T2"),targets)}


def _review_row(row):
    """新回覆的建議沿用既有文字欄位，舊版原文保持不變。"""
    advice = row.get("advice")
    if not isinstance(advice,dict):
        return row
    kind = field(advice,"kind")
    if kind=="無":
        return {**row,"advice":""}
    labels = (("issue","問題"),("evidence","依據或待補資料"),("action","行動"),
              ("owner","建議主責"),("measure","驗收"))
    parts = [f"{label}：{field(advice,key) or '待確認'}" for key,label in labels]
    return {**row,"advice":f"{kind or '待分類'}｜"+"；".join(parts)}


def _rate_requirements(row, pages, index=None):
    """兩個必要要件等權換算。未知不能視為缺失，也不能從分母移除。"""
    names = REQUIREMENTS.get(field(row,"id"))
    if not names:
        return row
    entries = row.get("requirements")
    entries = entries if isinstance(entries,list) else []
    levels = {"充分揭露":RATES["充分"], "部分揭露":RATES["部分"], "明示缺失":RATES["明示缺失"]}
    values, details = [], []
    pending = len(entries) != len(names)
    for name in names:
        matches = [e for e in entries if field(e,"name")==name]
        entry = matches[0] if len(matches)==1 else {}
        state,reason = field(entry,"state"),field(entry,"reason")
        page = entry.get("page")
        located = type(page) is int and 1 <= page <= len(pages)
        if state not in REQUIREMENT_STATES or not reason or not located:
            state = "未知"
        if state=="未知":
            pending = True
        elif state!="不適用":
            values.append(levels[state])
        location = f"PDF 第 {page} 頁" if located else "頁碼待確認"
        if "quote" in entry:
            _,_,matched = check_quote(entry,pages)
            if located and not matched and index and field(entry,"quote"):
                recovered, (_, _, matched) = resolve(entry,pages,Counter(),index)
                if matched:
                    location = f"PDF 第 {recovered['page']} 頁，原標示 {page}"
            location += "，引文文字相符" if matched else "，引文未核實"
        details.append(f"{name}｜{state}（{location}）：{reason or '要件缺漏、重複或未提供理由'}")
    if pending:
        status = "證據不足"
    elif not values:
        status = "不適用"
    else:
        mean = sum(values) / len(values)
        status = next(label for label,rate in RATES.items() if rate == mean)
    return {**row,"status":status,"requirement_details":details}


def _canonical_checks(rows):
    names = {norm(name):code for mapping in (CRITERIA,_LEGACY_NAMES) for code,name in mapping.items()}
    inventory = {norm(name) for _,_,*pair in INVENTORY for name in pair}
    for row in rows:
        if not isinstance(row,dict):
            continue
        code = norm(field(row,"id")).upper()
        by_name = names.get(norm(field(row,"criterion")))
        # 盤查識別碼、其他已知名稱或混合代碼不得被名稱回填蓋過。
        ambiguous = (code in inventory or names.get(code,by_name) != by_name
                     or (code not in CRITERIA and any(key in code for key in CRITERIA)))
        if by_name and not ambiguous and (code not in CRITERIA or code == by_name):
            yield {**row,"id":by_name,"criterion":CRITERIA[by_name]}
        elif code in CRITERIA:
            # 保留衝突，交給既有的對應、類別與重複檢查。
            yield {**row,"id":code}
        else:
            yield row


def _group(kind,checks,require_ids):
    rubric = RUBRICS[kind]
    ids = {name: code for code,name in CRITERIA.items()} if kind == "永續報告書" else {}
    with_ids = bool(ids) and (require_ids or any("id" in row for row in checks))
    grouped = {}
    unused = []
    names = {norm(name):name for _,_,*criteria in rubric for name in criteria}
    for row in checks:
        code = field(row, "id")
        name = names.get(norm(field(row,"criterion")))
        if with_ids:
            expected = CRITERIA.get(code)
            if not expected or (row.get("criterion") and name != expected) or (
                    row.get("category") and not any(row["category"] == cat and expected in pair
                                                   for cat, _, *pair in rubric)):
                unused.append((row,"識別碼缺漏或對應錯誤"))
                if expected:
                    grouped.setdefault(expected, []).append(None)
                continue
            name = expected
        if name:
            grouped.setdefault(name, []).append(row)
        else:
            unused.append((row,"無法對應子項"))
    return ids,with_ids,grouped,unused


def _category(category,got,assessed,cap,lines):
    if assessed == cap and cap:
        detail = f"{category}：{got:g}／{cap:g}"
    elif assessed:
        detail = f"{category}：已評部分 {got:g}／{assessed:g}，另有 {cap-assessed:g} 權重待確認"
    else:
        detail = f"{category}："+("待確認" if cap else "不適用")
    percent = float(got * 100 / cap) if cap and assessed == cap else None
    return category, percent, detail, lines


def _total(earned,covered,applicable,matched_weight):
    total = f"已評小計 {earned:g}／{covered:g}，保留總分待確認" if covered else "尚無可計分項目，保留總分"
    score = None
    if applicable and covered == applicable:
        score = float(round(earned*100/applicable, 1))
        total = f"AI 暫評 {score:.1f}／100"
        if matched_weight < covered:
            total += "（含未核實佐證）"
    return score,total


def verify_assessment(reply, original, registry, *, require_ids=False):
    """既有嚴格覆核。僅供查證，不能回寫模型評級或主報告敘述。"""
    if not isinstance(reply,dict):
        raise ValueError("模型未提供有效報告。")
    kind=reply.get("type")
    if kind=="不相關":
        return {"kind":kind,"version":VERSION}
    if not isinstance(kind,str) or kind not in RUBRICS:
        raise ValueError("分類或評分回覆無效。")
    rubric=RUBRICS[kind]
    summary = field(reply, "summary")
    rows = reply.get("checks")
    checks = [r for r in rows if isinstance(r, dict)] if isinstance(rows,list) else []
    profile, basic, boundary = metadata(reply.get("profile"), summary, original, checks)
    summary = qualify(summary)
    year_match = re.match(r"^(\d{4})", profile["年度"])
    year = int(year_match[1]) if year_match else None
    index = [normalize(text) for text in original]
    facts, notes = report_facts(index,year,profile,checks,summary)
    basic.extend(notes)
    crosscheck, disputed_values = reconcile_highlights(index,facts.get("報告年度"))
    screened = [screening(rule,facts,index,rule_applicability) for rule in rules()]
    summary,checks,corrected = reconcile_amounts(summary,checks,index,facts.get("報告年度"))
    corrections = []
    for key,fix in corrected.items():
        corrections.append(f"AI 擷取更正｜{key[2]} 年{''.join(key[3]+key[4]+key[5])}{key[0]}（{'、'.join(fix['sections'])}）："
                           f"{fix['wrong']} → {fix['source']}（相差 {fix['ratio']:,} 倍，PDF 第 {fix['page']} 頁）。非企業揭露缺失。")
    table_notes,table_conflicts = table_findings(original,index,facts.get("報告年度"))
    table_notes.extend(category_totals(index,facts.get("盤查年度") or facts.get("報告年度")))
    discrepancies = inconsistencies(summary, checks, index, facts.get("報告年度"))
    for code,note in table_conflicts.items():
        discrepancies[code] = "\n".join(filter(None,[discrepancies.get(code),note]))
    alerts = performance_alerts(original, facts.get("報告年度"))
    progress = performance(original, facts.get("報告年度"))
    totals = verify_totals(summary,index,facts.get("報告年度"))
    for note in totals:
        if "矛盾" in note:
            discrepancies["E1"] = discrepancies.get("E1","") + note
    if facts.get("編製依據") and facts.get("GRI"):
        basic.extend([
            "- 重大性｜TW-02 著重重大主題與衝擊管理；GRI 的 MAT-01～03 另須追查鑑別排序、跨年清單及逐題行動成效。",
            "- 確信｜TW-04 檢查逐項第三方確信標示；GRI-07 檢查尋求確信的政策與做法。須對照確信標的，不能以盤查查驗替代。",
            "- 以上為規則庫版本對照，條次、適用時點與連結見初篩。不能據此認定當期合規。"])
    # 保留原敘述供矛盾檢查，摘要中的排放與目標只採已定位的表格。
    parent = parent_emissions(original, facts.get("報告年度"))
    warnings = document_warnings(original, summary)
    if parent or progress or alerts:
        # 只移除會與本機重算重疊的數值敘述，保留其他分析與建議。
        summary = "".join(sentence for sentence in re.split(r"(?<=[。！？])", summary)
                          if not (re.search(r"\d",sentence) and (
                              parent and re.search(r"範疇|排放|CO[₂2]|(?:母|子)公司\s*[\d,]+(?:\.\d+)?\s*公噸",sentence,re.I)
                              or progress and re.search(r"達標|達成|目標|減量|減少",sentence)
                              or alerts and re.search(r"敬業度|女性主管|離職率|範疇三|虧損|分配之經濟價值",sentence))))
    if summary.strip() and summary.strip() not in ("未提供摘要。","未提供摘要","無"):
        summary = "AI 判讀，細節請依原頁核實。\n" + summary
    if corrections:
        summary = "\n".join(corrections+[summary])
    if any("分母待核實" in note for note in table_notes):
        summary = "社會投資比例為報告原列值，分母待核實，詳見優先發現。\n"+summary
    if discrepancies:
        summary = "部分數據待核對，詳見優先發現。\n" + summary

    def evidence(row):
        return resolve(row, original, Counter(), index)[1]

    categories = []
    gaps, actions = [], []
    conflicts = list(dict.fromkeys(note for issue in discrepancies.values() for note in issue.splitlines()))
    comparison_details = []
    highlights = []
    ai_priorities = []
    if warnings:
        summary = "數據待查：" + " ".join(warnings) + "\n" + summary
    earned = covered = matched_weight = Decimal(0)
    applicable = Decimal(100)
    quotation_weight = sufficient_weight = Decimal(0)
    ids,with_ids,grouped,unused = _group(kind,checks,require_ids)
    findings = {}
    diagnostics = Counter()
    for category, weight, *criteria in rubric:
        got = assessed = Decimal(0)
        cap = Decimal(weight)
        part = cap / 2

        lines = []
        for criterion in criteria:
            code = ids.get(criterion, criterion)
            matches = grouped.get(criterion, [])
            if len(matches) != 1 or matches[0] is None:
                issue = "缺漏" if not matches else ("重複" if len(matches)>1 else "對應錯誤")
                lines.append(f"- {code} {criterion}：資料{issue}，保留分數。")
                findings[code] = {"criterion":criterion,"issue":issue,"points":None}
                unused.extend((r,issue) for r in matches if r is not None)
                continue
            row = matches[0]
            row = {**row, **{key:qualify(field(row,key)) for key in
                             ("basis","reason","consistency","review","advice") if key in row}}
            model_status = status = field(row,"status")
            reason, advice = field(row,"reason"), field(row,"advice")
            row, (citation, located, matched) = resolve(row, original, diagnostics, index)
            state, reported = conflict_state(row)
            local = discrepancies.get(code) or check_claim(row, criterion, warnings)
            conflict = local or reported
            if local and state != "已確認矛盾":
                state = "差異待核"
            revised = any(code in fix["sections"] for fix in corrected.values())
            revised_without_review = revised and not field(row,"review")
            if revised_without_review and not conflict:
                state = "差異待核"
                conflict = "缺少更正後的評估複核紀錄。"
                conflicts.extend(note for fix,note in zip(corrected.values(),corrections)
                                 if code in fix["sections"] and note not in conflicts)
            references = []
            quote = field(row,"quote")
            support = row.get("support")
            support = support[:4] if isinstance(support,list) else []
            if isinstance(row.get("requirements"),list):
                for req in row["requirements"][:2]:
                    if field(req,"name") in REQUIREMENTS.get(code,[]) and field(req,"quote"):
                        support.append(dict(req,purpose=field(req,"name")))
            if code == "D1" and boundary and (not matched or normalize(boundary["quote"]) not in normalize(quote)):
                support.append(dict(boundary,purpose="原始 PDF 的報告範圍與例外"))
            if with_ids:
                support.extend(short_support(code,row,index,facts.get("報告年度")))
            # 有效頁碼的 AI 摘述可供暫評，只有原文相符者才進入本機證據統計。
            primary = quote or field(row,"basis")
            provided = [primary] if located and primary else []
            verified_quotes = [quote] if matched else []
            seen = {normalize(quote)} if located else set()
            baseline_source = ""
            for item in support:
                if not isinstance(item,dict):
                    continue
                item, (note, valid, verified) = resolve(item, original, Counter(), index)
                text = field(item,"quote")
                key = normalize(text)
                if verified and code=="T1" and field(item,"purpose")=="基準值":
                    source_page = item["page"]
                    source = emission_baseline(text,index[source_page-1])
                    if not source:
                        source_page,source = repeated_baseline(text,index) or (None,"")
                    if source:
                        baseline_source = f"PDF 第 {source_page} 頁，{source}"
                        if source not in verified_quotes:
                            verified_quotes.append(source)
                            provided.append(source)
                if key and ((key in seen and not verified) or
                            (verified and any(key in normalize(q) for q in verified_quotes))):
                    continue
                if valid and key:
                    if key not in seen:
                        provided.append(text)
                    seen.add(key)
                    if verified:
                        verified_quotes.append(text)
                references.append((field(item,"purpose"),note,text if valid else "",verified))
            located = located or bool(provided)
            if verified_quotes and status != "不適用":
                quotation_weight += part
            # AI 可用有效頁碼的圖表摘述及補充證據；本機匹配與否不決定暫評。
            missing = missing_facets(code,provided,reason) if with_ids else []
            unrelated = with_ids and all(label in missing for label,_ in FACETS[code])
            # 可定位的定性佐證搭配具體事實說明，不要求所有用語都出現在同一段原文。
            if missing and not unrelated and code in ("D2","S1","G1","G2","Q1"):
                basis = field(row,"basis")
                if re.search(r"按月|定期|每季|執行|辦理|改善|追蹤|核准|審議|培訓|公式|換算|紀錄",basis) and not unresolved_gap(basis):
                    missing = missing_facets(code,provided+[basis],reason)
            verified_missing = missing_facets(code,verified_quotes,reason) if with_ids else []
            # 引文支持程度與模型矛盾判斷分離；本機查出證據失配仍不得採信。
            sufficient = bool(verified_quotes and with_ids and not local and not revised_without_review
                              and not verified_missing)
            # 模型未作成判斷時，即使另找回原文，也不由本機代給分。
            if sufficient and status != "不適用":
                sufficient_weight += part
            confirmed = (status=="明示缺失" and matched and not conflict and
                         bool(re.search(r"未(?:納入|執行|完成|揭露|取得|進行)|缺漏|not (?:included|completed|disclosed)",quote,re.I)))
            if conflict:
                if code not in discrepancies and (not revised or field(row,"review")):
                    conflicts.append(f"{criterion}｜佐證待查：{conflict}（{citation}）")
                row["consistency"] = "原判待核：" + field(row,"consistency")
            elif revised:
                row["consistency"] = "金額已依原始 PDF 更正，詳見執行摘要。"
            # 表格覆核僅用於呈現，不以計算結果冒充原文或補足模型評分條件。
            display_reason = reason
            if code == "E1" and parent:
                remaining = [sentence for sentence in re.split(r"(?<=。)",reason)
                             if not re.search(r"\d[\d,.]*\s*(?:公噸|噸|tCO|萬噸)|(?:母|子)公司\s*[\d,]+",sentence,re.I)]
                display_reason = parent + "（依原表欄位覆核）" + "".join(remaining)
                if any("微小數差" in note for note in table_notes):
                    display_reason += "子公司欄有微小數差，詳見優先發現。"
            if status in RATES and status != "充分" and not conflict:
                label = "明示缺失（原文確認）" if confirmed else "待補證"
                gaps.append(f"{criterion}｜{label}：{display_reason}（{citation}）")
            if missing and status == "充分" and not conflict:
                gaps.append(f"{criterion}｜本次佐證尚未支持{'、'.join(missing)}，請核對原報告。（{citation}）")
            if reason and located and not conflict and status=="充分" and len(highlights) < 3:
                highlights.append(f"{criterion}：{reason}（{citation}）")
            heading = re.fullmatch(r"(?:FY\d{2,4}\s*)+|(?:table|figure|表|圖)\s*\d+[^0-9]*",quote,re.I)
            result = "保留分數"
            points = None
            # 外部原件不可得僅限制對外比對，不推翻有依據的文件內部判讀。
            external_only = field(row,"consistency") == EXTERNAL_LIMIT
            unsupported = status == "充分" and (
                (state == "資訊不足" and not external_only and (field(row,"conflict_status") or field(row,"conflict"))) or
                (len(provided)==1 and norm(provided[0]) in (norm(criterion),norm(category))) or
                re.fullmatch(r"(?:有|已)?(?:提及|提到|揭露|列出|說明)(?:此|該)?(?:項目|主題|議題)?[。.]?",reason) or
                missing or (with_ids and not full_support(row, code, provided)))
            if conflict:
                result = "原表或判讀待核對，保留分數"
            elif unsupported:
                result = "充分判斷缺少可核對的具體依據，保留分數"
            if with_ids and status != "不適用":
                if revised or code in table_conflicts:
                    advice = ""
                advice = recommendation(code,advice,status,confirmed,unsupported or conflict or not sufficient,
                                        field(row,"context")+reason+quote+field(row,"review"))
                if code in table_conflicts:
                    advice = "請碳管理單位依優先發現所列兩表，逐一比對子公司別、查驗版本及加總精度。（補證與核對）"
                elif revised and not confirmed:
                    advice = ("請依原頁核對"+"、".join(missing)+"。（補證與核對）" if missing else "")
                elif code=="Q2" and "確信標的與範圍" in missing:
                    advice = "請永續編製單位以簽署版確信意見書及標的附表逐項核對指標、涵蓋實體、保證等級及除外項目，另列溫室氣體查驗範圍。（補證與核對）"
            review = field(row,"review")
            if not conflict and located and review.startswith(("重大風險｜","當年未達｜","揭露限制｜")):
                ai_priorities.append(f"AI 判讀，待核實｜{review} {advice}")
            if advice and not any(a.partition("：")[2] == advice for a in actions):
                actions.append(f"{criterion}：{advice}")
            missing_proof = status == "明示缺失" and not (confirmed if with_ids else matched)
            if provided and (not heading or len(provided)>1) and reason and not conflict and not unsupported and not missing_proof and not (status in ("大致充分","部分","基本揭露") and unrelated):
                if status == "不適用" and matched:
                    cap -= part
                    applicable -= part
                    result = "排除權重"
                elif status in RATES and (with_ids or status == "充分" or advice):
                    points = _points(status,part)
                    got += points
                    assessed += part
                    if verified_quotes:
                        matched_weight += part
                    result = f"AI 暫評 {points:g}／{part:g}"
            final_status = "證據不足" if points is None and status in RATES else status
            evidence_label = ("發現數據差異" if code in discrepancies else "佐證待核對" if conflict else
                              "不適用" if result=="排除權重" else
                              "原文相符" if sufficient or (not with_ids and matched) else
                              "部分相符" if verified_quotes else
                              "AI 判讀，尚未核實" if located and any(provided) else "證據不足")
            findings[code] = dict(criterion=criterion, points=points, status=final_status, evidence_label=evidence_label, model_status=model_status, matched=matched,
                                  sufficient=sufficient, conflict_status=state, missing=missing, references=references,
                                  baseline_source=baseline_source, verified_missing=verified_missing, has_match=bool(verified_quotes),
                                  citation=citation, reason=display_reason, advice=advice, conflict=conflict, result=result)
            judgement = status or "待確認"
            if with_ids and status in RATES and points is None:
                judgement = f"證據不足（模型原判：{status}）"
            lines.append(f"- {code if ids else ''} {criterion}｜AI 判讀：{judgement}｜{result}。{display_reason}")
            if code == "E1" and not conflict and any("微小數差" in note for note in table_notes):
                row["consistency"] = "原表子公司欄有微小數差，兩表仍待核對，詳見優先發現。"
            for key, label in (("basis","評估依據"),("consistency","一致性"),("review","缺口檢視")):
                if field(row,key):
                    lines.append(f"  - {label}：{field(row,key)}")
            lines.append(f"  - 本機核對：{evidence_label}｜矛盾檢查：{state}")
            lines.append(f"  - 佐證：{citation}")
            for purpose, note, _, _ in references:
                lines.append(f"  - 補充佐證（{purpose or '其他'}）：{note}")
            if with_ids:
                support_label = ("尚缺" + "、".join(missing) if missing else
                                 "相符引文涵蓋必要項目" if sufficient else "必要項目仍待核實")
                if verified_missing and verified_quotes:
                    labels = [label for label,_ in FACETS[code] if label not in verified_missing]
                    support_label = "本機尚未核實" + "、".join(verified_missing)
                    support_label = ("部分支持" + "、".join(labels) if labels else "相符文字未支持必要要素") + "，" + support_label
                if conflict:
                    support_label = "佐證矛盾或待查，" + support_label
                elif sufficient and points is None and status!="不適用":
                    support_label += "；仍須核實判讀理由、一致性或缺口檢視，尚不足以定分"
                lines.append(f"  - 證據充分性：{support_label}")
            if conflict:
                lines.append("  - 佐證待查，暫停計分：詳見優先發現。" if code in discrepancies else f"  - 佐證待查，暫停計分：{conflict}")
            if advice:
                lines.append(f"  - 改善建議：{advice}")
        earned += got
        covered += assessed
        categories.append(_category(category,got,assessed,cap,lines))

    if checks:
        diagnostics["checks"] = len(checks)
        diagnostics["scored"] = sum(item["points"] is not None for item in findings.values())
        log_counts(diagnostics)
    extra = []
    for row, issue in unused:
        extra.append(f"- {issue}｜{field(row,'id')} {field(row,'criterion')}：{qualify(field(row,'reason'))}（{evidence(row)[0]}）")
        if field(row,"advice"):
            extra.append(f"  - 改善建議：{qualify(field(row,'advice'))}")
    score,total = _total(earned,covered,applicable,matched_weight)
    comparisons = reply.get("comparisons")
    for row in comparisons if isinstance(comparisons,list) else []:
        reason = qualify(field(row,"reason"))
        if not reason:
            continue
        src = registry.get(field(row,"source"))
        if re.search(r"符合.{0,30}(規範|規定|要求|準則)|依法合規|已依循.{0,15}辦理|fully compliant|已合規",reason,re.I):
            reason = "模型提出的合規主張尚未核實，不作合規結論。"
        requirement = field(row,"requirement")
        rule = None
        if requirement:
            rule = next((r for r in rules() if r.id == requirement and src and r.url == src["url"]), None)
            if rule:
                src = dict(src,section=rule.article,version=rule.version,effective=rule.effective)
                reason = f"{rule.id} {rule.title}｜{rule.method}。{reason}"
            else:
                src = None
                reason = "查核項目與來源無法對應，適用性待確認。"
        if rule and rule.condition in ("上市","上櫃"):
            result = next(line for line in screened if line.startswith(rule.id+" "))
            explanation = result.split("｜")[2]+"｜"+rule.method
        else:
            explanation = f"{applicability(src,year)} {reason}（{evidence(row)[0]}）"
        comparison_details.append((explanation, src))
    if parent or progress or alerts:
        targets = [note.split("。請")[0] for note in progress
                   if note.startswith("當年未達標") or "排放" in note] or [p.split("。請")[0] for p in progress[:2]]
        overview = f"{profile.get('公司') or '公司待確認'}｜{facts.get('報告年度')} 年｜AI 暫評權重 {covered:g}／{applicable:g}，必要引文涵蓋權重 {sufficient_weight:g}。"
        summary = "\n".join(filter(None, [overview, parent, *[fact for fact,_ in alerts], *targets,
            "以上績效、經營風險及更正依報告列示，不據此認定揭露缺失或違法。" if alerts else "",
            "未到期目標僅呈現進度，不能據此認定已達標。" if any("未到期" in t for t in targets) else "",
            *[n for n in table_notes if n.startswith("微小數差")], summary.strip()]))
    elif not summary or summary in ("未提供摘要。","未提供摘要","無"):
        summary = f"依逐項結果彙整，已評權重 {covered:g}／{applicable:g}。"+ "\n".join(
            (conflicts + gaps + highlights)[:3] + actions[:1])
    limits = "摘要與評分為 AI 判讀。文字相符僅表示該頁出現引文。未獨立核實的圖表或摘述可能納入暫評，請按頁核對。未找到資料不代表確有缺失。本評估不構成官方 ESG 評等或合規認證。"
    if with_ids:
        limits = (f"適用權重 {applicable:g} 中，至少一筆引文相符 {quotation_weight:g}，相符引文涵蓋必要證據項目 {sufficient_weight:g}，AI 已評 {covered:g}。"
                  "證據項目依文字線索初篩，不代表事實查證。外部原件未查閱。"+limits)
    kpis = []
    metrics = reply.get("kpis")
    for metric in metrics if isinstance(metrics,list) else []:
        metric, (_, _, metric_ok) = resolve(metric, original, Counter(), index)
        label, value = field(metric,"label"), field(metric,"value")
        quote = field(metric,"quote")
        if (re.search(r"排放|用水|取水|能源|用電|耗能|emission|water|energy|electricity",label,re.I)
                and not re.search(r"目標|強度|減量|target|intensity|reduction",quote,re.I)
                and re.fullmatch(r"\d+(?:,\d{3})*(?:\.\d+)?\s*(?:kgCO[2₂]e|tCO[2₂]e|公噸二氧化碳當量|[kMGT]?Wh|[kMGT]?J|度|m[³3]|立方公尺|公秉|ML)",value)
                and year and str(year) in quote and not FUTURE.search(quote)
                and norm(label+value) in norm(quote) and metric_ok
                and not conflicts and not (warnings and re.search(r"水|water",label,re.I))):
            kpis.append((label,value,metric["page"]))
    coverage = (f"適用權重 {applicable:g}｜至少一筆引文相符 {quotation_weight:g}｜"
                f"相符引文涵蓋必要證據 {sufficient_weight:g}｜AI 已評 {covered:g}｜待評 {applicable-covered:g}。暫評衡量揭露品質，不代表法規合規。") if with_ids else ""
    priorities = [g for g in gaps if "｜明示缺失" in g] + [c for c in conflicts if c not in corrections] + table_notes
    priorities.extend(fact+action for fact,action in alerts)
    priorities.extend(sorted(progress,key=lambda x: not x.startswith("當年未達標")))
    if progress:
        priorities.append("年度目標落差不等同違法；未到期目標僅呈現進度。")
    priorities.extend(note for note in totals if "矛盾" not in note)
    priorities.extend(ai_priorities)
    priorities.extend("待核實｜"+g for g in gaps if "｜明示缺失" not in g)
    for item in findings.values():
        if (item.get("model_status")=="證據不足" and item["points"] is None) or item.get("issue"):
            priorities.append(f"待核實｜{item['criterion']}：{item.get('issue') or item.get('reason') or '缺乏可定位資料'}")
    priorities = list(dict.fromkeys(priorities))
    if with_ids and covered:
        limits += " 暫評依具體判讀及可定位佐證計分，部分相符或未核實時仍需回查原頁。"

    return dict(crosscheck=crosscheck,disputed_values=disputed_values,arithmetic=totals,warnings=warnings,table_notes=table_notes, alerts=alerts, progress=progress, parent=parent,
                kind=kind, version=VERSION, screening=screened, coverage=coverage, facts=facts, priorities=priorities,
                profile=profile, basic=basic, score=score, covered=covered, earned=earned, corrections=corrections,
                matched=matched_weight, quotation_weight=quotation_weight, sufficient_weight=sufficient_weight,
                applicable=applicable, categories=categories, findings=findings,
                summary=summary, gaps=gaps, actions=actions, conflicts=conflicts, total=total,
                comparisons=comparison_details, extra=extra, limits=limits, kpis=kpis)


def _current_period(text, crosscheck):
    """保留其他當年未達事項，只修正同一指標被誤當已到期的結論。"""
    if "超出列示精度" in crosscheck.get("E1",""):
        text = re.sub(r"[^。；！？\n]*(?:四捨五入|精度差異)[^。；！？\n]*",
                      lambda m: "排放摘要與分項加總的差額超出列示精度，成因待核" if re.search(
                          r"排放|CO[₂2]e|公噸|前頁彙整",m[0]) else m[0],text)
    if not crosscheck.get("T2"):
        return text
    def qualify_progress(match):
        line = match[0]
        if re.search(r"里程碑|階段性|不宜|不能|尚未到|當年目標|年度子目標|採購|用水|用電",line):
            return line
        deadlines = re.findall(r"(20\d\d)\s*年(?:度)?(?:減量|減碳)?目標",line)
        if "人均碳排" not in line or any(y+" 年目標" not in crosscheck["T2"] for y in deadlines):
            return line
        line = re.sub(r"碳排放未達目標[:：]|當年未達｜","人均碳排期中追蹤｜",line)
        return re.sub(r"(?:未達成?|未能達成?|未完成)(?:\s*20\d\d\s*年)?"
                      r"(?:人均減碳\s*[\d.]+%\s*之)?(?:年度|短期|減量|減碳|預定|最終)*(?:目標進度|目標|標|趨勢|進度)",
                      "目前屬期中進度，最終達標待核",line)
    return re.sub(r"[^。；！？\n]+",qualify_progress,text)


def _qualify_filing(text):
    """出版與申報是兩個事件，單份報告無法獨立證明已完成申報。"""
    return re.sub(r"(?<!未)(?<!不)(?<!不等於)(?<!尚未)(?:並|且)?(?:已(?:依法|如期|按規定)?(?:完成)?|完成)申報(?!日期|時點|期限)",
                  "（申報完成與否須核對回執）",text)


def _qualify_assurance(text):
    return re.sub(r"(?:全部|所有|全數)?(?:數據|資料|資訊)(?:均|皆|全數|全部|都)(?:已)?(?:經|由)(?:會計師|第三方)?(?:完成|進行)?有限確信",
                  "有限確信僅涵蓋意見書列明的標的，未核實全部數據",text)


def _model_report(reply, original, registry, local, require_ids):
    """顯示原始評級；只沿用量表加總。核對結果只影響警示及引文統計。"""
    kind = reply["type"]
    crosscheck = local.get("crosscheck",{})
    revised_actions = set()
    review_full = []
    rows = [r for r in (reply.get("checks") or []) if isinstance(r,dict)]
    ids,with_ids,grouped,unused = _group(kind,rows,require_ids)
    targets = _target_checks([rs[0] for rs in grouped.values() if len(rs)==1 and rs[0]]) if ids else {}
    findings, categories, actions, priorities, notes = {}, [], [], [], []
    earned = covered = matched = Decimal(0)
    applicable = Decimal(100)
    if not local:
        notes.append("本機核對未完成。下列內容均為 AI 判讀，請回查 PDF 原頁。")
    for category,weight,*criteria in RUBRICS[kind]:
        cap = Decimal(weight)
        part = cap/2
        got = assessed = Decimal(0)
        lines = []
        for criterion in criteria:
            code = ids.get(criterion,criterion)
            matches = grouped.get(criterion,[])
            item = local.get("findings",{}).get(code,{})
            if len(matches)!=1 or matches[0] is None:
                issue = "缺漏" if not matches else ("重複" if len(matches)>1 else "對應錯誤")
                findings[code] = dict(criterion=criterion,issue=issue,points=None)
                lines.append(f"- {code} {criterion}：資料{issue}，保留分數。")
                unused.extend((r,issue) for r in matches if r)
                continue
            row = matches[0]
            interim = False
            if code in ("T1","T2") and crosscheck.get("T2"):
                target_row = row.get("target")
                metric = field(target_row,"metric") or field(row,"context")
                due = re.search(r"20\d\d",field(target_row,"deadline"))
                interim = ("人均碳排" in metric and not re.search("採購|用水|用電",metric)
                           and (not due or due[0]+" 年目標" in crosscheck["T2"]))
                if interim:
                    row = dict(row)
                    for key in ("reason","review","advice","consistency","basis","context"):
                        value = field(row,key)
                        if re.search("未達|未能達|未完成",value) and not re.search("里程碑|階段性|尚未到|不能",value):
                            if key=="advice":
                                revised_actions.add(criterion+"："+item.get("advice",""))
                            row[key] = ("請環境管理單位逐年核對基期與當期排放源及人數分母，"
                                        "每項差異均需說明是否重編，另列到期年度追蹤結果。" if key=="advice"
                                        else "人均碳排仍在目標期內，須分開追蹤本期進度及最終達成情形。")
            if code=="E1" and "超出列示精度" in crosscheck.get("E1",""):
                row = dict(row)
                for key in ("reason","review","consistency"):
                    row[key] = _current_period(field(row,key),crosscheck)
            status = field(row,"status")
            points = _points(status,part)
            result = "保留分數"
            if status=="不適用":
                cap -= part
                applicable -= part
                result = "排除權重"
            elif points is not None:
                result = f"AI 暫評 {points:g}／{part:g}"
                got += points
                assessed += part
                if item.get("has_match"):
                    matched += part
            title = f"{code} {criterion}" if ids else criterion
            reason = _qualify_assurance(field(row,"reason"))
            lines.append(f"- {title}｜AI 判讀：{status or '待確認'}｜{result}。{reason}")
            target, target_warning = targets.get(code,("",""))
            if target:
                lines.append("  - 目標對照："+target)
            if field(row,"context"):
                lines.append("  - 評估口徑："+field(row,"context"))
            details = row.get("requirement_details",[]) if ids and "requirements" in row else []
            for purpose,note,_,verified in item.get("references",[]):
                if verified and purpose in ("執行紀錄（同表核對）","量化實績（同頁核對）"):
                    name = purpose.split("（")[0]
                    page = note.split("，",1)[0]
                    details = [d.replace("引文未核實","AI 引文未核實，"+page+" 另有原文佐證")
                               if d.startswith(name+"｜") else d for d in details]
            lines.extend("  - 揭露要件："+detail for detail in details)
            if item.get("baseline_source"):
                lines.append("  - 基準值核對："+item["baseline_source"])
            _,dispute = conflict_state(row)
            warning = item.get("conflict") or dispute
            if not local:
                warning = "本機核對未完成。"+dispute
            fixes = [msg for msg in local.get("corrections",[]) if code in msg]
            if code in crosscheck and (code!="T2" or interim):
                fixes.append(crosscheck[code])
            if code=="E1" and local.get("parent"):
                fixes.append("原表欄位核對："+local["parent"])
            if fixes:
                warning = " ".join(filter(None,[warning,*fixes]))
            missing = item.get("verified_missing",[])
            if status=="充分" and details and local:
                if missing or not item.get("sufficient") or code in crosscheck:
                    review_full.append(code)
                if code=="T1" and not item.get("baseline_source") and any(d.startswith("基準值｜") and re.search(r"20\d\d\s*年",d)
                                      and not re.search(r"\d\s*(?:噸|tCO|%|度|公升|公斤|GJ|元)",d) for d in details):
                    warning += " 基期年份不等同基準值，請補核相同邊界、分母與單位的人均或總量基準實績。"
                    if code not in review_full:
                        review_full.append(code)
                if item.get("sufficient") and any("引文未核實" in d for d in details):
                    lines.append("  - 個別引文未完全匹配，必要要件另有相符原文，詳見本機核對。")
                if missing:
                    warning += " 滿分要件尚待原文支持："+"、".join(missing)+"。"

            if not warning and item.get("missing"):
                warning = "目前引文未能支持："+"、".join(item["missing"])
            elif not warning and item.get("evidence_label") not in ("原文相符","不適用"):
                warning = "未獨立核實"+("："+"、".join(missing) if missing else "，請回查原頁。")
            elif not warning and with_ids and points is not None and not field(row,"review"):
                warning = "模型未提供缺口檢視，評級理由仍待核對。"
            if target_warning:
                warning = " ".join(filter(None,[warning,target_warning]))
            if dispute and dispute not in warning:
                warning += " "+dispute
            if warning:
                lines.append(f"  - ⚠ 本機提醒：{warning}（保留 AI 原判）")
            if not reason:
                lines.append("  - ⚠ 模型未提供評分理由。")
            for key,label in (("basis","評估依據"),("consistency","一致性"),("review","缺口檢視"),("advice","改善建議")):
                value = field(row,key)
                if key=="consistency":
                    value = qualify(value)
                if value:
                    lines.append(f"  - {label}：{value}")
            advice, review = field(row,"advice"), field(row,"review")
            if not advice and code in ("S1","S2") and re.search("商品管理單位|客戶服務單位",item.get("advice","")):
                advice = item.get("advice","")
                if advice:
                    lines.append("  - 本機補充建議："+advice)
            if advice:
                actions.append(f"{title}：{advice}")
            if review.startswith(("重大風險｜","當年未達｜","揭露限制｜")) or status in ("大致充分","部分","基本揭露","明示缺失","證據不足"):
                priorities.append(f"AI 判讀｜{title}：{review or reason} {advice}".rstrip())
            if item.get("conflict") or dispute:
                priorities.append(f"待核實｜{title}：{warning}")
            # 主文只列模型在本項明列的來源，不把自動找回的引文配給其他發現。
            support = row.get("support")
            refs = [row]+(support if isinstance(support,list) else [])
            seen = set()
            for ref in refs:
                page,quote = field_page(ref,original),field(ref,"quote")
                if (not page and not quote) or (page,quote) in seen:
                    continue
                seen.add((page,quote))
                label = "AI 引用（評分依據）" if ref is row else "補充佐證（"+(field(ref,"purpose") or "其他")+"）"
                lines.append(f"  - {label}：{page or '頁碼待確認'}")
                if not local and quote:
                    notes.append(f"{title}｜模型提供，未核實：{quote}")
            label = item.get("evidence_label","尚未核實")
            lines.append(f"  - 本機核對：{label}")
            notes.append(f"{title}｜{label}。{warning or ''}")
            if missing:
                notes.append("  - 必要證據待查："+"、".join(missing))
            if item.get("citation"):
                notes.append("  - "+item["citation"])
            for purpose,note,_,_ in item.get("references",[]):
                notes.append(f"  - {purpose or '補充佐證'}：{note}")
            findings[code] = dict(item,criterion=criterion,status=status,model_status=status,points=points,
                                  reason=reason,advice=advice,result=result,warning=warning,requirement_details=details)
        categories.append(_category(category,got,assessed,cap,lines))
        covered += assessed
        earned += got
    score,total = _total(earned,covered,applicable,matched)
    raw_profile = reply.get("profile")
    raw_profile = raw_profile if isinstance(raw_profile,dict) else {}
    profile = local.get("profile") or {k:field(raw_profile.get(k),"value") or field(raw_profile,k) or "待確認"
                                       for k in ("公司","年度","邊界")}
    basic = list(local.get("basic",[])) or [f"- {k}：{v}（AI 判讀）" for k,v in profile.items()]
    def disputed(label, value):
        # 僅收起有爭議的同一數值，詳列於摘要，保留其他指標及明細表數值。
        numeric = re.match(NUMBER,value.strip())
        if not numeric:
            return False
        for metric, amount in local.get("disputed_values",()):
            dimension = r"自來水|取水|用水|water" if metric=="水" else r"排放|CO[₂2]|emission"
            if number(numeric[0])==amount and re.search(dimension,label+value,re.I):
                return True
        return False

    kpis = [item for item in local.get("kpis",[]) if not disputed(item[0],item[1])]
    for metric in reply.get("kpis") or []:
        label,value = field(metric,"label"),field(metric,"value")
        if disputed(label,value):
            continue
        if label and value and not any((label,value)==pair[:2] for pair in kpis):
            basic.append(f"- AI 指標，未核實｜{label}：{value}（{field_page(metric,original) or '頁碼待確認'}）")
    comparisons = []
    checked = iter(local.get("comparisons",[]))
    for row in reply.get("comparisons") or []:
        reason = _qualify_assurance(field(row,"reason"))
        if not reason:
            continue
        check,source = next(checked,("",None))
        requirement = field(row,"requirement")
        if not local:
            candidate = registry.get(field(row,"source"))
            if candidate and requirement and any(r.id==requirement and r.url==candidate["url"] for r in rules()):
                source = candidate
        warning = "" if source and local else "⚠ 來源與條次尚待核對。"
        if source and requirement:
            line = next((s for s in local.get("screening",[]) if s.startswith(requirement+" ")), "")
            if line:
                decision = line.split("｜")[2]
                warning = "本機初篩："+decision
                if requirement.startswith(("TW-","OTC-")):
                    expected = "上市" if requirement.startswith("TW-") else "上櫃"
                    current = local["facts"].get("上市櫃")
                    if current in ("上市","上櫃") and current!=expected and local["facts"].get("推定掛牌"):
                        reason = f"文件指向{current}市場，掛牌待核。本條僅供市場比較，不推定為公司義務。"
                        if requirement in ("TW-01","OTC-02"):
                            reason += "中文版報告另見 " + ("OTC-02" if current=="上櫃" else "TW-01") + "。"
                    elif decision.startswith("不適用"):
                        reason = "市場別不符，原比較不作為本公司義務。"
                        other = {"TW-01":"OTC-02","OTC-02":"TW-01"}.get(requirement)
                        if other and local["facts"].get("上市櫃") in ("上市","上櫃"):
                            reason += f"中文版報告請參照下方 {other}，發布不等於完成申報。"
                    elif re.search(r"已(?:按規定|依法|遵循|依此規定|完成申報)|符合.{0,20}(?:要求|規定|規範)|已合規",reason):
                        reason = "報告發布不足以證明依法申報，請核對申報回執與適期條文。"
        if re.search(r"違法|違規|違反|不符合|未遵循|未依規定",reason):
            warning += " ⚠ 尚未證實違規。請先確認適用對象、有效版本及實際履行紀錄，不能以引文不足認定違法。"
        elif "合規主張尚未核實" in check:
            warning += "⚠ 合規主張尚未核實。"
        if requirement.startswith("TW-") and re.search(r"已依法|已依此規定|已遵循|完全符合",reason):
            warning += " 報告本身無法證明依法申報，仍須核對適期條文及申報回執。"
        if requirement.startswith(("TW-","OTC-")) and "市場別不符" not in reason:
            reason = _qualify_filing(reason)
        comparisons.append((f"AI 比較，非合規認證｜{requirement} {reason} {field_page(row,original)} {warning}",source))
        if check:
            notes.append(check)
    summary = _qualify_filing(_current_period(field(reply,"summary"),crosscheck))
    summary = _qualify_assurance(summary)
    if not summary or summary in ("未提供摘要。","未提供摘要","無"):
        summary = "模型未提供摘要，以下摘錄逐項判讀。\n"+"\n".join(
            f"{code}：{item['reason']}" for code,item in findings.items() if item.get("reason"))
    if local:
        alerts = list(dict.fromkeys([*crosscheck.values(),*local["warnings"],*local["corrections"],*local["table_notes"],*local["progress"]]))
        if alerts:
            summary += "\n\n⚠ 本機對照提醒，若與 AI 敘述不同請以原頁為準。\n"+"\n".join(alerts)
        if local["conflicts"]:
            summary += "\n⚠ 部分數據或佐證有疑義，請對照逐項警示及本機核對。"
        notes.extend(local["arithmetic"])
        notes.extend(local["conflicts"])
        notes.extend(fact+action for fact,action in local["alerts"])
        notes.extend(_current_period(line,crosscheck) for line in local["actions"] if line not in revised_actions)
    else:
        summary += "\n⚠ 本機核對未完成，以上內容未獨立核實。"
    confidence = (f"本機引文相符權重 {local['quotation_weight']:g}｜必要證據涵蓋 {local['sufficient_weight']:g}"
                  if local else "本機核對未完成")
    coverage = f"AI 已評 {covered:g}／{applicable:g}｜{confidence}。AI 暫評非合規認證。"
    if review_full:
        coverage += " 滿分但佐證仍需核對的項目："+"、".join(review_full)+"。"
    if any(item.get("requirement_details") for item in findings.values()):
        coverage += " 要件充分、部分、明示缺失分別計 100%、50%、0%，適用要件等權平均。未知則該項待評。要件頁碼由 AI 提供。"
    return dict(kind=kind,version=VERSION,profile=profile,basic=basic,summary=summary,score=score,total=total,
                applicable=applicable,covered=covered,earned=earned,matched=matched,coverage=coverage,
                categories=categories,findings=findings,actions=actions,priorities=priorities,kpis=kpis,
                extra=[f"{issue}｜{field(r,'id')} {field(r,'criterion')}｜AI 原判：{field(r,'status') or '待確認'}。"
                       f"{field(r,'reason')} {field(r,'advice')}" for r,issue in unused],
                comparisons=comparisons,verification=notes,conflicts=local.get("conflicts",[]),
                screening=local.get("screening",[]),facts=local.get("facts",{}),
                quotation_weight=local.get("quotation_weight"),sufficient_weight=local.get("sufficient_weight"),
                limits="AI 暫評依原始評級換算。引文相符只表示文字出現在 PDF，不等於支持結論。未查閱外部原件，法規適用性僅供初篩。")


def field_page(row, original):
    page = row.get("page") if isinstance(row,dict) else None
    return f"PDF 第 {page} 頁" if type(page) is int and 1<=page<=len(original) else ""


def assessment(reply, original, registry, *, require_ids=False):
    if not isinstance(reply,dict) or reply.get("type") not in (*RUBRICS,"不相關"):
        raise ValueError("分類或評分回覆無效。")
    if reply["type"]=="不相關":
        return dict(kind="不相關",version=VERSION)
    rows = reply.get("checks")
    if isinstance(rows,list):
        rows = [_review_row(row) for row in rows if isinstance(row,dict)]
        reply = {**reply,"checks":rows}
    if reply["type"]=="永續報告書" and isinstance(rows,list) and (
            require_ids or any(isinstance(row,dict) and "id" in row for row in rows)):
        # 在分流前只對應一次，保留原回覆以及各欄位的評級、引文和說明。
        checks = list(_canonical_checks(rows))
        # 舊版回覆整批沒有 requirements，保留原判；新版缺列不可回退到整體評級。
        if any("requirements" in row for row in checks):
            index = [normalize(text) for text in original]
            checks = [_rate_requirements(row,original,index) for row in checks]
        reply = {**reply,"checks":checks}
    try:
        local = verify_assessment(reply,original,registry,require_ids=require_ids)
    except Exception:
        logging.getLogger(__name__).warning("PDF verification unavailable")
        local = {}
    return _model_report(reply,original,registry,local,require_ids)


def markdown(data):
    if data["kind"] == "不相關":
        return f"# Sustainability AI\n\n分析版本 {data['version']}\n\n## 不相關文件\n此文件未辨識為永續報告或溫室氣體盤查，不予評分。"
    lines = [
        "# Sustainability AI", "", f"分析版本 {data['version']}", "", f"## {data['kind']}｜{data['total']}", "", "## 執行摘要",
        data["summary"], "", "## 揭露品質評分（AI 暫評）",
        data["coverage"], "", f"已評權重 {data['covered']:g}／{data['applicable']:g}，其中引文與指定頁文字相符的權重為 {data['matched']:g}。",
        "各類兩項等權。" + "、".join(f"{label} {rate:.0%}" for label,rate in RATES.items())
        + "。證據不足保留分數，AI 判為不適用的項目排除後換算。", "",
    ]
    lines.extend("- " + detail for _,_,detail,_ in data["categories"])
    lines.extend(["", "## 報告基本資料", *data["basic"]])
    for label,value,page in data["kpis"]:
        lines.append(f"- {label}：{value}（PDF 第 {page} 頁）")
    if data["priorities"]:
        lines.extend(["", "## 優先發現與改善", *("- "+p for p in data["priorities"])])
    for category,_,_,details in data["categories"]:
        lines.extend(["", "### " + category, *details])
    if data["extra"]:
        lines.extend(["", "## 未納入計分的分析", *data["extra"]])
    lines.extend(["", "## 台灣與國際規範"])
    for explanation, src in data["comparisons"]:
        lines.append("- " + explanation)
        if src:
            lines.append(f"  - [{src['title']}]({src['url']})，{src['section']}，{src['version']}，{src['obligation']}。")
    if not data["comparisons"]:
        lines.append("缺乏可核對的比較資料。")
    lines.extend(["",f"### 適用性初篩（{len(data['screening'])} 項）",""])
    lines.extend("- "+line for line in data["screening"])
    if data.get("verification"):
        lines.extend(["", "## 本機嚴格核對（補充）", *data["verification"]])
    return "\n".join([*lines, "", "## 判讀限制", data["limits"]])


def render(reply, original, registry, *, dashboard=None, require_ids=False):
    data = assessment(reply, original, registry, require_ids=require_ids)
    if dashboard is not None:
        dashboard.clear()
        if data["kind"] != "不相關":
            dashboard.update(data)
    return markdown(data)


def _prepare_prompt():
    registry={f"S{i}":r for i,r in enumerate(sources(),1)}
    context={k:{f:r.get(f) for f in ("title","section","version","audience","obligation","published","effective","evidence")} for k,r in registry.items()}
    for rule in rules():
        for source_id, source in registry.items():
            if source["url"] == rule.url:
                context[source_id].setdefault("requirements",{})[rule.id] = [rule.article,rule.method,rule.effective]
    prompt=(ROOT/"pdf_prompt.txt").read_text("utf8")+"\n"+json.dumps({"永續子項代碼":CRITERIA,"必要揭露要件":REQUIREMENTS,"量表":RUBRICS,"官方來源":context},ensure_ascii=False)
    return prompt, registry


class _UploadError(Exception):
    pass


@contextmanager
def _pdf_part(client, data):
    if len(data) <= INLINE_LIMIT:
        yield types.Part.from_bytes(data=data, mime_type="application/pdf")
        return

    with BytesIO(data) as stream:
        remote = client.files.upload(file=stream, config={"mime_type":"application/pdf"})
    name = remote.name
    if not name:
        raise _UploadError
    try:
        for _ in range(5):
            if remote.state != types.FileState.PROCESSING:
                break
            sleep(2)
            remote = client.files.get(name=name)
        if remote.state == types.FileState.PROCESSING:
            raise TimeoutError
        if (remote.state != types.FileState.ACTIVE or not remote.uri or remote.name != name
                or remote.mime_type != "application/pdf" or remote.size_bytes != len(data)):
            raise _UploadError
        yield types.Part.from_uri(file_uri=remote.uri, mime_type="application/pdf")
    finally:
        try:
            client.files.delete(name=name)
        except Exception:
            # 不覆蓋原始分析結果或例外，也不記錄遠端識別碼。
            logging.getLogger(__name__).warning("PDF remote cleanup unconfirmed")


def _failure(exc, stage, code):
    # 僅比對已知錯誤，不將 SDK 原文、請求或回覆寫入日誌。
    if code in (401,403) or (code == 400 and re.search(
            r"API_KEY_INVALID|API key not valid|invalid api key", str(exc), re.I)):
        return "AUTH", "分析服務憑證無效或權限不足，請通知管理者。"
    if code == 429:
        return "HTTP429", "已達請求頻率或免費額度上限，請稍後再試。"
    if code == 503:
        return "HTTP503", "分析服務暫時無法使用，請稍後再試。"
    if code in (408,504) or isinstance(exc, TimeoutError) or any(
            cls.__name__ == "TimeoutException" and cls.__module__.split(".")[0] in ("httpx","httpx2")
            for cls in type(exc).__mro__):
        return "TIMEOUT", ("PDF 上傳或處理逾時，尚未開始分析。" if stage == "upload"
                           else "分析請求逾時，未取得完整結果。")
    if code == 413:
        return "HTTP413", "服務拒絕接收過大的請求，請確認 PDF 未超過 50 MB。"
    if stage == "upload" and code in (None,400):
        return "UPLOAD", "無法確認完整 PDF 已上傳並可供分析，請確認文件未加密且格式正確。"
    if code == 400 and "schema" in str(exc).lower():
        return "REQUEST_SCHEMA", "分析服務未接受指定的回覆格式。"
    if code:
        return f"HTTP{code}", "分析服務未能完成請求。"
    if isinstance(exc, json.JSONDecodeError):
        return "JSON", "分析回覆無法解析為 JSON。"
    if isinstance(exc, ValidationError) or stage == "schema":
        return "SCHEMA", "分析資料結構未通過驗證。"
    return "INTERNAL", "分析程式發生內部錯誤，請通知管理者。"


def check_upload_privacy(original):
    """聯絡管道本身不足以判定個資。只攔截有個人語境的欄位，不記錄命中值。"""
    personal = re.compile(
        r"(?:身分證|身份證|居留證)(?:統一)?(?:字號|號碼|號)?\s*[:：]?\s*[A-Za-z][1289]\d{8}(?!\d)"
        r"|(?:個人手機|私人手機|私人行動電話)\s*[:：]?\s*(?:09|\+886[- ]?9)\d{2}[- ]?\d{3}[- ]?\d{3}(?!\d)"
        r"|(?:私人|個人)(?:電子郵件|電子信箱|信箱|電郵|email)\s*[:：]\s*[\w.+-]{1,64}@[\w.-]{1,253}\.[a-z]{2,}"
        r"|(?:聯絡人|承辦人|姓名)[:：][ \t]*(?![一-鿿]*(?:公司|金控|銀行|企業|中心|單位|部門|團隊|辦公室|專線|客服|信箱|小組|窗口|部|處|科|組)(?=\s|[,，。;；、]|$))"
        r"(?!不公開|已遮蔽|未提供)[一-鿿]{2,4}(?=\s|[,，。;；、]|$)",re.I)
    if any(personal.search(page) for page in original):
        raise ValueError("文件含疑似個人姓名、識別碼或私人聯絡資料，未送至 AI 平台。請確認內容並改用不含個資的版本。")


def analyze_pdf(data,key, *, dashboard=None):
    if not key:
        raise ValueError("尚未設定分析服務金鑰。")
    original=pages(data)
    check_upload_privacy(original)
    start = monotonic()
    stats = {"pages":len(original), "pdf_bytes":len(data)}
    stage = "prepare"
    failure = None
    try:
        prompt, registry = _prepare_prompt()
        schema = response_schema()
        stats.update(prompt_bytes=len(prompt.encode()), schema_bytes=len(json.dumps(schema).encode()))
        stage = "request"
        with genai.Client(api_key=key,vertexai=False,http_options=types.HttpOptions(
                timeout=90000,retry_options=types.HttpRetryOptions(attempts=1))) as client:
            if len(data) > INLINE_LIMIT:
                stage = "upload"
            with _pdf_part(client, data) as part:
                stage = "request"
                response=client.models.generate_content(model=MODEL,contents=[prompt,part],
                    config=types.GenerateContentConfig(temperature=0,response_mime_type="application/json",
                        response_json_schema=schema,max_output_tokens=16384))
        stage = "response"
        usage = getattr(response, "usage_metadata", None)
        for name in ("prompt_token_count","candidates_token_count","thoughts_token_count","total_token_count"):
            value = getattr(usage, name, None)
            if type(value) is int:
                stats[name] = value
        reason = response.candidates[0].finish_reason if response.candidates else None
        stats["finish"] = next((r.name for r in types.FinishReason if r == reason), "UNKNOWN")
        if reason == types.FinishReason.MAX_TOKENS:
            failure = "TRUNCATED", "分析輸出達長度上限，報告遭截斷。"
        elif not response.candidates:
            failure = "NO_RESULT", "分析服務未傳回候選結果。"
        elif reason != types.FinishReason.STOP:
            failure = "INCOMPLETE", "分析服務提前停止，報告未完成。"
        else:
            text = response.text
            if not text or not text.strip():
                failure = "EMPTY", "分析回覆沒有文字內容。"
            else:
                stage = "json"
                reply = json.loads(text)
                stage = "schema"
                # 保留缺項報告，拒絕無法辨識的分類與錯誤的評分容器。
                if not isinstance(reply, dict) or reply.get("type") not in (*RUBRICS, "不相關") or (
                        reply["type"] != "不相關" and not isinstance(reply.get("checks", []), list)):
                    raise ValueError
                stage = "render"
                return render(reply,original,registry,dashboard=dashboard,require_ids=True)
    except Exception as e:
        code = getattr(e,"code",None)
        if type(code) is int and 400 <= code <= 599:
            stats["http"] = code
        failure = _failure(e,stage,stats.get("http"))
    tag, message = failure
    logging.getLogger(__name__).warning("PDF failure %s stage=%s ms=%d %s",
        tag,stage,int((monotonic()-start)*1000),stats)
    raise ValueError(f"{message}（{tag}）") from None
