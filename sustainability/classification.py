from dataclasses import dataclass

from .parsing import normalize_text


@dataclass(frozen=True)
class Classification:
    label: str
    evidence: tuple[str, ...] = ()


SIGNALS = {
    "永續報告書候選": ("永續報告書", "重大主題", "利害關係人"),
    "碳盤查文件候選": ("溫室氣體盤查", "活動數據", "排放係數"),
}


def classify(text: str) -> Classification:
    content = normalize_text(text)
    from .screening import STORY
    if STORY.search(content):
        return Classification("未辨識到相關內容，停止分析")
    if not content:
        return Classification("缺少文字")

    matches = {
        label: tuple(term for term in terms if term in content)
        for label, terms in SIGNALS.items()
    }
    candidates = [label for label, terms in matches.items() if len(terms) >= 2]
    if len(candidates) == 1:
        label = candidates[0]
        return Classification(label, matches[label])

    evidence = tuple(term for terms in matches.values() for term in terms)
    if evidence:
        return Classification("需人工判讀", evidence)
    return Classification("未辨識到相關內容，停止分析")
