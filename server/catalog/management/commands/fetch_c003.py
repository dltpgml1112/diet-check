"""식약처 C003 전체를 내려받아 `data/full` 을 만든다.

    FOODSAFETY_API_KEY=... python manage.py fetch_c003

한 번에 1,000행씩 받는다. 인증키는 시간당 호출 수가 정해져 있어서 받은 쪽은 파일로 남기고,
다시 실행하면 남은 쪽부터 이어 받는다.
"""

from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from catalog import c003

PAGE_SIZE = 1000


class Command(BaseCommand):
    help = "식약처 건강기능식품 품목제조신고(C003) 전체를 내려받는다."

    def add_arguments(self, parser):
        parser.add_argument("--out", type=Path, default=settings.DATA_ROOT / "full")
        parser.add_argument("--delay", type=float, default=1.0, help="호출 사이 간격(초)")
        parser.add_argument("--build-only", action="store_true", help="받아 둔 원본으로 파일만 만든다")
        parser.add_argument("--fresh", action="store_true", help="받아 둔 원본을 무시하고 처음부터")

    def handle(self, *args, **options):
        out: Path = options["out"]
        raw = out / ".raw"
        raw.mkdir(parents=True, exist_ok=True)
        if not options["build_only"]:
            self._download(raw, options["delay"], options["fresh"])
        self._build(raw, out)

    def _download(self, raw: Path, delay: float, fresh: bool) -> None:
        key = os.environ.get("FOODSAFETY_API_KEY", "").strip()
        if not key:
            raise CommandError("FOODSAFETY_API_KEY 가 비어 있다. docs/DATA.md 의 전체 데이터 다시 만들기를 본다.")
        if fresh:
            for page in raw.glob("page-*.json"):
                page.unlink()

        with httpx.Client(timeout=60) as client:
            total = self._page(client, key, 1, 1)["total_count"]
            pages = math.ceil(int(total) / PAGE_SIZE)
            self.stdout.write(f"공식 총건수 {int(total):,}건, {pages}쪽")
            for number in range(1, pages + 1):
                target = raw / f"page-{number:05d}.json"
                if target.exists():
                    continue
                start = (number - 1) * PAGE_SIZE + 1
                body = self._page(client, key, start, start + PAGE_SIZE - 1)
                text = json.dumps({c003.SERVICE: body}, ensure_ascii=False)
                partial = target.with_suffix(".part")
                partial.write_text(text, encoding="utf-8")
                partial.replace(target)
                self.stdout.write(f"  {number}/{pages}쪽 {len(body['row']):,}행")
                time.sleep(delay)

    def _page(self, client: httpx.Client, key: str, start: int, end: int) -> dict:
        url = f"{c003.API_BASE}/{key}/{c003.SERVICE}/json/{start}/{end}"
        for attempt in range(1, 5):
            try:
                body = client.get(url).raise_for_status().json()[c003.SERVICE]
            except (httpx.HTTPError, ValueError, KeyError) as error:
                # 주소에 인증키가 들어 있어 예외 문구를 그대로 내보내지 않는다.
                reason = type(error).__name__
            else:
                code = (body.get("RESULT") or {}).get("CODE")
                if code == "INFO-000" and body.get("row"):
                    return body
                reason = f"응답 코드 {code}"
            self.stderr.write(f"  {start}~{end} 실패({reason}), {attempt}번째 시도")
            time.sleep(5 * attempt)
        raise CommandError(f"{start}~{end} 를 받지 못했다. 다시 실행하면 남은 쪽부터 이어 받는다.")

    def _build(self, raw: Path, out: Path) -> None:
        pages = sorted(raw.glob("page-*.json"))
        if not pages:
            raise CommandError(f"{raw} 에 원본이 없다.")
        latest = ""
        official = 0

        def rows():
            nonlocal latest, official
            for row, total in c003.iter_raw_rows(raw):
                official = max(official, total)
                latest = max(latest, row.get("LAST_UPDT_DTM") or "")
                yield row

        collected = [row for row in rows()]
        meta = c003.write_dataset(
            collected,
            out,
            official_total=official,
            data_date=c003.format_date(latest),
            collected_at=c003.now_iso(),
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"{meta['rowCount']:,}행 / 공식 {meta['officialTotalCount']:,}행, "
                f"중복 신고번호 {meta['duplicateReportNos']}건, 기준일 {meta['dataDate']}"
            )
        )
        self.stdout.write(f"결측: {meta['missingFieldCounts']}")
