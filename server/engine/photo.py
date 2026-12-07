"""사진에서 읽은 줄을 검수에 쓸 문구로 나눈다. 공개본에는 고르는 낱말과 줄을 잇는 규칙이 잠겨 있다(docs/LOCKED.md).

예시 사진이면 저장해 둔 묶음을 쓴다. 다른 사진은 읽은 줄을 그대로 보이고 사람이 고른다.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher

from . import replay
from .identify import NameIndex
from .ocr import Line
from .text import normalize_name

LOCKED = True
# 같은 사진도 크기를 줄여 보내면 글자나 자리가 조금 다르게 읽힌다. 숫자는 하나라도 다르면 다른 광고로 본다.
SAME_TEXT = 0.8
SAME_PLACE = 0.03


@dataclass(frozen=True)
class Phrase:
    """한 문구와 그 문구가 차지한 줄들."""

    lines: tuple[Line, ...]
    # 사람이 고르기 전에 미리 골라 둔 것인가.
    picked: bool

    @property
    def text(self) -> str:
        return " ".join(line.text for line in self.lines)


def phrases(lines: Sequence[Line]) -> list[Phrase]:
    known = _recorded(lines)
    if known is None:
        return [Phrase((line,), False) for line in lines]
    saved, places = known
    return [
        Phrase(
            tuple(replace(lines[places[i]], text=saved["lines"][i]["shown"]) for i in group["lines"]), group["picked"]
        )
        for group in saved["phrases"]
    ]


def find_product(lines: Sequence[Line], index: NameIndex) -> tuple[str, str]:
    """예시 사진에 적힌 신고 제품명과 제조사. 다른 사진은 사람이 넣는다."""
    known = _recorded(lines)
    return (known[0]["product"], known[0]["company"]) if known else ("", "")


def _recorded(lines: Sequence[Line]) -> tuple[dict, list[int]] | None:
    """저장해 둔 사진과 글자도 자리도 같은가. 같으면 저장된 줄마다 지금 읽은 줄의 순번을 돌려준다."""
    for saved in replay.recorded()["photos"]:
        places = [_find(row, lines) for row in saved["lines"]]
        if None not in places and len(set(places)) == len(places):
            return saved, places
    return None


def _find(row: dict, lines: Sequence[Line]) -> int | None:
    want = normalize_name(row["read"])
    for i, line in enumerate(lines):
        x, y = line.quad[0]
        near = abs(x - row["at"][0]) < SAME_PLACE and abs(y - row["at"][1]) < SAME_PLACE
        read = normalize_name(line.text)
        same_numbers = re.findall(r"\d+", read) == re.findall(r"\d+", want)
        if near and same_numbers and SequenceMatcher(None, read, want).ratio() >= SAME_TEXT:
            return i
    return None
