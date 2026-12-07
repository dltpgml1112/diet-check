"""광고 원문을 문구로 나눈다. 모델에 맡기지 않아야 원문 위치가 정확하다."""

from __future__ import annotations

import re

from .types import Claim

MAX_CLAIMS = 20
MAX_CLAIM_CHARS = 200
# 줄바꿈, 문장 끝, 불릿과 세로줄에서 나눈다. `3.5kg` 의 점이나 `A·B` 의 가운뎃점은 나누지 않는다.
_BOUNDARY = re.compile(r"\n+|(?<=[.!?。])\s+|\s+[|/•▶✔✅■◆※]\s*|(?:^|(?<=\n))\s*[-•▶✔✅■◆※·]\s*")
_TRIM = " \t\r\n\"'“”‘’•▶✔✅■◆※|/"


def split_claims(ad_text: str) -> list[Claim]:
    claims: list[Claim] = []
    start = 0
    edges = [(m.start(), m.end()) for m in _BOUNDARY.finditer(ad_text)] + [(len(ad_text), len(ad_text))]
    for left, right in edges:
        begin, end = start, left
        while begin < end and ad_text[begin] in _TRIM:
            begin += 1
        while end > begin and ad_text[end - 1] in _TRIM:
            end -= 1
        text = ad_text[begin:end]
        # 글자가 두 자 이상 있는 조각만 문구로 본다.
        if len(re.findall(r"[0-9A-Za-z가-힣]", text)) >= 2:
            claims.append(Claim(len(claims) + 1, text, begin, end))
        start = right
    return claims
