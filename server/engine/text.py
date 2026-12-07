"""원문 정규화와 인용 확인."""

from __future__ import annotations

import re
import unicodedata

_UNIT_ALIASES = (
    (re.compile("㎎"), "mg"),
    (re.compile("㎍"), "ug"),
    (re.compile("㎏"), "kg"),
    (re.compile("㎕"), "ul"),
    (re.compile("㎖"), "ml"),
    (re.compile("[µμ]g"), "ug"),
)
_SPACES = re.compile("[ \t ]+")
_NAME_NOISE = re.compile(r"[\s()\[\]{}·・,./\\_-]")


def normalize(text: str) -> str:
    """줄바꿈, 공백, 단위 기호의 표기 차이를 없앤다."""
    out = re.sub(r"\r\n?", "\n", text)
    for pattern, replacement in _UNIT_ALIASES:
        out = pattern.sub(replacement, out)
    return _SPACES.sub(" ", out).strip()


def normalize_name(name: str) -> str:
    """제품명 비교용. 띄어쓰기, 대소문자, 괄호, 하이픈은 같은 제품인지와 관계가 없다."""
    return _NAME_NOISE.sub("", unicodedata.normalize("NFKC", normalize(name)).lower())


def verify_quote(quote: str, source: str) -> bool:
    """인용이 원문에 글자 그대로 있는가. 그 인용이 결론을 지지하는지는 따로 본다."""
    needle = normalize(quote)
    return bool(needle) and needle in normalize(source)


def find_span(quote: str, source: str) -> tuple[int, int] | None:
    """원문에서 인용이 놓인 자리. 공백 차이는 넘어간다."""
    words = [re.escape(part) for part in quote.split()]
    if not words:
        return None
    found = re.search(r"\s*".join(words), source)
    return (found.start(), found.end()) if found else None


def quoted(word: str, after_final: str, after_vowel: str) -> str:
    """따옴표로 묶은 말에 받침에 맞는 조사를 붙인다. `quoted("체중", "을", "를")`"""
    last = ord(word[-1]) - ord("가") if word else -1
    has_final = 0 <= last < 11172 and last % 28 != 0
    return f"“{word}”{after_final if has_final else after_vowel}"
