"""以同一段原文或可重算的清冊列佐證品質評分。"""
import re
import unicodedata

from .assessment import REPORT, INVENTORY, calculate, rubric_for
from .compliance import EXCLUDED

# 每條規則要求同一小段具有全部訊號；定性描述僅給部分揭露。
CHECKS = (
    ("報導期間與範圍", (r"報告書|this report",r"20\d\d",r"至|through|to ",r"20\d\d年\d+月\d+日至20\d\d年\d+月\d+日|reporting boundary"), "已有報導期間線索，邊界及排除項仍需核對"),
    ("重大主題及其影響",(r"重大主題|material topic",r"影響|impact",r"管理|措施|management"),"已描述影響與管理，影響程度仍需核對"),
    ("量化環境績效及單位",(r"排放|污染|emission",r"\d+(?:\.\d+)?\s*(?:公斤|公噸|kg|tonnes?|噸)"),"已有數值與單位，跨期可比性仍需核對"),
    ("環境管理措施與結果",(r"改善|改造|改為|replaced",r"減少|去除|reduc",r"\d+(?:\.\d+)?\s*(?:%|噸|kg|公噸)"),"改善措施與量化成效同段揭露，仍須核對計量方法"),
    ("受影響對象與具體措施",(r"員工|同仁|社區|employees?",r"育嬰|補助|留職停薪|parental leave|補貼"),"可辨識措施及對象"),
    ("社會績效的可核對結果",(r"育嬰|職災|occupational|parental leave",r"20\d\d",r"\d+\s*(?:位|人|件|employees)"),"可核對年度與數量，仍須對照分母及口徑"),
    ("監督與問責的角色",(r"董事會|委員會|board",r"監督|審議|督導|oversee"),"揭露負責單位及職責"),
    ("治理程序及其執行情形",(r"董事會|委員會|board",r"召開|召集|開會|convened",r"審議|檢討|決議|review"),"揭露會議與檢討程序，仍須核對具體決議"),
    ("具期限及基準的目標",(r"目標|target",r"20\d\d",r"\d+\s*%"),"有年度與量化目標線索，未據此認定基準及期限完整"),
    ("達成進度及後續措施",(r"改善|改造|improv",r"實施|更換|改為|完成|implemented",r"減少|降低|reduc"),"可定位改善及執行描述，仍須比對目標差距"),
)


def local_assessment(doc, kind, carbon):
    rubric = rubric_for(kind)
    refs, entries, notes = {}, [], []
    candidates = {c:[] for c,_,_,_ in rubric}

    def record(category, criterion, grade, loc, quote, reason):
        key = f"L{len(refs)+1}"
        refs[key] = {"location":loc,"text":quote}
        candidates[category].append(key)
        entries.append(dict(criterion=criterion,grade=grade,evidence_id=key,quote=quote,
                            reason=reason,basis="明示缺失" if grade==0 else "明示揭露"))

    if REPORT[0][0] in candidates:
        ignored = {f"第 {n} 頁" for n in doc.get("coverage",{}).get("OCR",[])}
        for i,(criterion,patterns,reason) in enumerate(CHECKS):
            for loc,body in doc["rows"]:
                if loc in ignored:
                    continue
                for sentence in re.finditer(r"[^。！？!?；;]+[。！？!?；;]?",body):
                    quote=sentence.group().strip()
                    if not 12 <= len(quote) <= 600:
                        continue
                    norm=unicodedata.normalize("NFKC",quote)
                    if not EXCLUDED.search(norm) and all(re.search(p,norm,re.I) for p in patterns):
                        grade = 1
                        if i == 5:
                            total = re.search(r"(?:共有|合計|共)\s*(\d+)\s*(?:位|人|名)",norm)
                            male = re.search(r"男性(?:有|為)?\s*(\d+)\s*(?:位|人|名)",norm)
                            female = re.search(r"女性(?:有|為)?\s*(\d+)\s*(?:位|人|名)",norm)
                            if total and male and female and int(total[1]) == int(male[1])+int(female[1]):
                                grade,reason = 2,"可定位年度與措施，且兩個明示人數分項之和等於總人數。"
                        record(REPORT[i//2][0],criterion,grade,loc,quote,reason)
                        break
                else:
                    continue
                break
        advice = ["列出報導邊界內外實體及重大影響的計量方法。","並列基準期、本期數據、單位與計量方法。",
                  "補列受益人數、適用母體及可比較的前期數字。","列出監督單位、會議日期、決議及追蹤結果。",
                  "將基準值、目標值、達成期限與當期進度放在同一表格。"]
        for (category,_,_,_), action in zip(REPORT,advice):
            if candidates[category]:
                ref=refs[candidates[category][0]]
                notes.append(("待核對",category,ref["location"],"本機已定位部分揭露，尚未確認本類別的完整性。"+action))
    if INVENTORY[0][0] in candidates and carbon:
        done=[r for r in carbon if r.get("重算 tCO2e") is not None]
        if done:
            row=done[0]
            loc=row["位置"]
            for cat,criterion,fields in [
                (0,0,("組織邊界","方法")),(0,1,("年度","組織邊界")),(1,0,("排放源","Scope")),
                (2,0,("活動數據","活動單位")),(2,1,("排放係數代碼","年度","來源")),
                (3,0,("算式","重算 tCO2e")),(4,0,("憑證編號","排放源"))]:
                if all(row.get(f) for f in fields):
                    record(INVENTORY[cat][0],INVENTORY[cat][criterion+1],1,loc,
                           "；".join(str(row[f]) for f in fields),"此列有可追溯欄位；單列不能證明整份清冊完整。")
        for row in carbon:
            status=row["狀態"]
            if status=="有差異":
                msg=f"原報 {row['原報值']} {row['原報單位']}，重算 {row['重算 tCO2e']} tCO₂e。請核對活動量、係數與換算後更正申報列。"
                if not any(e["criterion"]==INVENTORY[3][2] for e in entries):
                    record(INVENTORY[3][0],INVENTORY[3][2],0,row["位置"],msg,"該列原報值與獨立重算不一致。")
                notes.append(("確認數值差異",row["排放源"],row["位置"],msg))
            elif status.startswith("缺少"):
                notes.append(("清冊欄位缺漏",row["排放源"],row["位置"],status+"；請依原始憑證或適期官方係數補列後重新驗算。"))
    rating=calculate(rubric,entries,refs,candidates,incomplete=bool(doc.get("coverage",{}).get("未辨識")))
    return rating,notes
