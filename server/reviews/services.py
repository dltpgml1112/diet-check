"""검수 요청을 만들고, 제품을 확정하고, 검토를 돌려 저장한다."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from catalog.models import EvidenceDocument, EvidencePassage, Product
from catalog.services import current_document, name_index
from engine import identify, llm, ocr, photo, replay, rules, standards, types
from engine.claims import MAX_CLAIM_CHARS, MAX_CLAIMS, split_claims
from engine.prompts import PROMPT_VERSION
from engine.sample_model import SampleChatModel
from engine.text import find_span

from .errors import ReviewError
from .models import AgentStep, Citation, ClaimResult, HumanDecision, ReviewRequest, ReviewRun

logger = logging.getLogger("dietcheck.review")

Status = ReviewRequest.Status
# 이보다 오래 '검토 중'이면 서버가 중간에 멈춘 것으로 보고 다시 돌릴 수 있게 한다.
STALE_AFTER = timedelta(minutes=5)
CANDIDATE_LIMIT = 8


# --- 제품 식별 ----------------------------------------------------------------


def identify_product(query: str, company: str = "", report_no: str = "") -> identify.MatchResult:
    """이름으로 찾고, 확신이 없으면 후보만 돌려준다.

    신고번호를 줘도 이름 검색 결과 안에 있어야 확정한다. 이름과 무관한 번호로 제품을
    바꿔치기할 수 없게 하기 위해서다.
    """
    hit = name_index().search(query)
    known = identify.KnownFacts(company=company, report_no=report_no)
    # 쇼핑몰 제목 안에서 찾은 신고명이 충분히 특정하면 그 이름으로 맞춘다.
    return identify.match(hit.matched_span or query, hit.rows, known)


# --- 광고 사진 ----------------------------------------------------------------


@dataclass(frozen=True)
class PhotoReading:
    phrases: list[photo.Phrase]
    product: str
    company: str


def read_photo(data: bytes) -> PhotoReading:
    try:
        lines = ocr.read(data)
    except ocr.UnreadableImage as error:
        raise ReviewError("BAD_PHOTO", "사진을 열지 못했습니다. JPG나 PNG 사진인지 확인해 주세요.") from error
    except ocr.Busy as error:
        raise ReviewError("BUSY", "사진이 몰려 있습니다. 잠시 뒤에 다시 찍어 주세요.", 503) from error
    if not lines:
        raise ReviewError("NO_TEXT", "사진에서 글자를 찾지 못했습니다. 글자가 크게 나오도록 다시 찍어 주세요.", 422)
    return PhotoReading(photo.phrases(lines), *photo.find_product(lines, name_index()))


# --- 검수 요청 ----------------------------------------------------------------


def create_review(
    *, workspace: str, owner, key: str, product_query: str, company: str, ad_text: str
) -> tuple[ReviewRequest, bool]:
    """같은 키로 다시 오면 처음 만든 것을 돌려준다."""
    _check_claims(ad_text)
    found = ReviewRequest.objects.filter(workspace=workspace, idempotency_key=key).first()
    if found:
        return _same_request(found, product_query, company, ad_text), False

    result = identify_product(product_query, company)
    confirmed = result.status == identify.EXACT and result.best is not None
    product = Product.objects.get(report_no=result.best.row.report_no) if confirmed else None
    try:
        with transaction.atomic():
            review = ReviewRequest.objects.create(
                workspace=workspace,
                owner=owner,
                idempotency_key=key,
                product_query=product_query,
                company_hint=company,
                ad_text=ad_text,
                product=product,
                match_status=result.status,
                match_evidence=result.evidence if confirmed else "",
                status=Status.READY if confirmed else Status.NEEDS_PRODUCT,
            )
    except IntegrityError:
        # 같은 요청이 거의 동시에 두 번 온 경우. 먼저 저장된 것을 쓴다.
        found = ReviewRequest.objects.get(workspace=workspace, idempotency_key=key)
        return _same_request(found, product_query, company, ad_text), False
    return review, True


def _same_request(found: ReviewRequest, product_query: str, company: str, ad_text: str) -> ReviewRequest:
    if (found.product_query, found.company_hint, found.ad_text) != (product_query, company, ad_text):
        raise ReviewError("KEY_REUSED", "이미 다른 내용에 쓴 중복 방지 키입니다.", status=409)
    return found


def _check_claims(ad_text: str) -> list[types.Claim]:
    claims = split_claims(ad_text)
    if not claims:
        raise ReviewError("NO_CLAIMS", "검토할 문구가 없습니다.")
    if len(claims) > MAX_CLAIMS:
        raise ReviewError(
            "TOO_MANY_CLAIMS", f"문구는 한 번에 {MAX_CLAIMS}개까지 검토합니다. 지금은 {len(claims)}개입니다."
        )
    long = next((c for c in claims if len(c.text) > MAX_CLAIM_CHARS), None)
    if long:
        raise ReviewError(
            "CLAIM_TOO_LONG", f"한 문구는 {MAX_CLAIM_CHARS}자까지입니다. 줄을 나눠 주세요: “{long.text[:20]}…”"
        )
    return claims


def candidates_for(review: ReviewRequest) -> list[identify.Candidate]:
    return identify_product(review.product_query, review.company_hint).candidates[:CANDIDATE_LIMIT]


def confirm_product(review: ReviewRequest, report_no: str) -> ReviewRequest:
    """사람이 고른 제품으로 확정한다. 보여 준 후보 안에서만 고를 수 있다."""
    if review.product_id and review.product.report_no == report_no:
        return review
    if review.product_id:
        raise ReviewError(
            "PRODUCT_LOCKED", "이미 제품을 확정한 검수입니다. 다른 제품은 새 검수로 만들어 주세요.", status=409
        )
    if report_no not in {c.row.report_no for c in candidates_for(review)}:
        raise ReviewError("NOT_A_CANDIDATE", "보여 드린 후보에 없는 제품입니다.")
    product = Product.objects.get(report_no=report_no)
    changed = ReviewRequest.objects.filter(pk=review.pk, product__isnull=True).update(
        product=product, match_evidence="USER_CONFIRMED", status=Status.READY, updated_at=timezone.now()
    )
    review.refresh_from_db()
    if not changed and review.product_id != product.pk:
        raise ReviewError("PRODUCT_LOCKED", "이미 다른 제품으로 확정한 검수입니다.", status=409)
    return review


# --- 검토 실행 ----------------------------------------------------------------


@lru_cache(maxsize=1)
def chat_model():
    if settings.LLM_PROVIDER == "sample":
        return SampleChatModel()
    if settings.LLM_PROVIDER == "gemini":
        if not settings.GEMINI_API_KEY:
            raise ReviewError("MODEL_NOT_CONFIGURED", "GEMINI_API_KEY 가 없습니다.", status=503)
        return llm.gemini(
            settings.GEMINI_MODEL,
            settings.GEMINI_API_KEY,
            settings.LLM_TIMEOUT_SECONDS,
            settings.LLM_MAX_RETRIES,
        )
    raise ReviewError("MODEL_NOT_CONFIGURED", f"모르는 제공자입니다: {settings.LLM_PROVIDER}", status=503)


def model_label(method: str) -> tuple[str, str]:
    """(제공자, 모델). 규칙 방식은 모델을 부르지 않는다."""
    if method == types.RULES:
        return "code", ""
    if settings.LLM_PROVIDER == "sample":
        return "sample", ""
    return settings.LLM_PROVIDER, settings.GEMINI_MODEL


def context_for(product: Product) -> types.ProductContext:
    document = current_document(product)
    return types.ProductContext(
        name=product.name,
        company=product.company,
        primary_function=product.primary_function,
        passages=tuple(types.Passage(p.id, p.section, p.heading, p.text) for p in document.passages.all()),
    )


def finished_run(review: ReviewRequest, method: str) -> ReviewRun | None:
    """같은 방식, 같은 모델, 같은 프롬프트로 이미 끝낸 실행."""
    provider, model = model_label(method)
    return review.runs.filter(
        method=method,
        provider=provider,
        model=model,
        prompt_version="" if method == types.RULES else PROMPT_VERSION,
        status=ReviewRun.Status.DONE,
    ).first()


@transaction.atomic
def start_run(review: ReviewRequest, method: str) -> ReviewRun:
    """검수 하나에 실행은 한 번에 하나만 돈다."""
    if not review.product_id:
        raise ReviewError("PRODUCT_UNCONFIRMED", "제품을 확정하기 전에는 검토하지 않습니다.", status=409)
    if method != types.RULES:
        chat_model()
    sample = settings.LLM_PROVIDER == "sample" or method == types.RULES
    if replay.LOCKED and not (
        sample
        and replay.can_review(
            method, context_for(review.product), split_claims(review.ad_text), settings.RETRIEVAL_TOP_K
        )
    ):
        raise ReviewError(
            "CORE_LOCKED",
            "공개본에는 판정 핵심이 잠겨 있어 준비된 예시만 검토합니다. 예시에서 하나를 골라 주세요.",
            status=503,
        )
    now = timezone.now()
    claimed = ReviewRequest.objects.filter(
        ~Q(status=Status.RUNNING) | Q(updated_at__lt=now - STALE_AFTER), pk=review.pk, product__isnull=False
    ).update(status=Status.RUNNING, updated_at=now)
    if not claimed:
        raise ReviewError("RUN_IN_PROGRESS", "이 검수는 지금 검토 중입니다.", status=409)
    review.runs.filter(status=ReviewRun.Status.RUNNING).update(status=ReviewRun.Status.FAILED, error_code="INTERRUPTED")
    provider, model = model_label(method)
    return ReviewRun.objects.create(
        review=review,
        method=method,
        provider=provider,
        model=model,
        prompt_version="" if method == types.RULES else PROMPT_VERSION,
    )


def execute(run: ReviewRun) -> Iterator[types.Step]:
    """검토를 돌리면서 단계 기록을 저장하고 내보낸다. 끝나면 결과를 저장한다."""
    started = time.perf_counter()
    claims = split_claims(run.review.ad_text)
    error_code, result = "INTERRUPTED", None
    try:
        reviewer = replay.reviewer(
            run.method,
            context_for(run.review.product),
            claims,
            None if run.method == types.RULES else chat_model(),
            settings.RETRIEVAL_TOP_K,
        )
        for order, step in enumerate(reviewer.stream(), start=1):
            _save_step(run, order, step)
            yield step
        error_code, result = reviewer.result.error_code, reviewer.result
    except GeneratorExit:
        # 사용자가 화면을 닫았다. 실행은 실패로 닫고 다시 돌릴 수 있게 둔다.
        raise
    except Exception:
        logger.exception("review failed", extra={"run_id": run.pk})
        error_code = "INTERNAL"
    finally:
        latency = round((time.perf_counter() - started) * 1000)
        try:
            _finish(run, error_code, latency, claims, result)
        except Exception:
            logger.exception("saving results failed", extra={"run_id": run.pk})
            _finish(run, "INTERNAL", latency)


def _save_step(run: ReviewRun, order: int, step: types.Step) -> None:
    AgentStep.objects.create(
        run=run,
        order=order,
        role=step.role,
        attempt=step.attempt,
        status=step.status,
        input=step.input,
        output=step.output,
        failure_reason=step.failure_reason[:300],
        latency_ms=step.latency_ms,
        input_tokens=step.input_tokens,
        output_tokens=step.output_tokens,
    )
    logger.info(
        "agent_step",
        extra={
            "run_id": run.pk,
            "method": run.method,
            "role": step.role,
            "attempt": step.attempt,
            "status": step.status,
            "ms": step.latency_ms,
            "input_tokens": step.input_tokens,
            "output_tokens": step.output_tokens,
            "failure_reason": step.failure_reason,
        },
    )


def _save_results(run: ReviewRun, claims: Sequence[types.Claim], result: types.RunResult) -> None:
    by_id = {c.id: c for c in claims}
    regulations = {
        p.heading: p
        for p in EvidencePassage.objects.filter(
            document__kind=EvidenceDocument.Kind.REGULATION, document__is_current=True
        )
    }
    passages = EvidencePassage.objects.in_bulk({c.passage_id for j in result.judgements for c in j.citations})
    for judgement in result.judgements:
        claim = by_id[judgement.claim_id]
        saved = ClaimResult.objects.create(
            run=run,
            order=claim.id,
            text=claim.text,
            start=claim.start,
            end=claim.end,
            phrase=judgement.phrase,
            verdict=judgement.verdict,
            issues=judgement.issues,
            hold_reason=judgement.hold_reason,
            expression_type=rules.classify_form(claim.text),
            rationale=judgement.rationale,
            suggestion=judgement.suggestion,
        )
        citations = []
        for citation in judgement.citations:
            passage = passages[citation.passage_id]
            # 저장하기 직전에 한 번 더 본다. 원문에 없는 인용은 DB 에 들어가지 않는다.
            span = find_span(citation.quote, passage.text)
            if span is None:
                raise ValueError("원문에 없는 인용이 저장 단계까지 왔다.")
            citations.append(Citation(claim=saved, passage=passage, quote=citation.quote, start=span[0], end=span[1]))
        for prefix in standards.headings_for(judgement.issues):
            passage = next((p for heading, p in regulations.items() if heading.startswith(prefix)), None)
            if passage:
                citations.append(
                    Citation(claim=saved, passage=passage, quote=passage.text, start=0, end=len(passage.text))
                )
        Citation.objects.bulk_create(citations, ignore_conflicts=True)


@transaction.atomic
def _finish(
    run: ReviewRun,
    error_code: str,
    latency_ms: int,
    claims: Sequence[types.Claim] = (),
    result: types.RunResult | None = None,
) -> None:
    """실행을 닫고 판정을 저장한다. 둘은 함께 되거나 함께 안 된다."""
    # start_run 과 같은 순서(검수, 실행)로 잡아야 서로 기다리지 않는다.
    ReviewRequest.objects.select_for_update().filter(pk=run.review_id).first()
    steps = list(run.steps.all())
    values = {
        "status": ReviewRun.Status.FAILED if error_code else ReviewRun.Status.DONE,
        "error_code": error_code,
        "latency_ms": latency_ms,
        "input_tokens": sum(s.input_tokens for s in steps),
        "output_tokens": sum(s.output_tokens for s in steps),
    }
    # 너무 오래 걸려 다음 실행이 이미 자리를 넘겨받았으면 손대지 않는다.
    if not ReviewRun.objects.filter(pk=run.pk, status=ReviewRun.Status.RUNNING).update(**values):
        return
    if not error_code and result is not None:
        _save_results(run, claims, result)
    run.refresh_from_db()
    # 다른 방식으로 이미 끝낸 결과가 있으면 검수 자체는 완료로 둔다.
    done = run.review.runs.filter(status=ReviewRun.Status.DONE).exists()
    ReviewRequest.objects.filter(pk=run.review_id, status=Status.RUNNING).update(
        status=Status.DONE if done else Status.FAILED, updated_at=timezone.now()
    )


# --- 사람 검토 ----------------------------------------------------------------


def record_decision(
    claim: ClaimResult, *, reviewer, key: str, verdict: str, suggestion: str, note: str
) -> tuple[HumanDecision, bool]:
    """판정을 덮어쓰지 않고 기록을 하나 더한다. 같은 키로 다시 오면 처음 기록을 돌려준다."""
    values = {"verdict": verdict, "suggestion": suggestion, "note": note}
    decision, created = HumanDecision.objects.get_or_create(
        claim=claim, idempotency_key=key, defaults={"reviewer": reviewer, **values}
    )
    if not created and any(getattr(decision, name) != value for name, value in values.items()):
        raise ReviewError("KEY_REUSED", "이미 다른 내용에 쓴 중복 방지 키입니다.", status=409)
    return decision, created
