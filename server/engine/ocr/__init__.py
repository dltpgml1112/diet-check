"""사진에서 글자와 자리를 읽는다. 외부 호출이 없어서 사진이 서버 밖으로 나가지 않는다.

글자 찾기는 PP-OCRv6, 한글 읽기는 PP-OCRv5 모바일 모델이다. 한글 모델은 이 폴더에 있다.
"""

from __future__ import annotations

import io
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

MODEL = Path(__file__).parent / "korean_PP-OCRv5_rec_mobile.onnx"
# 광고 사진은 글자가 커서 이보다 크게 봐도 더 읽히지 않고 시간만 는다.
DETECT_EDGE = 1280
MAX_PIXELS = 24_000_000
MIN_SCORE = 0.6

Image.MAX_IMAGE_PIXELS = MAX_PIXELS
Quad = tuple[tuple[float, float], ...]
# 모델 하나를 여러 요청이 나눠 쓴다. 풀어 놓은 사진이 쌓이지 않게 푸는 일부터 한 장씩 한다.
_turn = threading.Lock()
WAIT_SECONDS = 20
# 폰 원본을 그대로 받았을 때 줄이는 크기
LONG_EDGE = 2400


class UnreadableImage(ValueError):
    pass


class Busy(RuntimeError):
    pass


@dataclass(frozen=True)
class Line:
    """사진에서 읽은 한 줄. `quad` 는 왼쪽 위부터 시계 방향 네 점이고 사진 크기를 1로 본 값이다."""

    text: str
    quad: Quad
    # 세로 길이 비교는 가로와 같은 단위로 해야 한다. 사진 가로세로 비를 같이 갖고 다닌다.
    aspect: float = 1.0

    @property
    def left(self) -> float:
        return min(x for x, _ in self.quad)

    @property
    def right(self) -> float:
        return max(x for x, _ in self.quad)

    @property
    def top(self) -> float:
        return min(y for _, y in self.quad) * self.aspect

    @property
    def bottom(self) -> float:
        return max(y for _, y in self.quad) * self.aspect

    @property
    def top_left(self) -> float:
        return self.quad[0][1] * self.aspect

    @property
    def bottom_left(self) -> float:
        return self.quad[3][1] * self.aspect

    @property
    def height(self) -> float:
        return (self.quad[3][1] - self.quad[0][1] + self.quad[2][1] - self.quad[1][1]) * self.aspect / 2


def read(data: bytes) -> list[Line]:
    if not _turn.acquire(timeout=WAIT_SECONDS):
        raise Busy
    try:
        image = _open(data)
        found = _engine()(image)
    finally:
        _turn.release()
    if found.txts is None:
        return []
    width, height = image.size
    return [
        Line(
            text.strip(),
            tuple((round(float(x) / width, 4), round(float(y) / height, 4)) for x, y in box),
            height / width,
        )
        for box, text, score in zip(found.boxes, found.txts, found.scores, strict=True)
        if score >= MIN_SCORE and text.strip()
    ]


def _open(data: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as opened:
            # JPEG 는 여기서 줄여서 푼다. PNG 처럼 줄여 풀 수 없는 사진이 한도를 넘으면 풀지 않는다.
            # Pillow 는 한도의 두 배까지는 경고만 하고 푼다.
            opened.draft("RGB", (LONG_EDGE, LONG_EDGE))
            if opened.size[0] * opened.size[1] > MAX_PIXELS:
                raise UnreadableImage(f"{opened.size[0]}x{opened.size[1]} 사진은 너무 커서 읽지 않습니다.")
            image = ImageOps.exif_transpose(opened).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise UnreadableImage(str(error)) from error
    image.thumbnail((LONG_EDGE, LONG_EDGE))
    return image


def warm_up() -> None:
    with _turn:
        _engine()(Image.new("RGB", (64, 64), "white"))


@lru_cache(maxsize=1)
def _engine():
    from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

    return RapidOCR(
        params={
            "Global.log_level": "error",
            # 줄마다 뒤집혔는지 보는 단계. 바로 선 광고 글자를 거꾸로 읽는 일이 더 많아 끈다.
            "Global.use_cls": False,
            "Det.limit_side_len": DETECT_EDGE,
            "Det.limit_type": "max",
            "Rec.lang_type": LangRec.KOREAN,
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_type": ModelType.MOBILE,
            "Rec.model_path": str(MODEL),
        }
    )
