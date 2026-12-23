"""版本化規則與可重現的證據初審；採用準則及個案條件須由使用者確認。"""
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re

from .search import search


@dataclass(frozen=True)
class Rule:
    id: str
    standard: str
    version: str
    effective: str | None
    condition: str
    url: str
    article: str
    title: str
    terms: str
    method: str
    dependencies: tuple = ()

    def uses(self, url):
        return url == self.url or url in self.dependencies


def rules():
    groups = json.loads(Path(__file__).with_name("rulebook.json").read_text("utf-8"))
    return [Rule(**{k:v for k,v in group.items() if k != "checks"}, **item)
            for group in groups for item in group["checks"]]


def suggestions(db, identity_evidence=None):
    patterns = {"報告年度": r"(20\d{2})\s*(?:年(?:度)?永續報告|Environmental Sustainability Report)",
                "盤查年度": r"盤查年度[：:\s]*(20\d{2})", "所在地": r"(?:總部|所在地)[：:\s]*(台灣|臺灣)",
                "產業": r"產業別[：:\s]*(製造業|非製造業)", "上市櫃": r"^(?:本公司(?:目前(?:為|是)|現為|為|是)|本公司上市櫃狀態[：:])\s*(上市|上櫃)(?:公司)?[。.]?$",
                "規模": r"實收資本額[：:\s]*([^\r\n。]{2,32})",
                "納管": r"公告納管[：:]\s*(是|否)", "指定查驗": r"指定查驗[：:]\s*(是|否)",
                "組織邊界": r"組織邊界[：:]([^\r\n。]{2,60})"}
    found, conflicts = {}, set()
    for loc, text in db.execute("SELECT location,body FROM passages LIMIT 50"):
        if re.search(r"本公司[^。！？\n]{0,16}(?:並非|不是|已非|不再|尚未|未)(?:上市|上櫃)",text):
            conflicts.add("上市櫃")
        for sentence in re.split(r"[。！？\r\n]+", text):
            sentence = sentence.strip()
            own = re.search(r"本公司|本集團|our company|we (?:are|were|have|ceased)",sentence,re.I)
            listing = re.search(r"上[市櫃]|下[市櫃]|終止掛牌|(?:de)?listed|listing",sentence,re.I)
            if listing and identity_evidence is not None:
                identity_evidence.append((loc,sentence[:350]))
            if listing and own and re.search(r"更正|終止|下市|下櫃|撤銷|不再|取消|已非|除牌|delisted|ceased|no longer|correction",sentence,re.I):
                conflicts.add("上市櫃")
            if listing and re.search(r"^(?:更正|correction)[:：]",sentence,re.I) and not re.search(r"供應商|客戶|子公司|supplier|customer",sentence,re.I):
                conflicts.add("上市櫃")
            if re.search(r"並非|不是|不屬|曾經|以前|曾為|過去|未來|預計|假設|引用|供應商|客戶|子公司|他公司|表示|[「」『』“”]",sentence):
                continue
            for field, pattern in patterns.items():
                match = re.search(pattern, sentence)
                if match:
                    if field in found and found[field][0] != match[1]:
                        conflicts.add(field)
                    found.setdefault(field,(match[1],loc,sentence[:350] if len(sentence)<=350 else match[0]))
    for field in conflicts:
        found.pop(field,None)
    return found


def applicability(rule, p):
    cond = rule.condition
    domestic = cond in ("上市", "上櫃", "納管")
    if domestic:
        for field, value in [("所在地", "台灣"), ("納管", "是") if cond == "納管" else ("上市櫃", cond)]:
            if not p.get(field):
                return None, f"待確認{field}"
            if p[field] != value:
                if field == "所在地":
                    return None, "境外個案須另核在台掛牌及營運據點"
                return False, f"{field}條件不符"
    elif p.get(cond) == "未採用":
        return False, "已確認未採用此準則"
    elif not p.get(cond):
        return None, "採用依據待確認"
    if rule.id in ("ENV-09", "ENV-10", "ENV-05"):
        field, target = ("產業", "製造業") if rule.id == "ENV-05" else ("指定查驗", "是")
        if not p.get(field):
            return None, f"{field}待確認"
        if p[field] != target:
            return False, f"未符合{field}條件"
    if rule.id == "OTC-01":
        if not p.get("規模") or not p.get("主張例外"):
            return None, "資本額與年報專章例外待確認"
        if p["主張例外"] == "否":
            return False, "未主張專章例外"
    year_field = "盤查年度" if cond in ("納管", "GHG Protocol") else "報告年度"
    if not p.get(year_field):
        return None, f"{year_field}待確認"
    if cond in ("納管", "GHG Protocol") and not p.get("組織邊界"):
        return None, "組織邊界待確認"
    basis = p.get("期間起日") if cond == "ISSB" else p.get("盤查申報日" if cond == "納管" else "版本比對日")
    if rule.effective and not basis:
        # 完整報導年度已在準則生效後，僅作自願框架初篩，不推造發行日期。
        if (cond == "GRI" and p.get("GRI") == "報告編製依據" and
                f"{p[year_field]}-01-01" >= rule.effective):
            return True, "報導年度在準則生效後，發布日待核"
        return None, "需確認準則期間起日或發布／申報時點"
    if rule.effective and date.fromisoformat(basis) < date.fromisoformat(rule.effective):
        if domestic:
            return None, "缺少該時點已核實的條文版本；修訂日期不能推定義務起日"
        return False, "此準則版本當時尚未生效；提前採用須另核"
    if rule.standard == "IFRS S2" and basis and basis >= "2027-01-01":
        return None, "2027 年起之修訂適用性待核，不以原版定案"
    if cond == "GHG Protocol" and int(p[year_field]) < 2004:
        return False, "早於修訂版發布年度"
    return True, "條件依使用者確認；效力為" + ("台灣規章要求" if domestic else p[cond])


def source_impact(record, observed, status):
    ids = [r.id for r in rules() if r.uses(record["url"])]
    baseline = record.get("observed_hash")
    uncertain = "失敗" in status or not baseline or observed.get("hash") != baseline
    return ids, uncertain


from threading import BoundedSemaphore

_analysis_slots = BoundedSemaphore(2)


def analyze(db, profile, pending=()):
    if not _analysis_slots.acquire(blocking=False):
        raise ValueError("分析工作已滿，請稍後重試")
    try:
        return _analyze(db, profile, pending)
    finally:
        _analysis_slots.release()


EXCLUDED = re.compile(r"舉例|假設|範例|樣張|請勿|沒有|假如|並非|並未|尚未|不是|無效|已停用|曾經|不再|以前|教案|教材|例如|供應商表示|for example|not our|invalid|hypothetical|training example",re.I)
REPORT_CONTACT = re.compile(
    r"(?:^|[。\n])\s*(?:本(?:公司|集團)?(?:永續)?報告(?:書)?(?:諮詢|問題|詢問|聯絡)(?:窗口|信箱|電子郵件)|"
    r"(?:questions|inquiries) about (?:our|this) (?:sustainability )?report[, ]+contact)"
    r"[：:\s]+[\w.+-]+@[\w.-]+\.[a-z]{2,}(?=\s|$)",re.I)


def _analyze(db, profile, pending=()):
    results = []
    catalog = rules()
    links = {r.id: r.url for r in catalog}
    peers = {"上市":"GRI-01","上櫃":"S1-01","納管":"GHG-01","GHG Protocol":"ENV-01",
             "GRI":"S1-02","ISSB":"TW-02"}
    for r in catalog:
        on_hold = any(r.uses(url) for url in pending)
        applies, applicability_note = applicability(r, profile)
        reason = applicability_note
        status = "不適用" if applies is False else ("待人工確認" if applies is None else "證據不足")
        citations, reliable = [], []
        if applies is True:
            for term in r.terms.split("|"):
                for loc, body in search(db, term)[:3]:
                    pos = body.lower().find(term.lower())
                    quote = body[max(0, pos-70):pos+180]
                    if (loc, quote) not in citations:
                        citations.append((loc, quote))
                        if not EXCLUDED.search(body):
                            reliable.append((loc,quote))
            if citations:
                status, reason = "證據不足", "已有候選引文，請依查核方法回查完整上下文"
                excerpts = " ".join(q.lower() for _,q in citations)
                if r.id == "S2-01" and not any(t in excerpts for t in ("location-based","地點法","區域基礎")):
                    reason = "候選引文未能確認範疇二地點法數值及契約工具說明，請回查完整排放表。"
                if r.id == "GHG-02" and not any(t in excerpts for t in ("recalculat","重算","重新計算")):
                    reason = "已檢出基準年線索，候選引文仍不足以確認基準年排放資料與重算政策。"
                if r.article == "2-3 a":
                    for _, quote in reliable:
                        period = re.search(r"本報告書期間為\s*(20\d\d)\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日至\s*(20\d\d)\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", quote)
                        if period and "每年定期編製" in quote:
                            try:
                                dates = list(map(int, period.groups()))
                                if date(*dates[:3]) <= date(*dates[3:]) and str(dates[0]) == str(profile.get("報告年度")):
                                    status, reason = "符合", "引文內可核對完整年度起訖及每年編製頻率"
                            except ValueError:
                                pass
                if r.article == "2-3 c":
                    for _, quote in reliable:
                        match = re.search(r"(?:本報告書發布日期|本報告出版日期)[：:]\s*(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})(?:日|\b)", quote)
                        if match:
                            try:
                                published = date(*map(int, match.groups()))
                            except ValueError:
                                continue
                            if published.isoformat() == profile.get("版本比對日"):
                                status, reason = "符合", "明示的報告發布日與已確認日期一致"
                if r.id == "ENV-02":
                    for _, quote in reliable:
                        amount = re.search(r"年度排放總量[：:]\s*(\d+(?:\.\d+)?)\s*公噸\s*(?:CO2e|CO₂e|二氧化碳當量)", quote, re.I)
                        if amount and len(amount[1].partition(".")[2]) != 3:
                            status, reason = "可改善", "已標出公噸當量；年度總量的顯示精度須核對小數三位原表"
                if r.article == "2-3 d":
                    for _, quote in reliable:
                        if re.search(r"聯絡信箱\s*[：:]\s*\S+@\S*[,，]\S+", quote):
                            status, reason = "可改善", "原文信箱含不尋常標點，建議回查原頁並核對地址"
                        if REPORT_CONTACT.search(quote):
                            status, reason = "符合", "同一段明示本報告的諮詢窗口；投遞能力未驗證"
                if r.id == "ENV-09":
                    year = re.escape(str(profile.get("盤查年度","")))
                    boundary = re.escape(str(profile.get("組織邊界","")))
                    statement = rf"本公司[的之\s]*{year}\s*年(?:度)?[的之\s]*{boundary}[的之\s]*(?:溫室氣體)?盤查(?:清冊及報告書|報告書及清冊)[，、：:\s]*(?:本次)?查驗結果為有限保證"
                    if any(re.search(statement,q) for _,q in reliable):
                        status, reason = "疑似不符合", "當期組織邊界及清冊與報告書均明示有限保證，須回查簽署聲明"

            else:
                reason = "索引未找到可引用片段，仍須查閱圖表、附件或其他用語"
        if applies is not False and on_hold:
            status, reason = "待人工確認", "來源狀態待確認，暫停作成結論"
        results.append({"ID": r.id, "規範": r.standard, "版本": r.version, "生效": r.effective,
                        "條文": r.article, "查核項目": r.title, "適用條件": r.condition, "適用性說明": applicability_note,
                        "可選取引文": applies is True and not on_hold, "狀態": status, "原因": reason, "引文": citations, "官方來源": r.url,
                        "改善與證據要求": r.method, "證據程度": "欄位可核" if status == "符合" else "需複核",
                        "比較": DIFFERENCES[r.condition], "比較來源": links[peers[r.condition]], "限制": "僅評估此項揭露；圖表、附件及例外需人工核對"})
    return results


DIFFERENCES = {
    "上市": "上市規章要求中文版與索引；GRI 採用本身不證明已向交易所申報。",
    "上櫃": "上櫃專章例外依台灣年報規定；採用國際準則不能直接取得例外。",
    "納管": "以公告納管事業及指定查驗資格為準；GHG Protocol 組織整併邊界需個別對照。",
    "GRI": "GRI 著重組織對經濟、環境及人的影響；ISSB 聚焦影響企業前景的風險機會。",
    "ISSB": "ISSB 供資本提供者評估企業前景；台灣個案義務另依在地採用時程。",
    "GHG Protocol": "按組織整併方式與範疇報導；台灣納管事業另依核准邊界及查驗要求辦理。",
}
