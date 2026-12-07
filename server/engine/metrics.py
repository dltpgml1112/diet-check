"""평가 지표. 정답과 실행 결과만 받아 숫자를 낸다. 모델도 DB 도 모른다."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from statistics import median

from . import types


@dataclass
class ClaimRecord:
    """문구 하나의 정답과 결과."""

    case_id: str
    claim_id: int
    text: str
    category: str
    gold_verdict: str
    gold_issues: list[str]
    verdict: str
    issues: list[str]
    hold_reason: str
    raw_verdict: str = ""
    evidence_needed: int = 0
    evidence_found: int = 0
    raw_citations: int = 0
    raw_citations_verified: int = 0
    detail: dict = field(default_factory=dict)


def ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def verdict_scores(records: Sequence[ClaimRecord]) -> dict:
    right = [r for r in records if r.verdict == r.gold_verdict]
    over_gold = [r for r in records if r.gold_verdict == types.OVERREACH]
    over_said = [r for r in records if r.verdict == types.OVERREACH]
    over_right = [r for r in over_said if r.gold_verdict == types.OVERREACH]
    not_over = [r for r in records if r.gold_verdict != types.OVERREACH]
    hold_gold = [r for r in records if r.gold_verdict == types.HOLD]
    hold_said = [r for r in records if r.verdict == types.HOLD]
    issue_hits = [r for r in over_right if set(r.issues) & set(r.gold_issues)]
    raw = [r for r in records if r.raw_verdict]
    return {
        "claims": len(records),
        "accuracy": ratio(len(right), len(records)),
        "macro_f1": _macro_f1(records),
        "false_accusations": len(over_said) - len(over_right),
        "false_accusation_rate": ratio(len(over_said) - len(over_right), len(not_over)),
        "overreach_recall": ratio(len(over_right), len(over_gold)),
        "overreach_missed_as_aligned": sum(1 for r in over_gold if r.verdict == types.ALIGNED),
        "overreach_held": sum(1 for r in over_gold if r.verdict == types.HOLD),
        "hold_precision": ratio(sum(1 for r in hold_said if r.gold_verdict == types.HOLD), len(hold_said)),
        "hold_recall": ratio(sum(1 for r in hold_gold if r.verdict == types.HOLD), len(hold_gold)),
        "issue_match": ratio(len(issue_hits), len(over_right)),
        "evidence_recall": ratio(sum(r.evidence_found for r in records), sum(r.evidence_needed for r in records)),
        "citation_accuracy_before_check": ratio(
            sum(r.raw_citations_verified for r in records), sum(r.raw_citations for r in records)
        ),
        "accuracy_before_check": ratio(sum(1 for r in raw if r.raw_verdict == r.gold_verdict), len(raw)),
        "false_accusations_before_check": sum(
            1 for r in raw if r.raw_verdict == types.OVERREACH and r.gold_verdict != types.OVERREACH
        ),
        "confusion": confusion(records),
    }


def confusion(records: Sequence[ClaimRecord]) -> dict[str, dict[str, int]]:
    """정답 → 예측 → 개수"""
    counts = Counter((r.gold_verdict, r.verdict) for r in records)
    return {gold: {said: counts[gold, said] for said in types.VERDICTS} for gold in types.VERDICTS}


def _macro_f1(records: Sequence[ClaimRecord]) -> float | None:
    scores = []
    for label in types.VERDICTS:
        hit = sum(1 for r in records if r.verdict == label == r.gold_verdict)
        said = sum(1 for r in records if r.verdict == label)
        gold = sum(1 for r in records if r.gold_verdict == label)
        if gold:
            scores.append(2 * hit / (said + gold))
    return round(sum(scores) / len(scores), 4) if scores else None


def latency(values: Sequence[int]) -> dict:
    if not values:
        return {}
    ordered = sorted(values)
    return {
        "median_ms": round(median(ordered)),
        "p95_ms": ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))],
    }
