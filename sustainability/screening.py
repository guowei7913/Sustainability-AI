"""文件分流：標題／主題、敘述或表格結構、期間或量化資料。"""
import re

GROUPS = {
    "永續報告書": (r"永續報告|sustainability report", r"重大主題|利害關係人|用水|廢棄物|stakeholder|water|waste"),
    "組織型溫室氣體盤查報告": (r"盤查報告|ghg inventory|greenhouse gas inventory",
                         r"組織邊界|營運邊界|organizational boundar|operational control"),
    "碳盤查清冊": (r"排放係數|排放源|emission factor|ghg emissions by scope",
                  r"活動數據|範疇一|scope 1|scope 2|燃料"),
}


def screen(rows):
    findings = {}
    for label, patterns in GROUPS.items():
        evidence = []
        for pattern in patterns:
            for loc, text in rows:
                hit = re.search(pattern, text, re.I)
                if hit:
                    evidence.append((loc, hit.group()))
                    break
        if len(evidence) < 2:
            continue
        for loc, text in rows:
            measured = re.search(r"\d[\d,.]*\s*(?:%|公噸|公斤|噸|kwh|kg|mtco|tco|metric tons)", text, re.I)
            tabular = "!" in loc and re.fullmatch(r"\d+(?:\.\d+)?", text)
            narrative = re.search(r"(?:19|20)\d{2}", text) and len(text) >= 60 and re.search("[。.!?]", text)
            sentence = re.search(r"[。.!?]", text) and len(text.split()) >= 6
            chinese_sentence = re.search(r"[。！？]", text) and len(text) >= 16
            if tabular or narrative or (measured and (sentence or chinese_sentence)):
                evidence.append((loc, measured.group() if measured else text[:100]))
                findings[label] = evidence
                break
    if findings:
        return next(iter(findings)) if len(findings) == 1 else "混合型文件", findings
    story = any(re.search("從前|很久以前|once upon a time", text, re.I) for _, text in rows)
    return ("不相關文件" if story else "資訊不足或無法判定"), {}
