"""핵심이 잠긴 공개본에서 준비된 예시를 다시 보여 준다.

결과는 잠그지 않은 판에서 `graph.Reviewer` 를 돌려 저장해 둔 것이다. 제품, 근거 문단, 문구, 문단 개수 설정이 저장할 때와
모두 같을 때만 돌려주고 비슷한 입력에 끼워 맞추지 않는다. 핵심을 열면 이 파일은 `graph.Reviewer` 로 넘기기만 한다.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Iterator, Sequence
from functools import lru_cache
from pathlib import Path

from . import gate, graph, types
from .locked import CoreLocked

RECORDED = Path(__file__).resolve().parents[2] / "data" / "sample" / "recorded-runs.json.gz"
LOCKED: bool = vars(gate).get("LOCKED", False)


def run_key(method: str, context: types.ProductContext, claims: Sequence[types.Claim]) -> str:
    """문단 번호는 DB 마다 다를 수 있어 글로 맞춘다."""
    passages = [[p.section, p.heading, p.text] for p in context.passages]
    body = [method, context.name, context.company, passages, [[c.id, c.text] for c in claims]]
    return hashlib.sha256(json.dumps(body, ensure_ascii=False).encode()).hexdigest()[:24]


def text_key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:24]


@lru_cache(maxsize=1)
def recorded() -> dict:
    return json.loads(gzip.decompress(RECORDED.read_bytes()))


def can_review(method: str, context: types.ProductContext, claims: Sequence[types.Claim], k: int) -> bool:
    return not LOCKED or (k == recorded()["top_k"] and run_key(method, context, claims) in recorded()["runs"])


def reviewer(method, context, claims, model=None, k=5):
    """`graph.Reviewer` 와 같은 자리에 쓴다."""
    if not LOCKED:
        return graph.Reviewer(method, context, claims, model, k)
    if not can_review(method, context, claims, k):
        raise CoreLocked("저장해 둔 결과가 없는 입력이다.")
    return Replay(recorded()["runs"][run_key(method, context, claims)], context)


class Replay:
    def __init__(self, run: dict, context: types.ProductContext):
        self._run = run
        self._ids = [p.id for p in context.passages]
        self.result = types.RunResult([], [])

    def stream(self) -> Iterator[types.Step]:
        for saved in self._run["steps"]:
            values = {name: self._restore(saved[name]) for name in ("input", "output")}
            step = types.Step(**{**saved, **values})
            self.result.steps.append(step)
            yield step
        for saved in self._run["judgements"]:
            citations = [types.Citation(self._ids[c["passage"]], c["quote"]) for c in saved["citations"]]
            self.result.judgements.append(types.Judgement(**{**saved, "citations": citations}))

    def _restore(self, values: dict) -> dict:
        """저장할 때 문단 번호를 순서로 바꿔 두었다. 지금 DB 의 번호로 되돌린다."""
        if "passages" not in values:
            return values
        return {**values, "passages": {k: [self._ids[i] for i in v] for k, v in values["passages"].items()}}
