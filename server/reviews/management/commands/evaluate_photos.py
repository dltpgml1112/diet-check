"""사진에서 문구를 얼마나 바로 읽는지 잰다.

정답셋의 지어낸 광고를 그림으로 만들고(web/tools/eval-posters.mts), 폰으로 찍은 것처럼 기울이고 흐려서 읽힌다.
API 키가 없어도 된다.

    cd web && npx tsx tools/eval-posters.mts /tmp/posters
    cd server && uv run python manage.py evaluate_photos /tmp/posters --out ../evaluation/results/photos.json
"""

from __future__ import annotations

import json
import re
import statistics
import time
from difflib import SequenceMatcher
from pathlib import Path

import cv2
import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand

from engine import types
from reviews import services

GOLD = Path(settings.BASE_DIR).parent / "evaluation" / "gold" / "claims.json"
# 이름, 화면을 기울인 각도(도), 원근(한쪽이 줄어드는 비율), 긴 변(px), 흐림, 밝기, 잡음
CONDITIONS = {
    "정면": (1.0, 0.01, 1600, 0.6, 1.0, 2),
    "비스듬히": (6.0, 0.10, 1600, 0.8, 0.9, 3),
    "어둡고 흔들림": (3.0, 0.05, 1280, 1.8, 0.5, 6),
}


class Command(BaseCommand):
    help = "정답셋 광고 사진으로 글자 인식과 문구 고르기를 잰다"

    def add_arguments(self, parser):
        parser.add_argument("posters", type=Path)
        parser.add_argument("--out", type=Path)

    def handle(self, posters: Path, out: Path | None, **_):
        cases = json.loads(GOLD.read_text(encoding="utf-8"))["cases"]
        report = {"posters": len(cases), "claims": sum(len(c["claims"]) for c in cases), "conditions": {}}
        for name, condition in CONDITIONS.items():
            rng = np.random.default_rng(20261204)
            rows = [_read(case, _shoot(posters / f"{case['id']}.png", condition, rng)) for case in cases]
            report["conditions"][name] = _summary(rows)
            self.stdout.write(
                f"{name}: {json.dumps({k: v for k, v in _summary(rows).items() if k != 'misread'}, ensure_ascii=False)}"
            )
        if out:
            out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _shoot(path: Path, condition: tuple, rng: np.random.Generator) -> bytes:
    """그림을 나무색 바탕에 놓고 폰으로 찍은 것처럼 바꾼다."""
    angle, squeeze, edge, blur, light, noise = condition
    poster = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    h, w = poster.shape[:2]
    pad = int(h * 0.12)
    H, W = h + pad * 2, w + pad * 2
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    theta = np.deg2rad(angle * rng.choice([-1, 1]))
    turn = np.float32([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
    placed = (corners - [w / 2, h / 2]) @ turn.T + [W / 2, H / 2]
    side = [(0, 3), (1, 2)][rng.integers(2)]
    middle = placed[list(side)].mean(axis=0)
    placed[list(side)] = middle + (placed[list(side)] - middle) * (1 - squeeze)
    matrix = cv2.getPerspectiveTransform(corners, placed.astype(np.float32))
    photo = cv2.warpPerspective(
        poster, matrix, (W, H), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT, borderValue=(140, 175, 205)
    )
    photo = cv2.resize(photo, None, fx=edge / H, fy=edge / H, interpolation=cv2.INTER_AREA).astype(np.float32)
    photo = cv2.GaussianBlur(photo, (0, 0), blur) * light + rng.normal(0, noise, photo.shape)
    _, data = cv2.imencode(".jpg", np.clip(photo, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 85])
    return data.tobytes()


def _read(case: dict, data: bytes) -> dict:
    started = time.perf_counter()
    try:
        found = services.read_photo(data)
    except services.ReviewError:
        return {"case": case, "phrases": [], "product": "", "seconds": time.perf_counter() - started}
    return {"case": case, "phrases": found.phrases, "product": found.product, "seconds": time.perf_counter() - started}


def _summary(rows: list[dict]) -> dict:
    total = exact = picked = functional = extra = plain = 0
    similar, misread = [], []
    for row in rows:
        texts = {_squeeze(p.text): p for p in row["phrases"]}
        for claim in row["case"]["claims"]:
            total += 1
            want = _squeeze(claim["text"])
            best = max(texts, key=lambda t: SequenceMatcher(None, want, t).ratio(), default="")
            similar.append(SequenceMatcher(None, want, best).ratio())
            if want == best:
                exact += 1
            else:
                misread.append([claim["text"], texts[best].text if best else ""])
            chosen = bool(best) and similar[-1] >= 0.6 and texts[best].picked
            if claim["hold_reason"] == types.HOLD_NOT_FUNCTIONAL:
                plain += 1
                extra += chosen
            else:
                functional += 1
                picked += chosen
    names = [_squeeze(row["product"]) == _squeeze(row["case"]["product"]) for row in rows]
    return {
        "phrases": total,
        "exact": exact,
        "mean_similarity": round(statistics.mean(similar), 4),
        "functional": functional,
        "functional_picked": picked,
        "not_functional": plain,
        "not_functional_picked": extra,
        "product_found": sum(names),
        "seconds_median": round(statistics.median(row["seconds"] for row in rows), 2),
        "misread": misread,
    }


def _squeeze(text: str) -> str:
    """띄어쓰기와 문장부호는 사람이 고치지 않아도 판정에 쓰는 데 지장이 없어 빼고 견준다."""
    return re.sub(r"[^0-9A-Za-z가-힣%+-]", "", text)
