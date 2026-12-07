"""제품 식별. 이름 하나로 단정하지 않고, 확신이 없으면 후보를 돌려주고 멈춘다.

검색(`search`)과 확정(`match`)을 나눈다. 검색은 넓게 모으고 확정은 좁게 한다.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from .text import normalize, normalize_name

# 상태
EXACT = "EXACT_MATCH"
LIKELY = "LIKELY_MATCH"
MULTIPLE = "MULTIPLE_CANDIDATES"
UNRESOLVED = "UNRESOLVED"

STATUS_NOTE = {
    EXACT: "식약처 신고 제품과 이름이 일치합니다.",
    LIKELY: "신고명과 표기가 조금 다릅니다. 같은 제품인지 확인해 주세요.",
    MULTIPLE: "후보가 여럿입니다. 어느 제품인지 골라 주세요.",
    UNRESOLVED: "식약처 신고 제품과 맞추지 못했습니다.",
}

# 이 길이보다 짧은 신고명은 제목 안에서 찾아도 확정 비교에 쓰지 않는다.
MIN_SPAN_LENGTH = 6
# 후보 검색에만 쓰는 하한. 확정에는 쓰지 않는다.
MIN_RETRIEVAL_SPAN_LENGTH = 4
# 이보다 많은 신고명에 들어 있는 조각은 원료명이나 홍보어로 본다.
GENERIC_CORPUS_LIMIT = 30
_MAX_SHORT_SCANS = 8
_MIN_BROADENING_TOKEN = 3


class ProductRow(Protocol):
    report_no: str
    name: str
    name_norm: str
    company: str
    primary_function: str
    raw_materials: str


@dataclass(frozen=True)
class KnownFacts:
    """광고나 포장에서 더 읽어낸 식별자."""

    company: str = ""
    seller: str = ""
    report_no: str = ""
    ingredients: tuple[str, ...] = ()


@dataclass(frozen=True)
class Signal:
    label: str
    result: str  # MATCH | PARTIAL | MISMATCH | UNKNOWN
    detail: str


@dataclass
class Candidate:
    row: ProductRow
    signals: list[Signal]
    rank: int


@dataclass
class MatchResult:
    status: str
    evidence: str  # REPORT_NO | NAME_AND_MANUFACTURER | NAME_UNIQUE | NONE
    best: Candidate | None = None
    candidates: list[Candidate] = field(default_factory=list)


@dataclass
class SearchHit:
    rows: list[ProductRow]
    queried_as: str
    broadened: bool = False
    # 제목 안에서 찾은 신고명. 충분히 특정한 이름일 때만 채운다.
    matched_span: str | None = None


# --- 검색 --------------------------------------------------------------------


class NameIndex:
    """신고명 전체를 메모리에 올린 색인. 조회는 DB 를 치지 않는다."""

    def __init__(self, rows: Iterable[ProductRow]):
        self.rows = list(rows)

    def __len__(self) -> int:
        return len(self.rows)

    def frequency(self, name_norm: str) -> int:
        return sum(1 for row in self.rows if name_norm in row.name_norm)

    def search(self, query: str, limit: int = 20) -> SearchHit:
        q = normalize_name(query)
        if not q:
            return SearchHit([], query)

        # 1) 표기 차이를 걷어낸 완전일치  2) 신고명 안에 질의가 들어 있는 경우.
        # 완전일치가 있어도 멈추지 않는다. 형제 제품이 같이 보여야 확정을 보류할 수 있다.
        hits = _Collector(limit)
        hits.extend(row for row in self.rows if row.name_norm == q)
        hits.extend(row for row in self.rows if q in row.name_norm)
        if hits.rows:
            return SearchHit(hits.rows, query.strip())

        found = self._search_inside_title(q, limit)
        if found:
            return found

        # 4) 띄어쓰기 위치가 달라 위 방법으로 못 찾을 때 특징적인 조각 하나로 좁힌다.
        token = broadening_token(query)
        if token:
            token_norm = normalize_name(token)
            hits = _Collector(limit)
            hits.extend(row for row in self.rows if token_norm in row.name_norm)
            if hits.rows:
                return SearchHit(hits.rows, token, broadened=True)
        return SearchHit([], query.strip())

    def _search_inside_title(self, title: str, limit: int) -> SearchHit | None:
        """3) 쇼핑몰 제목 안에 신고명이 통째로 들어 있는 경우.

        검색일 뿐 확정이 아니다. '질의가 신고명을 포함하면 확정'은 넣지 않는다.
        한 번 넣었다가 원료명뿐인 짧은 신고명에 붙어 남의 제품을 지적했다.
        """
        short_frequency: dict[str, int] = {}
        inside: list[ProductRow] = []
        for row in self.rows:
            name = row.name_norm
            if not name or name not in title:
                continue
            if len(name) >= MIN_SPAN_LENGTH:
                inside.append(row)
                continue
            if len(name) < MIN_RETRIEVAL_SPAN_LENGTH:
                continue
            if name not in short_frequency:
                if len(short_frequency) >= _MAX_SHORT_SCANS:
                    continue
                short_frequency[name] = self.frequency(name)
            if short_frequency[name] <= GENERIC_CORPUS_LIMIT:
                inside.append(row)
        if not inside:
            return None

        inside.sort(key=lambda row: -len(row.name_norm))
        longest = inside[0].name_norm
        specific = len(longest) >= MIN_SPAN_LENGTH and self.frequency(longest) <= GENERIC_CORPUS_LIMIT
        hits = _Collector(limit)
        hits.extend(inside)
        # 제목에 없더라도 같은 이름으로 시작하는 형제 제품을 같이 올린다.
        hits.extend(row for row in self.rows if row.name_norm.startswith(longest))
        return SearchHit(
            hits.rows,
            inside[0].name,
            broadened=True,
            matched_span=inside[0].name if specific else None,
        )


class _Collector:
    def __init__(self, limit: int):
        self.limit = limit
        self.rows: list[ProductRow] = []
        self._seen: set[str] = set()

    def extend(self, rows: Iterable[ProductRow]) -> None:
        for row in rows:
            if len(self.rows) >= self.limit:
                return
            if row.report_no not in self._seen:
                self._seen.add(row.report_no)
                self.rows.append(row)


def broadening_token(name: str) -> str | None:
    tokens = name.split()
    if len(tokens) < 2:
        return None
    if len(tokens[-1]) >= _MIN_BROADENING_TOKEN:
        return tokens[-1]
    best: str | None = None
    for token in tokens:
        if len(token) >= _MIN_BROADENING_TOKEN and (best is None or len(token) >= len(best)):
            best = token
    return best


# --- 확정 --------------------------------------------------------------------

_KNOWN_SUFFIX = re.compile(
    r"^(cr|골드|gold|플러스|plus|프리미엄|premium|s|ex|z|정|캡슐|엔|n|파워|power"
    r"|[0-9]+(\.[0-9]+)?|[a-z]{1,3}[0-9]{0,2})$",
    re.IGNORECASE,
)
_WEIGHT = {"MATCH": 2, "PARTIAL": 1, "UNKNOWN": 0, "MISMATCH": -3}
_COMPANY_NOISE = re.compile("주식회사|㈜|주")


def match(name: str, rows: Sequence[ProductRow], known: KnownFacts = KnownFacts()) -> MatchResult:
    """후보를 재서 상태를 정한다. 위에서부터 강한 근거다.

    신고번호 일치               확정. 형제 제품이 있어도 번호가 가른다
    이름과 제조사가 같음        확정. 동명 제품을 제조사가 가른다
    이름이 같고 형제 제품 없음  확정
    그 밖                       후보를 보이고 고르게 한다
    """
    if not rows:
        return MatchResult(UNRESOLVED, "NONE")

    candidates = []
    for row in rows:
        signals = [
            _name_signal(name, row.name),
            _company_signal(known.company, known.seller, row.company),
            _report_no_signal(known.report_no, row.report_no),
            _ingredient_signal(known.ingredients, row),
        ]
        candidates.append(Candidate(row, signals, sum(_WEIGHT[s.result] for s in signals)))

    query = normalize_name(name)
    candidates.sort(
        key=lambda c: (
            -c.rank,
            -_shared_prefix(query, normalize_name(c.row.name)),
            len(normalize_name(c.row.name)),
        )
    )
    top = candidates[0]
    name_result = top.signals[0].result
    company_result = top.signals[1].result
    report_no_result = top.signals[2].result
    tied = len(candidates) > 1 and candidates[1].rank == top.rank
    top_name = normalize_name(top.row.name)
    names = [normalize_name(c.row.name) for c in candidates]
    siblings = any(n != query and n.startswith(query) for n in names)
    top_siblings = any(n != top_name and n.startswith(top_name) for n in names)

    evidence = "NONE"
    if "MISMATCH" in (name_result, company_result, report_no_result):
        status = UNRESOLVED
    elif report_no_result == "MATCH":
        status, evidence = EXACT, "REPORT_NO"
    elif name_result == "MATCH" and company_result == "MATCH":
        status, evidence = EXACT, "NAME_AND_MANUFACTURER"
    elif tied:
        status = MULTIPLE
    elif name_result == "MATCH":
        status, evidence = (MULTIPLE, "NONE") if siblings else (EXACT, "NAME_UNIQUE")
    elif name_result == "PARTIAL":
        status = MULTIPLE if top_siblings else LIKELY
    else:
        status = MULTIPLE
    return MatchResult(status, evidence, None if status == UNRESOLVED else top, candidates)


def _name_signal(ad_name: str, registered: str) -> Signal:
    a, r = normalize_name(ad_name), normalize_name(registered)
    if not a:
        return Signal("제품명", "UNKNOWN", "광고에서 제품명을 확인하지 못했습니다.")
    if a == r:
        return Signal("제품명", "MATCH", f"“{registered}”와 같습니다.")
    if r.startswith(a):
        tail = r[len(a) :]
        why = (
            "제형이나 성분 표기로 흔히 붙는 꼬리입니다." if _KNOWN_SUFFIX.match(tail) else "신고명에만 있는 표기입니다."
        )
        return Signal("제품명", "PARTIAL", f"신고명 “{registered}”에는 “{tail}”가 더 붙어 있습니다. {why}")
    if a.startswith(r):
        return Signal(
            "제품명", "PARTIAL", f"입력한 이름이 신고명 “{registered}”보다 깁니다. 광고에서 덧붙인 말일 수 있습니다."
        )
    if a in r or r in a:
        return Signal("제품명", "PARTIAL", f"입력한 이름과 신고명 “{registered}”가 일부 겹칩니다.")
    return Signal("제품명", "MISMATCH", f"신고명 “{registered}”와 다릅니다.")


def _company_signal(known: str, seller: str, registered: str) -> Signal:
    def same(value: str) -> bool:
        a = _COMPANY_NOISE.sub("", normalize_name(value))
        r = _COMPANY_NOISE.sub("", normalize_name(registered))
        return bool(a) and (a in r or r in a)

    if known.strip():
        if same(known):
            return Signal("제조사", "MATCH", f"“{registered}”와 같습니다.")
        return Signal("제조사", "MISMATCH", f"입력은 “{known}”, 신고는 “{registered}”입니다.")
    if seller.strip() and same(seller):
        return Signal("제조사", "MATCH", f"판매원 “{seller}”가 신고 업소 “{registered}”와 같습니다.")
    # 제조를 맡기고 판매만 하는 회사가 많아 판매원이 다르다고 다른 제품으로 보지 않는다.
    return Signal("제조사", "UNKNOWN", f"신고 제조사는 “{registered}”입니다.")


def _report_no_signal(known: str, registered: str) -> Signal:
    if not known.strip():
        return Signal("신고번호", "UNKNOWN", f"신고번호 {registered}로 등록된 제품입니다.")
    if re.sub(r"\D", "", known) == re.sub(r"\D", "", registered):
        return Signal("신고번호", "MATCH", f"{registered}로 일치합니다.")
    return Signal("신고번호", "MISMATCH", f"입력은 {known}, 신고는 {registered}입니다.")


def _ingredient_signal(known: Sequence[str], row: ProductRow) -> Signal:
    if not known:
        return Signal("기능성 원료", "UNKNOWN", "광고에서 성분명을 확인하지 못했습니다.")
    raw = normalize(f"{row.raw_materials} {row.primary_function}")
    hits = [k for k in known if k.strip() and k.strip() in raw]
    if not hits:
        return Signal("기능성 원료", "MISMATCH", f"{', '.join(known[:3])}를 신고 원재료에서 찾지 못했습니다.")
    result = "MATCH" if len(hits) == len(known) else "PARTIAL"
    return Signal("기능성 원료", result, f"{', '.join(hits[:3])}가 신고 원재료에 있습니다.")


def _shared_prefix(a: str, b: str) -> int:
    count = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        count += 1
    return count
