"""화면이 쓰는 API. 보류, 확정, 이력, 실패를 실제 DB 에서 확인한다."""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.utils import timezone

from catalog.models import Product
from engine import replay
from engine.sample_model import SampleChatModel
from engine.text import find_span
from reviews import services
from reviews.models import Citation, ClaimResult, HumanDecision, ReviewRequest, ReviewRun

pytestmark = pytest.mark.django_db

AD = "탄수화물이 지방으로 합성되는 것을 억제하여 체지방 감소에 도움을 줄 수 있어요\n2주 만에 -5kg\n상큼한 레몬맛"
QUERY, COMPANY = "가르시니아캄보지아", "코xxxx비티(주)"


def reviewed(api, method="multi"):
    review = api.create(QUERY, AD, COMPANY).json()
    events = api.run(review["id"], method)
    return events[-1]["review"], events


# --- 상태와 메타 ----------------------------------------------------------------


def test_health_and_meta_say_what_is_loaded(api):
    assert api.get("health").json() == {"status": "ok", "database": True}
    meta = api.get("meta").json()
    assert meta["llm"] == {"provider": "sample", "model": "", "sample": True}
    assert meta["data"]["row_count"] == Product.objects.count()
    assert meta["data"]["is_sample"] is True
    assert meta["data"]["data_date"]


def test_every_demo_case_opens(api):
    expected = {
        "overreach": "READY",
        "condition": "READY",
        "no-evidence": "READY",
        "similar": "NEEDS_PRODUCT",
        "unidentified": "NEEDS_PRODUCT",
    }
    samples = api.get("samples").json()["samples"]
    assert {s["id"] for s in samples} == set(expected)
    for sample in samples:
        review = api.create(sample["product_query"], sample["ad_text"], sample["company"]).json()
        assert review["status"] == expected[sample["id"]], sample["id"]


# --- 제품 확인과 보류 -------------------------------------------------------------


def test_unidentified_product_is_held_and_never_judged(api):
    """제품을 못 찾으면 문구가 과장돼 보여도 판정하지 않는다."""
    review = api.create("슬로우나잇 컷티", "2주 만에 10kg 감량\n암을 치료합니다").json()
    assert review["status"] == "NEEDS_PRODUCT"
    assert review["candidates"] == []
    assert {(c["verdict"], c["hold_reason"]) for c in review["held_claims"]} == {("HOLD", "PRODUCT_UNCONFIRMED")}
    blocked = api.post(f"reviews/{review['id']}/runs", {"method": "multi"})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PRODUCT_UNCONFIRMED"
    assert ClaimResult.objects.count() == 0


def test_similar_products_wait_for_a_person(api):
    review = api.create("다이어트 가르시니아", AD).json()
    assert review["status"] == "NEEDS_PRODUCT"
    assert len(review["candidates"]) > 1
    chosen = review["candidates"][1]
    confirmed = api.post(f"reviews/{review['id']}/product", {"report_no": chosen["report_no"]}).json()
    assert confirmed["product"]["report_no"] == chosen["report_no"]
    assert confirmed["match_evidence"] == "USER_CONFIRMED"
    assert api.run(review["id"])[-1]["review"]["status"] == "DONE"


def test_only_shown_candidates_can_be_chosen(api):
    review = api.create("다이어트 가르시니아", AD).json()
    other = Product.objects.get(name="홍어껍질콜라겐펩타이드")
    response = api.post(f"reviews/{review['id']}/product", {"report_no": other.report_no})
    assert (response.status_code, response.json()["error"]["code"]) == (400, "NOT_A_CANDIDATE")


def test_confirmed_product_cannot_be_swapped(api):
    review = api.create("다이어트 가르시니아", AD).json()
    first, second = review["candidates"][:2]
    api.post(f"reviews/{review['id']}/product", {"report_no": first["report_no"]})
    again = api.post(f"reviews/{review['id']}/product", {"report_no": first["report_no"]})
    swapped = api.post(f"reviews/{review['id']}/product", {"report_no": second["report_no"]})
    assert (again.status_code, swapped.status_code) == (200, 409)


def test_database_refuses_a_review_without_product(api):
    api.create("슬로우나잇 컷티", AD)
    with pytest.raises(IntegrityError), transaction.atomic():
        ReviewRequest.objects.update(status="DONE")


# --- 검토 결과 ------------------------------------------------------------------


@pytest.mark.parametrize("method", ["rules", "single", "multi"])
def test_review_returns_verdicts_with_openable_evidence(api, method):
    review, events = reviewed(api, method)
    run = review["runs"][0]
    assert run["method"] == method
    assert [c["verdict"] for c in run["claims"]] == ["ALIGNED", "OVERREACH", "HOLD"]
    for claim in run["claims"]:
        assert AD[claim["start"] : claim["end"]] == claim["text"]
        for citation in claim["citations"]:
            assert citation["text"][citation["start"] : citation["end"]] == citation["quote"]
            assert citation["source_url"].startswith("http")
            assert citation["as_of"]
    assert run["claims"][1]["phrase"] in run["claims"][1]["text"]
    assert run["claims"][1]["suggestion"]
    assert any(c["section"] == "REGULATION" for c in run["claims"][1]["citations"])
    assert [e["step"]["role"] for e in events if "step" in e] == [s["role"] for s in run["steps"]]


def test_citations_belong_to_the_confirmed_product(api):
    review, _ = reviewed(api)
    cited = Citation.objects.filter(passage__document__kind="PRODUCT").select_related("passage__document__product")
    assert cited
    for citation in cited:
        assert citation.passage.document.product.report_no == review["product"]["report_no"]
        assert find_span(citation.quote, citation.passage.text)


def test_provider_and_method_are_recorded(api):
    review, _ = reviewed(api, "multi")
    api.run(review["id"], "rules")
    runs = {r.method: r for r in ReviewRun.objects.all()}
    assert (runs["multi"].provider, runs["multi"].prompt_version != "") == ("sample", True)
    assert (runs["rules"].provider, runs["rules"].prompt_version) == ("code", "")


# --- 반복 저장 ------------------------------------------------------------------


def test_saving_twice_keeps_one_review(api):
    first = api.create(QUERY, AD, COMPANY, key="same-key-1")
    second = api.create(QUERY, AD, COMPANY, key="same-key-1")
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    assert ReviewRequest.objects.count() == 1
    changed = api.create(QUERY, AD + "\n다른 문구", COMPANY, key="same-key-1")
    assert (changed.status_code, changed.json()["error"]["code"]) == (409, "KEY_REUSED")


def test_running_the_same_method_twice_reuses_the_result(api):
    review, _ = reviewed(api)
    events = api.run(review["id"])
    assert [list(e) for e in events] == [["review"]]
    assert ReviewRun.objects.count() == 1
    api.run(review["id"], "single")
    assert ReviewRun.objects.count() == 2


def test_a_second_run_waits_for_the_first(api):
    review = api.create(QUERY, AD, COMPANY).json()
    ReviewRequest.objects.update(status="RUNNING", updated_at=timezone.now())
    busy = api.post(f"reviews/{review['id']}/runs", {"method": "multi"})
    assert (busy.status_code, busy.json()["error"]["code"]) == (409, "RUN_IN_PROGRESS")
    # 서버가 멈춰 '검토 중'으로 남은 검수는 시간이 지나면 다시 돌릴 수 있다.
    ReviewRequest.objects.update(updated_at=timezone.now() - services.STALE_AFTER * 2)
    assert api.run(review["id"])[-1]["review"]["status"] == "DONE"


# --- 사람 검토 ------------------------------------------------------------------


def decide(api, claim_id, key, **body):
    return api.post(f"claims/{claim_id}/decisions", {"idempotency_key": key, "verdict": "ALIGNED", **body})


def test_decisions_pile_up_without_changing_the_result(api):
    review, _ = reviewed(api)
    claim = review["runs"][0]["claims"][1]
    assert decide(api, claim["id"], "decision-1", verdict="HOLD", note="수치 근거 요청").status_code == 201
    assert decide(api, claim["id"], "decision-1", verdict="HOLD", note="수치 근거 요청").status_code == 200
    assert decide(api, claim["id"], "decision-2", verdict="OVERREACH", suggestion="수치 삭제").status_code == 201
    saved = api.get(f"reviews/{review['id']}").json()["runs"][0]["claims"][1]
    assert saved["verdict"] == "OVERREACH"
    assert [(d["verdict"], d["note"], d["suggestion"]) for d in saved["decisions"]] == [
        ("HOLD", "수치 근거 요청", ""),
        ("OVERREACH", "", "수치 삭제"),
    ]


def test_decision_key_is_not_reused_for_other_content(api):
    review, _ = reviewed(api)
    claim_id = review["runs"][0]["claims"][0]["id"]
    decide(api, claim_id, "decision-1")
    assert decide(api, claim_id, "decision-1", verdict="HOLD").status_code == 409
    assert HumanDecision.objects.count() == 1


# --- 작업공간과 로그인 -------------------------------------------------------------


def test_other_visitors_cannot_see_or_change_my_review(api, other_api):
    review, _ = reviewed(api)
    claim_id = review["runs"][0]["claims"][0]["id"]
    assert other_api.get(f"reviews/{review['id']}").status_code == 404
    assert other_api.post(f"reviews/{review['id']}/runs", {"method": "rules"}).status_code == 404
    assert decide(other_api, claim_id, "decision-1").status_code == 404
    assert other_api.get("reviews").json()["total"] == 0
    assert api.get("reviews").json()["total"] == 1


def test_history_counts_verdicts(api):
    reviewed(api)
    row = api.get("reviews").json()["reviews"][0]
    assert row["latest"] == {
        "method_label": "Multi-Agent",
        "provider": "sample",
        "aligned": 1,
        "overreach": 1,
        "held": 1,
        "decided": 0,
    }


def test_login_is_required_when_demo_is_off(api, settings):
    settings.DEMO_MODE = False
    assert api.get("meta").status_code == 200
    blocked = api.get("reviews")
    assert (blocked.status_code, blocked.json()["error"]["code"]) == (401, "LOGIN_REQUIRED")
    user = User.objects.create_user("reviewer", password="review-pass-1")
    api.client.force_login(user)
    review, _ = reviewed(api)
    assert ReviewRequest.objects.get(pk=review["id"]).owner == user


# --- 입력과 실패 ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("ad", "code"),
    [("", "INVALID_INPUT"), ("★★★", "NO_CLAIMS"), ("가나다\n" * 21, "TOO_MANY_CLAIMS"), ("가" * 201, "CLAIM_TOO_LONG")],
)
def test_bad_ad_text_is_explained(api, ad, code):
    response = api.create(QUERY, ad, COMPANY)
    assert (response.status_code, response.json()["error"]["code"]) == (400, code)
    assert ReviewRequest.objects.count() == 0


class BrokenModel(SampleChatModel):
    def _generate(self, *args, **kwargs):
        raise TimeoutError("timed out")


@pytest.mark.skipif(replay.LOCKED, reason="모델을 부르는 자리가 잠겨 있다")
def test_timeout_is_saved_as_a_failure_and_can_be_retried(api, monkeypatch):
    review = api.create(QUERY, AD, COMPANY).json()
    monkeypatch.setattr(services, "chat_model", lambda: BrokenModel())
    last = api.run(review["id"])[-1]
    assert last["error"]["code"] == "LLM_TIMEOUT"
    assert last["review"]["status"] == "FAILED"
    assert last["review"]["runs"][0]["claims"] == []
    assert last["review"]["runs"][0]["steps"][0]["failure_reason"]

    monkeypatch.setattr(services, "chat_model", lambda: SampleChatModel())
    assert api.run(review["id"])[-1]["review"]["status"] == "DONE"


def test_a_late_run_does_not_touch_the_run_that_replaced_it(api):
    review = ReviewRequest.objects.get(pk=api.create(QUERY, AD, COMPANY).json()["id"])
    late = services.start_run(review, "multi")
    steps = services.execute(late)
    next(steps)
    ReviewRequest.objects.update(updated_at=timezone.now() - services.STALE_AFTER * 2)
    newer = services.start_run(review, "multi")

    list(steps)
    late.refresh_from_db()
    newer.refresh_from_db()
    review.refresh_from_db()
    assert (late.status, late.error_code) == ("FAILED", "INTERRUPTED")
    assert (newer.status, review.status) == ("RUNNING", "RUNNING")
    # 늦게 끝난 실행의 판정은 저장하지 않는다.
    assert not late.claims.exists()


def test_results_that_cannot_be_saved_leave_nothing_behind(api, monkeypatch):
    """판정 저장과 실행 완료는 한 묶음이다. 중간에 실패하면 판정이 반만 남지 않는다."""
    review = api.create(QUERY, AD, COMPANY).json()
    run = services.start_run(ReviewRequest.objects.get(pk=review["id"]), "multi")

    def broken(issues):
        raise ValueError("저장 중 오류")

    monkeypatch.setattr(services.standards, "headings_for", broken)
    list(services.execute(run))
    run.refresh_from_db()
    assert (run.status, run.error_code) == ("FAILED", "INTERNAL")
    assert not run.claims.exists()
    assert ReviewRequest.objects.get(pk=review["id"]).status == "FAILED"


def test_closed_connection_does_not_leave_the_review_running(api):
    review = api.create(QUERY, AD, COMPANY).json()
    run = services.start_run(ReviewRequest.objects.get(pk=review["id"]), "multi")
    steps = services.execute(run)
    next(steps)
    steps.close()
    run.refresh_from_db()
    assert (run.status, run.error_code) == ("FAILED", "INTERRUPTED")
    assert ReviewRequest.objects.get(pk=review["id"]).status == "FAILED"


def test_missing_key_is_reported_before_the_run_starts(api, settings):
    settings.LLM_PROVIDER, settings.GEMINI_API_KEY = "gemini", ""
    review = api.create(QUERY, AD, COMPANY).json()
    response = api.post(f"reviews/{review['id']}/runs", {"method": "multi"})
    assert (response.status_code, response.json()["error"]["code"]) == (503, "MODEL_NOT_CONFIGURED")
    assert ReviewRun.objects.count() == 0
