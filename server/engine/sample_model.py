"""샘플 모드의 모델 대역. 공개본에는 잠겨 있고 저장해 둔 결과를 쓴다(engine/replay.py)."""

LOCKED = True


class SampleChatModel:
    """자리만 지킨다. 답은 `replay` 가 낸다."""
