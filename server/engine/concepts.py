"""결과 지표 사전. 공개본에는 잠겨 있다(docs/LOCKED.md)."""

from .locked import missing

LOCKED = True
__getattr__ = missing(__name__)
