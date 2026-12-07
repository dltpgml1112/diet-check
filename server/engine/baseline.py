"""규칙 판정기의 답을 공통 형식으로 바꾸는 곳. 공개본에는 잠겨 있다(docs/LOCKED.md)."""

from .locked import missing

LOCKED = True
__getattr__ = missing(__name__)
