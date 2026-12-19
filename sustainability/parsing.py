"""V0.1 僅接收使用者貼上的純文字。"""


def normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()
