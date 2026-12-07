"""근거 문단 검색. 확정된 제품의 문서 안에서만 찾는다.

제품 범위를 먼저 좁히고 그 안에서 검색하므로 다른 제품의 비슷한 문단이 섞이지 않는다.
한국어는 조사와 띄어쓰기 때문에 낱말 단위 검색이 잘 어긋나서 글자 두세 개 조각으로 잰다.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict, PrivateAttr
from rank_bm25 import BM25Plus

from .text import normalize
from .types import SECTION_FUNCTION, Passage

_NOISE = re.compile(r"[^0-9a-z가-힣]+")
# 판정은 인정 기능성과 대조하는 일이라 기능성 문단을 앞세운다.
_SECTION_WEIGHT = {SECTION_FUNCTION: 1.0}
_OTHER_WEIGHT = 0.6
# 맞은편에 세울 인정 기능성이 하나도 없으면 '인정받지 않은 기능'이라는 말도 할 수 없다.
MIN_FUNCTIONS = 2


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for word in _NOISE.split(normalize(text).lower()):
        if not word:
            continue
        if len(word) <= 2:
            tokens.append(word)
            continue
        for size in (2, 3):
            tokens.extend(word[i : i + size] for i in range(len(word) - size + 1))
    return tokens


class PassageRetriever(BaseRetriever):
    """LangChain 검색기. 문단 목록 하나를 색인하고 질의에 가까운 순서로 돌려준다."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    passages: Sequence[Passage]
    k: int = 5
    _bm25: BM25Plus | None = PrivateAttr(default=None)
    _vocabulary: list[set[str]] = PrivateAttr(default_factory=list)

    def model_post_init(self, context) -> None:
        corpus = [tokenize(f"{p.heading} {p.text}") for p in self.passages]
        self._vocabulary = [set(tokens) for tokens in corpus]
        self._bm25 = BM25Plus(corpus) if any(corpus) else None

    def _get_relevant_documents(self, query: str, *, run_manager: CallbackManagerForRetrieverRun) -> list[Document]:
        """질의 하나를 줄바꿈으로 나눠 여러 질의로 본다. 문단마다 가장 높은 점수를 쓴다."""
        ranked = self.rank([line for line in query.split("\n") if line.strip()])
        chosen = ranked[: self.k]
        missing = MIN_FUNCTIONS - sum(1 for p, _ in chosen if p.section == SECTION_FUNCTION)
        if missing > 0:
            taken = {p.id for p, _ in chosen}
            rest = [(p, s) for p, s in ranked[self.k :] if p.section == SECTION_FUNCTION]
            rest += [(p, 0.0) for p in self.passages if p.section == SECTION_FUNCTION]
            fill: list[tuple[Passage, float]] = []
            for passage, score in rest:
                if len(fill) < missing and passage.id not in taken:
                    taken.add(passage.id)
                    fill.append((passage, score))
            chosen = [*chosen[: self.k - len(fill)], *fill]
        return [to_document(p, score) for p, score in chosen]

    def rank(self, queries: Sequence[str]) -> list[tuple[Passage, float]]:
        """글자가 겹치는 문단을 점수 순서로 전부 돌려준다. 검색기만 따로 잴 때도 쓴다."""
        if self._bm25 is None:
            return []
        best = [0.0] * len(self.passages)
        for query in queries:
            tokens = tokenize(query)
            if not tokens:
                continue
            for i, score in enumerate(self._bm25.get_scores(tokens)):
                # BM25Plus 는 겹치는 글자가 없어도 점수를 준다. 그런 문단은 찾은 것이 아니다.
                if self._vocabulary[i].isdisjoint(tokens):
                    continue
                weight = _SECTION_WEIGHT.get(self.passages[i].section, _OTHER_WEIGHT)
                best[i] = max(best[i], float(score) * weight)
        ranked = sorted(zip(self.passages, best, strict=True), key=lambda pair: -pair[1])
        return [(p, s) for p, s in ranked if s > 0]


def to_document(passage: Passage, score: float = 0.0) -> Document:
    return Document(
        page_content=passage.text,
        metadata={
            "passage_id": passage.id,
            "section": passage.section,
            "heading": passage.heading,
            "score": round(score, 3),
        },
    )
