"""인정 기능성 원문(PRIMARY_FNCLTY)을 원료별 문구로 나눈다.

한 제품에 기능성 원료가 여럿 들어 있고 광고는 그중 하나만 말하는 일이 많다.
어느 원료의 기능성인지 나누지 못하면 비교할 짝을 잘못 고른다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .text import normalize

NO_INGREDIENT = "(원료 표기 없음)"
_BRACKET = re.compile(r"\[([^\]]+)\]")
_NUMBERED = re.compile(r"(?:^|\n)\s*\(?\d+\)\s*([^:：\n]{1,40}?)\s*[:：]")
_BLANK_LINE = re.compile(r"\n\s*\n")


@dataclass(frozen=True)
class Function:
    ingredient: str
    text: str


def parse_functions(primary_function: str) -> list[Function]:
    text = normalize(primary_function)
    if not text:
        return []
    for pattern in (_BRACKET, _NUMBERED):
        functions = _split_by_marks(text, pattern)
        if functions:
            return functions
    blocks = [b.strip() for b in _BLANK_LINE.split(text)]
    blocks = [b for b in blocks if len(b) > 3]
    if len(blocks) > 1:
        return [Function(NO_INGREDIENT, block) for block in blocks]
    return [Function(NO_INGREDIENT, text)]


def _split_by_marks(text: str, pattern: re.Pattern[str]) -> list[Function]:
    marks = [(m.group(1).strip(), m.start(), m.end()) for m in pattern.finditer(text)]
    marks = [mark for mark in marks if mark[0]]
    if not marks:
        return []
    ends = [start for _, start, _ in marks[1:]] + [len(text)]
    return [Function(name, text[end:until].strip()) for (name, _, end), until in zip(marks, ends, strict=True)]
