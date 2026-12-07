from __future__ import annotations

import json
import logging
import time

from django.conf import settings
from django.db import connection
from django.db.models import Count, Q
from django.http import Http404, StreamingHttpResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import DataSnapshot, EvidenceDocument
from engine import types

from . import errors, samples, serializers, services
from .models import ClaimResult, ReviewRequest, ReviewRun
from .permissions import workspace_of

logger = logging.getLogger("dietcheck.review")
PAGE_SIZE = 20
# 너무 큰 사진 요청을 거절할 때 읽어서 버리는 본문의 상한. 배포 구성의 프록시가 9MB 에서 끊으므로 그보다 조금 크게 둔다.
DISCARD_LIMIT = 10 * 1024 * 1024


class Health(APIView):
    """컨테이너와 로드밸런서가 보는 곳. DB 에 닿고 데이터가 있어야 200 이다."""

    authentication_classes = ()
    permission_classes = ()

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            loaded = DataSnapshot.objects.exists()
        except Exception:
            logger.exception("health check failed")
            return Response({"status": "error", "database": False}, status=503)
        return Response({"status": "ok" if loaded else "no_data", "database": True}, status=200 if loaded else 503)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class Meta(APIView):
    """화면 첫 로딩에 필요한 상태. 모드, 데이터 건수와 기준일, 쓸 수 있는 방식."""

    permission_classes = ()

    def get(self, request):
        snapshot = DataSnapshot.objects.order_by("-id").first()
        regulations = EvidenceDocument.objects.filter(kind=EvidenceDocument.Kind.REGULATION, is_current=True)
        return Response(
            {
                "demo": settings.DEMO_MODE,
                "llm": {
                    "provider": settings.LLM_PROVIDER,
                    "model": "" if settings.LLM_PROVIDER == "sample" else settings.GEMINI_MODEL,
                    "sample": settings.LLM_PROVIDER == "sample",
                },
                "methods": [{"id": m, "label": ReviewRun.Method(m).label} for m in types.METHODS],
                "default_method": settings.DEFAULT_METHOD,
                "user": request.user.get_username() if request.user.is_authenticated else None,
                "data": snapshot
                and {
                    "row_count": snapshot.row_count,
                    "is_sample": snapshot.is_sample,
                    "data_date": snapshot.data_date,
                    "collected_at": snapshot.collected_at,
                    "source_name": snapshot.source_name,
                    "dataset_page": snapshot.dataset_page,
                    "license": snapshot.license,
                },
                "regulations": [
                    {"title": d.title, "source_name": d.source_name, "source_url": d.source_url, "as_of": d.as_of}
                    for d in regulations
                ],
            }
        )


class Samples(APIView):
    def get(self, request):
        return Response({"samples": samples.load()})


class Identify(APIView):
    throttle_scope = "identify"

    def post(self, request):
        data = _valid(serializers.IdentifyInput, request)
        result = services.identify_product(data["query"], data["company"])
        return Response(serializers.identification(result, services.CANDIDATE_LIMIT))


class Photos(APIView):
    """광고 사진에서 문구와 제품명을 읽는다. 사진은 읽기만 하고 저장하지 않는다."""

    parser_classes = [MultiPartParser]
    throttle_scope = "photo"

    def initial(self, request, *args, **kwargs):
        # 풀기 전에 거른다. 풀고 나서 재면 큰 파일이 이미 디스크에 쓰인 뒤다.
        length = int(request.META.get("CONTENT_LENGTH") or 0)
        if length > serializers.MAX_PHOTO_BYTES + 64 * 1024:
            # 거절하는 본문도 조금씩 읽어서 버린다. 남겨 둔 채 답하면 gunicorn 이 연결을 끊고,
            # 아직 본문을 보내던 앞의 프록시가 이 답 대신 502 를 낸다.
            if length <= DISCARD_LIMIT:
                while request._request.read(64 * 1024):
                    pass
            raise ValidationError({"photo": [serializers.PHOTO_TOO_LARGE]})
        super().initial(request, *args, **kwargs)

    def post(self, request):
        photo = _valid(serializers.PhotoInput, request)["photo"]
        started = time.perf_counter()
        read = services.read_photo(photo.read())
        return Response({**serializers.photo(read), "latency_ms": round((time.perf_counter() - started) * 1000)})


class Reviews(APIView):
    def get(self, request):
        page = max(1, int(p)) if (p := request.query_params.get("page", "1")).isdigit() else 1
        found = ReviewRequest.objects.filter(workspace=workspace_of(request)).select_related("product")
        total = found.count()
        rows = list(found[(page - 1) * PAGE_SIZE : page * PAGE_SIZE])
        latest = _latest_runs(rows)
        return Response(
            {
                "total": total,
                "page": page,
                "page_size": PAGE_SIZE,
                "reviews": [{**serializers.review_summary(r), "latest": latest.get(r.pk)} for r in rows],
            }
        )

    def post(self, request):
        data = _valid(serializers.ReviewInput, request)
        review, created = services.create_review(
            workspace=workspace_of(request),
            owner=request.user if request.user.is_authenticated else None,
            key=data["idempotency_key"],
            product_query=data["product_query"],
            company=data["company"],
            ad_text=data["ad_text"],
        )
        return Response(detail(review), status=201 if created else 200)


class ReviewDetail(APIView):
    def get(self, request, review_id):
        return Response(detail(_mine(request, review_id)))


class ConfirmProduct(APIView):
    def post(self, request, review_id):
        data = _valid(serializers.ConfirmInput, request)
        review = services.confirm_product(_mine(request, review_id), data["report_no"])
        return Response(detail(review))


class Runs(APIView):
    """검토를 돌린다. 단계가 끝날 때마다 한 줄씩 보내고 마지막 줄이 결과나 오류다."""

    throttle_scope = "review-run"

    def post(self, request, review_id):
        review = _mine(request, review_id)
        method = _valid(serializers.RunInput, request)["method"]
        if services.finished_run(review, method):
            return _stream(iter([{"review": detail(review)}]))
        return _stream(self._events(review, services.start_run(review, method)))

    def _events(self, review: ReviewRequest, run: ReviewRun):
        yield {"run": {"id": run.pk, "method": run.method}}
        for step in services.execute(run):
            yield {
                "step": {
                    "role": step.role,
                    "attempt": step.attempt,
                    "status": step.status,
                    "failure_reason": step.failure_reason,
                    "latency_ms": step.latency_ms,
                }
            }
        run.refresh_from_db()
        review.refresh_from_db()
        if run.status == ReviewRun.Status.DONE:
            yield {"review": detail(review)}
        else:
            yield {
                **errors.body(run.error_code, FAILURES.get(run.error_code, FAILURES["INTERNAL"])),
                "review": detail(review),
            }


FAILURES = {
    "LLM_TIMEOUT": "모델이 제한 시간 안에 답하지 않았습니다. 다시 시도해 주세요.",
    "LLM_RATE_LIMITED": "모델 호출 한도를 넘었습니다. 잠시 뒤 다시 시도해 주세요.",
    "LLM_REJECTED": "모델이 요청을 받지 않았습니다. 관리자에게 설정 확인을 요청해 주세요.",
    "LLM_UNAVAILABLE": "모델에 연결하지 못했습니다. 다시 시도해 주세요.",
    "LLM_BAD_OUTPUT": "모델 답을 읽지 못했습니다. 다시 시도해 주세요.",
    "INTERRUPTED": "검토가 중간에 멈췄습니다. 다시 시도해 주세요.",
    "INTERNAL": "검토를 끝내지 못했습니다. 다시 시도해 주세요.",
}


class Decisions(APIView):
    def post(self, request, claim_id):
        claim = (
            ClaimResult.objects.filter(pk=claim_id, run__review__workspace=workspace_of(request))
            .select_related("run__review")
            .first()
        )
        if claim is None:
            raise Http404
        data = _valid(serializers.DecisionInput, request)
        decision, created = services.record_decision(
            claim,
            reviewer=request.user if request.user.is_authenticated else None,
            key=data["idempotency_key"],
            verdict=data["verdict"],
            suggestion=data["suggestion"],
            note=data["note"],
        )
        return Response(serializers.DecisionOut(decision).data, status=201 if created else 200)


def detail(review: ReviewRequest) -> dict:
    body = serializers.review_summary(review)
    if review.status == ReviewRequest.Status.NEEDS_PRODUCT:
        return {
            **body,
            "candidates": [serializers.candidate(c) for c in services.candidates_for(review)],
            "held_claims": serializers.held_claims(review),
            "runs": [],
        }
    runs = review.runs.prefetch_related("steps", "claims__citations__passage__document", "claims__decisions__reviewer")
    return {**body, "candidates": [], "held_claims": [], "runs": serializers.RunOut(runs, many=True).data}


def _latest_runs(reviews: list[ReviewRequest]) -> dict:
    """목록에 보일 마지막 완료 실행의 판정 개수. 사람이 고친 판정은 세지 않고 따로 적는다."""
    runs = (
        ReviewRun.objects.filter(review__in=reviews, status=ReviewRun.Status.DONE)
        .annotate(
            aligned=Count("claims", filter=Q(claims__verdict="ALIGNED"), distinct=True),
            overreach=Count("claims", filter=Q(claims__verdict="OVERREACH"), distinct=True),
            held=Count("claims", filter=Q(claims__verdict="HOLD"), distinct=True),
            decided=Count("claims__decisions__claim", distinct=True),
        )
        .order_by("id")
    )
    return {
        run.review_id: {
            "method_label": run.get_method_display(),
            "provider": run.provider,
            "aligned": run.aligned,
            "overreach": run.overreach,
            "held": run.held,
            "decided": run.decided,
        }
        for run in runs
    }


def _mine(request, review_id) -> ReviewRequest:
    """내 작업공간의 검수만. 남의 검수는 있는지도 알려 주지 않는다."""
    review = (
        ReviewRequest.objects.filter(pk=review_id, workspace=workspace_of(request)).select_related("product").first()
    )
    if review is None:
        raise Http404
    return review


def _valid(serializer_class, request) -> dict:
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _stream(events) -> StreamingHttpResponse:
    response = StreamingHttpResponse(
        (json.dumps(e, ensure_ascii=False, default=str) + "\n" for e in events),
        content_type="application/x-ndjson; charset=utf-8",
    )
    # 프록시가 줄을 모아 두거나 압축하지 않게 한다.
    response["Cache-Control"] = "no-store, no-transform"
    response["X-Accel-Buffering"] = "no"
    return response
