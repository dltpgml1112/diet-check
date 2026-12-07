"""학습과 평가가 같이 쓰는 라벨, 파일 읽기, 문구 비교."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
LABELS = ("TESTIMONIAL", "NUMERIC_CLAIM", "ASSERTIVE_CLAIM", "SLOGAN", "BARE_FUNCTION_LABEL", "UNCLEAR")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def scored(rows: list[dict]) -> list[dict]:
    """기준 문서에 예로 든 문구는 학습 문구를 만든 모델이 이미 본 것이라 점수에서 뺀다."""
    guide = (ROOT / "LABELS.md").read_text(encoding="utf-8")
    return [r for r in rows if r["text"] not in guide]


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode())


def trigrams(text: str) -> set[str]:
    bare = re.sub(r"[\W_]+", "", text.lower())
    return {bare[i : i + 3] for i in range(max(1, len(bare) - 2))}


def jaccard(a: str, b: str) -> float:
    x, y = trigrams(a), trigrams(b)
    return len(x & y) / len(x | y) if x | y else 0.0
