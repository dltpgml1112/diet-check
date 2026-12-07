"""데모에서 바로 열어 볼 예시. `data/sample/demo-cases.json` 에 있다."""

from __future__ import annotations

import json
from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=1)
def load() -> list[dict]:
    path = settings.DATA_ROOT / "sample" / "demo-cases.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["cases"]
