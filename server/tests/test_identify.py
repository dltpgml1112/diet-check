"""제품 식별. 확신이 없으면 멈추는 동작을 고정한다."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from django.conf import settings

from engine import identify
from engine.text import normalize_name
from reviews import services
from reviews.management.commands.evaluate import evaluate_identification

GOLD = json.loads((settings.REPO_ROOT / "evaluation" / "gold" / "identification.json").read_text(encoding="utf-8"))


def rows(*names: tuple[str, str]):
    return [
        SimpleNamespace(
            report_no=str(1000 + i),
            name=name,
            name_norm=normalize_name(name),
            company=company,
            primary_function="체지방 감소에 도움을 줄 수 있음",
            raw_materials="",
        )
        for i, (name, company) in enumerate(names)
    ]


def find(query: str, data, **known) -> identify.MatchResult:
    hit = identify.NameIndex(data).search(query)
    return identify.match(hit.matched_span or query, hit.rows, identify.KnownFacts(**known))


def test_unique_name_is_confirmed():
    result = find("슬림 정", rows(("슬림정", "가나"), ("다른제품", "다라")))
    assert (result.status, result.evidence) == (identify.EXACT, "NAME_UNIQUE")


def test_sibling_product_stops_confirmation():
    result = find("슬림정", rows(("슬림정", "가나"), ("슬림정 플러스", "가나")))
    assert result.status == identify.MULTIPLE
    assert len(result.candidates) == 2


def test_same_name_needs_manufacturer():
    data = rows(("슬림정", "가나제약"), ("슬림정", "다라바이오"))
    assert find("슬림정", data).status == identify.MULTIPLE
    confirmed = find("슬림정", data, company="다라바이오")
    assert (confirmed.status, confirmed.best.row.company) == (identify.EXACT, "다라바이오")


def test_wrong_manufacturer_is_not_confirmed():
    result = find("슬림정", rows(("슬림정", "가나제약")), company="없는회사")
    assert result.status == identify.UNRESOLVED
    assert result.best is None


def test_report_number_beats_siblings():
    data = rows(("슬림정", "가나"), ("슬림정 플러스", "가나"))
    result = find("슬림정", data, report_no="1001")
    assert (result.status, result.evidence, result.best.row.report_no) == (identify.EXACT, "REPORT_NO", "1001")


def test_short_ingredient_name_inside_title_is_not_confirmed():
    """‘키토산’처럼 짧은 신고명이 제목에 들어 있다고 그 제품으로 정하지 않는다."""
    result = find("우리아이 키토산 듬뿍 다이어트 젤리", rows(("키토산", "가나")))
    assert result.status != identify.EXACT


def test_unknown_product_is_unresolved():
    assert find("없는 제품", rows(("슬림정", "가나"))).status == identify.UNRESOLVED


@pytest.mark.django_db
def test_gold_set_never_confirms_the_wrong_product():
    result = evaluate_identification(GOLD["cases"])
    assert result["wrong_confirmations"] == 0
    # 지어낸 이름에 실제 신고명이 들어 있어 후보를 보이는 한 건만 남아 있다. 늘어나면 실패한다.
    assert {m["id"] for m in result["misses"]} <= {"I22"}


@pytest.mark.django_db
def test_shopping_mall_title_is_matched_by_registered_name():
    result = services.identify_product("[1+1] 홍어껍질콜라겐펩타이드 30포 무료배송")
    assert result.best.row.name == "홍어껍질콜라겐펩타이드"
