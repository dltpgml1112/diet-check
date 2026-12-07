"""신고 자료를 검색과 인용의 단위로 나눈다. 글자는 바꾸지 않고 자르기만 한다."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .functions import NO_INGREDIENT, parse_functions
from .text import normalize

FUNCTION = "FUNCTION"
INTAKE = "INTAKE"
STANDARD = "STANDARD"
MATERIALS = "MATERIALS"
CAUTION = "CAUTION"
REGULATION = "REGULATION"

MAX_CHARS = 280
_CIRCLED = re.compile(r"(?=[①-⑳])")


@dataclass(frozen=True)
class Chunk:
    section: str
    heading: str
    text: str


def split_product(
    *, primary_function: str, intake: str, standard: str, raw_materials: str, caution: str
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for function in parse_functions(primary_function):
        heading = "" if function.ingredient == NO_INGREDIENT else function.ingredient
        for item in _items(function.text):
            chunks.append(Chunk(FUNCTION, heading[:200], item))
    for section, text in ((INTAKE, intake), (STANDARD, standard), (CAUTION, caution)):
        chunks.extend(Chunk(section, "", part) for part in _lines(text))
    chunks.extend(Chunk(MATERIALS, "", part) for part in _wrap(normalize(raw_materials), ","))
    return chunks


def _items(text: str) -> list[str]:
    """`①…②…` 로 이어진 기능성을 하나씩 나눈다. 번호가 없으면 빈 줄로 나눈다."""
    parts = [part.strip() for part in _CIRCLED.split(text)]
    parts = [part for part in parts if part]
    if len(parts) <= 1:
        parts = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    return [piece for part in parts for piece in _wrap(part, "\n")]


def _lines(text: str) -> list[str]:
    """줄 단위 자료를 문단 길이에 맞춰 묶는다."""
    chunks: list[str] = []
    for line in normalize(text).split("\n"):
        line = line.strip()
        if not line:
            continue
        if chunks and len(chunks[-1]) + len(line) + 1 <= MAX_CHARS:
            chunks[-1] += "\n" + line
        else:
            chunks.extend(_wrap(line, "."))
    return chunks


def _wrap(text: str, separator: str) -> list[str]:
    """긴 글을 구분자 자리에서 자른다. 이어 붙이면 원래 글자가 된다."""
    text = text.strip()
    if len(text) <= MAX_CHARS:
        return [text] if text else []
    pieces: list[str] = []
    while len(text) > MAX_CHARS:
        cut = text.rfind(separator, 1, MAX_CHARS)
        cut = cut + len(separator) if cut > 0 else MAX_CHARS
        pieces.append(text[:cut].strip())
        text = text[cut:].strip()
    return [*pieces, text] if text else pieces
