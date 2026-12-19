"""可替換的 AI 介面。V0.1 沒有網路實作。"""

from typing import Protocol


class AIProvider(Protocol):
    def summarize(self, evidence: tuple[str, ...]) -> str: ...
