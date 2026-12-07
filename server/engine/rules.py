"""판정 규칙. 공개본에는 잠겨 있다(docs/LOCKED.md)."""

from .locked import missing

LOCKED = True
__getattr__ = missing(__name__)


def classify_form(text: str) -> str:
    """저장해 둔 예시 문구의 표현 유형만 안다."""
    from . import replay

    return replay.recorded()["forms"][replay.text_key(text)]
