"""식품안전나라 C003(건강기능식품 품목제조신고) 파일 형식.

내려받기, 파일 만들기, 읽기를 한곳에 둔다. 만들어진 세 파일을 Django 적재 명령과
기존 Next.js 분석 API 가 같이 읽는다. 데이터 원본이 둘로 갈라지지 않게 하려는 것이다.

    c003-meta.json        출처, 기준일, 건수, 결측, 파일 해시
    c003-index.json       제품명 검색에 쓰는 최소 정보
    c003-details.json.gz  판정에 쓰는 필드 전체
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path

from engine.text import normalize_name

SERVICE = "C003"
SCHEMA_VERSION = 2
API_BASE = "http://openapi.foodsafetykorea.go.kr/api"
DATASET_PAGE = "https://www.data.go.kr/data/15061756/openapi.do"
LICENSE = "이용허락범위 제한 없음 (공공데이터포털 표기)"

DETAIL_FIELDS = (
    "PRDLST_REPORT_NO",  # 품목제조신고번호
    "PRDLST_NM",  # 제품명
    "BSSH_NM",  # 업소명(제조)
    "PRMS_DT",  # 신고일
    "PRIMARY_FNCLTY",  # 인정 기능성
    "NTK_MTHD",  # 섭취방법
    "STDR_STND",  # 기준규격
    "RAWMTRL_NM",  # 원재료
    "IFTKN_ATNT_MATR_CN",  # 섭취 시 주의사항
)


def read_details(data_dir: Path) -> list[dict[str, str]]:
    return json.loads(gzip.decompress((data_dir / "c003-details.json.gz").read_bytes()))


def read_meta(data_dir: Path) -> dict:
    return json.loads((data_dir / "c003-meta.json").read_text(encoding="utf-8"))


def iter_raw_rows(raw_dir: Path) -> Iterator[tuple[dict[str, str], int]]:
    """내려받은 원본 쪽을 차례로 읽는다. (행, 공식 총건수)를 돌려준다."""
    for page in sorted(raw_dir.glob("page-*.json")):
        body = json.loads(page.read_text(encoding="utf-8"))[SERVICE]
        total = int(body.get("total_count") or 0)
        for row in body.get("row") or []:
            yield row, total


def write_dataset(
    rows: Iterable[dict[str, str]],
    out_dir: Path,
    *,
    official_total: int,
    data_date: str | None,
    collected_at: str,
    sample_of: dict | None = None,
) -> dict:
    """세 파일을 쓰고 메타를 돌려준다. 신고번호가 겹치면 먼저 나온 행만 남긴다."""
    details: list[dict[str, str]] = []
    index: list[dict[str, str]] = []
    seen: set[str] = set()
    duplicates = 0
    for row in rows:
        report_no = row["PRDLST_REPORT_NO"]
        if report_no in seen:
            duplicates += 1
            continue
        seen.add(report_no)
        detail = {field: row.get(field) or "" for field in DETAIL_FIELDS}
        details.append(detail)
        index.append(
            {
                "no": report_no,
                "nm": detail["PRDLST_NM"],
                "n": normalize_name(detail["PRDLST_NM"]),
                "co": detail["BSSH_NM"],
            }
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    index_bytes = json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode()
    detail_bytes = json.dumps(details, ensure_ascii=False, separators=(",", ":")).encode()
    # mtime 을 0 으로 고정해 같은 내용이면 같은 해시가 나오게 한다.
    detail_gz = gzip.compress(detail_bytes, compresslevel=9, mtime=0)
    (out_dir / "c003-index.json").write_bytes(index_bytes)
    (out_dir / "c003-details.json.gz").write_bytes(detail_gz)

    meta = {
        "schemaVersion": SCHEMA_VERSION,
        "source": "식품의약품안전처 건강기능식품 품목제조신고(원재료) C003",
        "serviceId": SERVICE,
        "datasetPage": DATASET_PAGE,
        "license": LICENSE,
        "citeUrlTemplate": f"{API_BASE}/{{KEY}}/{SERVICE}/json/{{start}}/{{end}}",
        "collectedAt": collected_at,
        "dataDate": data_date,
        "rowCount": len(details),
        "officialTotalCount": official_total,
        # API 의 total_count 가 실제 내려온 행보다 조금 적을 때가 있다(2026-12-04: 46,705 와 46,714).
        "complete": len(details) >= official_total,
        "duplicateReportNos": duplicates,
        "missingFieldCounts": {field: sum(1 for d in details if not d[field].strip()) for field in DETAIL_FIELDS},
        "detailFields": list(DETAIL_FIELDS),
        "artifacts": {
            "c003-index.json": _artifact(index_bytes),
            "c003-details.json.gz": _artifact(detail_gz),
        },
    }
    if sample_of:
        meta["sampleOf"] = sample_of
    text = json.dumps(meta, ensure_ascii=False, indent=2) + "\n"
    (out_dir / "c003-meta.json").write_bytes(text.encode())
    return meta


def format_date(compact: str) -> str | None:
    """`20260911` 꼴을 `2026-09-11` 로 바꾼다."""
    digits = compact[:8]
    if len(digits) != 8 or not digits.isdigit():
        return None
    return f"{digits[:4]}-{digits[4:6]}-{digits[6:]}"


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _artifact(data: bytes) -> dict:
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
