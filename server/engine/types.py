"""엔진이 주고받는 값. 판정, 근거, 단계 기록의 이름을 한곳에 둔다."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

# 판정. 위법 여부나 효과 유무가 아니라 '신고된 인정 기능성보다 넓게 말하는가'만 답한다.
ALIGNED = "ALIGNED"  # 인정 범위 안
OVERREACH = "OVERREACH"  # 인정 범위보다 넓음
HOLD = "HOLD"  # 보류
VERDICTS = (ALIGNED, OVERREACH, HOLD)

# 인정 문구를 벗어난 방향
STRENGTH = "STRENGTH"  # 완화 표현을 빼거나 단정함
OUTCOME = "OUTCOME"  # 인정되지 않은 결과를 말함
CONDITION = "CONDITION"  # 인정 문구의 조건을 뺌
CAUSALITY = "CAUSALITY"  # '필요'를 '개선'으로 바꿔 말함
NUMERIC = "NUMERIC"  # 인정 문구에 없는 수치를 붙임
DISEASE = "DISEASE"  # 질병 치료나 의약품을 떠올리게 함
ISSUES = (DISEASE, OUTCOME, CAUSALITY, CONDITION, NUMERIC, STRENGTH)

# 보류 사유
HOLD_PRODUCT = "PRODUCT_UNCONFIRMED"  # 어느 제품인지 확정되지 않음
HOLD_NO_EVIDENCE = "NO_EVIDENCE"  # 신고 자료로는 답할 수 없음
HOLD_NOT_FUNCTIONAL = "NOT_FUNCTIONAL"  # 기능성을 말하는 문구가 아님
HOLD_UNVERIFIED = "CITATION_UNVERIFIED"  # 인용을 원문에서 확인하지 못함
HOLD_CHECK_FAILED = "CHECK_FAILED"  # 모델 판정이 코드 검사와 어긋남
MODEL_HOLD_REASONS = (HOLD_NO_EVIDENCE, HOLD_NOT_FUNCTIONAL)

RULES, SINGLE, MULTI = "rules", "single", "multi"
METHODS = (RULES, SINGLE, MULTI)

SECTION_FUNCTION = "FUNCTION"


@dataclass(frozen=True)
class Passage:
    id: int
    section: str
    heading: str
    text: str


@dataclass(frozen=True)
class Claim:
    """광고 원문에서 떼어낸 문구. start 와 end 는 원문 글자 위치다."""

    id: int
    text: str
    start: int = 0
    end: int = 0


@dataclass(frozen=True)
class ProductContext:
    """확정된 제품 하나. 다른 제품의 문단은 여기 들어올 수 없다."""

    name: str
    company: str
    primary_function: str
    passages: tuple[Passage, ...]

    @cached_property
    def by_id(self) -> dict[int, Passage]:
        return {p.id: p for p in self.passages}

    @cached_property
    def functions(self) -> tuple[Passage, ...]:
        return tuple(p for p in self.passages if p.section == SECTION_FUNCTION)


@dataclass(frozen=True)
class Citation:
    passage_id: int
    quote: str


@dataclass
class Judgement:
    claim_id: int
    verdict: str
    issues: list[str] = field(default_factory=list)
    hold_reason: str = ""
    phrase: str = ""  # 문구 안에서 걸린 구절
    rationale: str = ""
    suggestion: str = ""
    citations: list[Citation] = field(default_factory=list)


@dataclass
class Step:
    """에이전트 한 단계의 기록. 화면의 진행 표시와 관리 화면이 같은 값을 쓴다."""

    role: str  # research | retrieve | judge | verify
    status: str = "OK"  # OK | RETRY | FAILED
    attempt: int = 1
    input: dict[str, Any] = field(default_factory=dict)
    output: dict[str, Any] = field(default_factory=dict)
    failure_reason: str = ""
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0


@dataclass
class RunResult:
    judgements: list[Judgement]
    steps: list[Step]
    # 문구마다 판정에 넘긴 문단. 검색률은 이 값으로 잰다.
    evidence: dict[int, list[int]] = field(default_factory=dict)
    # 코드 검사 전에 모델이 낸 첫 답. 모델 자체의 인용 정확도는 이 값으로 잰다.
    raw: dict[int, Judgement] = field(default_factory=dict)
    error_code: str = ""

    @property
    def llm_calls(self) -> int:
        return sum(s.calls for s in self.steps)
