"""프롬프트와 답의 형식. 공개본에는 잠겨 있다(docs/LOCKED.md)."""

from .locked import missing

LOCKED = True
PROMPT_VERSION = "2026-12-04.2"
__getattr__ = missing(__name__)
