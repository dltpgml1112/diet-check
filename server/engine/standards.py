"""벗어난 방향마다 함께 보일 광고 기준 조항. 모델이 고르지 않고 표로 고정한다.

이 서비스가 조항 위반을 판정한다는 뜻이 아니다. 담당자가 같이 읽을 기준을 붙이는 것이다.
"""

from __future__ import annotations

from . import types

_TABLE = "별표 1 "
STANDARD_OF = {
    types.DISEASE: _TABLE + "제1호나목",
    types.OUTCOME: _TABLE + "제4호나목",
    types.CAUSALITY: _TABLE + "제5호아목",
    types.CONDITION: _TABLE + "제5호아목",
    types.NUMERIC: _TABLE + "제5호아목",
    types.STRENGTH: _TABLE + "제5호아목",
}


def headings_for(issues: list[str]) -> list[str]:
    """소제목 앞부분. 같은 조항은 한 번만 낸다."""
    return list(dict.fromkeys(STANDARD_OF[i] for i in issues if i in STANDARD_OF))[:2]
