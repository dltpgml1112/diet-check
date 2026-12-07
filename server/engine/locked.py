"""잠근 모듈의 자리. 공개본에는 판정 규칙, 프롬프트, 코드 검사가 들어 있지 않다(docs/LOCKED.md)."""

from __future__ import annotations


class CoreLocked(RuntimeError):
    """잠긴 핵심을 부르려 했다."""


def missing(module: str):
    """모듈의 `__getattr__`. 이름을 실제로 쓸 때에만 실패하므로 흐름을 적은 코드는 그대로 읽히고 import 된다."""

    def get(name: str):
        if name.startswith("__"):
            raise AttributeError(name)
        raise CoreLocked(f"{module}.{name} 은 잠긴 핵심에 있다. 여는 법은 docs/LOCKED.md 에 있다.")

    return get
