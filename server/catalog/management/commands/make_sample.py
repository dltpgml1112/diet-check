"""전체 데이터에서 저장소에 넣을 샘플을 뽑는다.

데모와 정답셋이 쓰는 검색어마다 전체 데이터에서 걸리는 제품을 모두 넣는다. 그래서 샘플만
있어도 식별 결과가 전체 데이터와 같다. 나머지는 고정된 씨앗으로 무작위로 채운다.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from catalog import c003
from engine import identify
from engine.text import normalize_name

SEED = 20261204
SEARCH_LIMIT = 20


class Command(BaseCommand):
    help = "재배포용 샘플 데이터를 만든다. 전체 데이터(fetch_c003)가 있어야 한다."

    def add_arguments(self, parser):
        parser.add_argument("--source", type=Path, default=settings.DATA_ROOT / "full")
        parser.add_argument("--out", type=Path, default=settings.DATA_ROOT / "sample")
        parser.add_argument(
            "--size", type=int, default=600, help="최소 제품 수. 검색어에 걸린 제품이 더 많으면 늘어난다."
        )

    def handle(self, *args, **options):
        source: Path = options["source"]
        if not (source / "c003-details.json.gz").exists():
            raise CommandError("전체 데이터가 없다. 먼저 `manage.py fetch_c003` 을 돌린다.")
        raw = c003.read_details(source)
        meta = c003.read_meta(source)
        queries = list(self._queries())
        full = [_row(r) for r in raw]
        index = identify.NameIndex(full)

        picked: set[str] = set(self._report_nos())
        for query, _ in queries:
            hit = index.search(query, SEARCH_LIMIT)
            picked.update(r.report_no for r in hit.rows)
            # 흔한 이름인지는 그 이름이 든 신고명 수로 정한다. 기준을 넘길 만큼 같이 넣는다.
            for norm in {r.name_norm for r in hit.rows if len(r.name_norm) >= identify.MIN_RETRIEVAL_SPAN_LENGTH}:
                if norm in normalize_name(query):
                    same = [r.report_no for r in full if norm in r.name_norm]
                    picked.update(same[: identify.GENERIC_CORPUS_LIMIT + 1])

        rest = [r["PRDLST_REPORT_NO"] for r in raw if r["PRDLST_REPORT_NO"] not in picked]
        random.Random(SEED).shuffle(rest)
        picked.update(rest[: max(0, options["size"] - len(picked))])

        rows = [r for r in raw if r["PRDLST_REPORT_NO"] in picked]
        sample = identify.NameIndex([_row(r) for r in rows])
        different = [q for q, company in queries if _outcome(index, q, company) != _outcome(sample, q, company)]
        if different:
            raise CommandError(f"샘플에서 식별 결과가 달라지는 검색어: {different}")

        written = c003.write_dataset(
            rows,
            options["out"],
            official_total=meta["officialTotalCount"],
            data_date=meta["dataDate"],
            collected_at=meta["collectedAt"],
            sample_of={
                "rowCount": meta["rowCount"],
                "detailsSha256": meta["artifacts"]["c003-details.json.gz"]["sha256"],
                "selection": f"데모와 평가 검색어에 걸리는 제품 전부, 나머지는 무작위(seed {SEED})",
            },
        )
        self.stdout.write(
            self.style.SUCCESS(f"{written['rowCount']:,}건, 검색어 {len(queries)}개의 식별 결과가 전체 데이터와 같음")
        )

    def _files(self) -> list[dict]:
        root = settings.DATA_ROOT
        paths = [root / "sample" / "demo-cases.json", *sorted((root.parent / "evaluation" / "gold").glob("*.json"))]
        paths.append(root / "sample" / "extra-queries.json")
        return [json.loads(p.read_text(encoding="utf-8")) for p in paths if p.exists()]

    def _queries(self):
        seen = set()
        for body in self._files():
            for case in body["cases"]:
                key = (case["product_query"], case.get("company", ""))
                if key not in seen:
                    seen.add(key)
                    yield key

    def _report_nos(self):
        for body in self._files():
            for case in body["cases"]:
                if case.get("report_no"):
                    yield case["report_no"]


def _row(raw: dict[str, str]) -> SimpleNamespace:
    return SimpleNamespace(
        report_no=raw["PRDLST_REPORT_NO"],
        name=raw["PRDLST_NM"],
        name_norm=normalize_name(raw["PRDLST_NM"]),
        company=raw["BSSH_NM"],
        primary_function=raw["PRIMARY_FNCLTY"],
        raw_materials=raw["RAWMTRL_NM"],
    )


def _outcome(index: identify.NameIndex, query: str, company: str):
    hit = index.search(query, SEARCH_LIMIT)
    result = identify.match(hit.matched_span or query, hit.rows, identify.KnownFacts(company=company))
    return result.status, result.evidence, [c.row.report_no for c in result.candidates]
