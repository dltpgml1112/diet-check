"""모델 판정을 글자로 확인하는 코드 검사. 공개본에는 잠겨 있다(docs/LOCKED.md)."""

from .locked import missing

LOCKED = True
__getattr__ = missing(__name__)
