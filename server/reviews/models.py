from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from catalog.models import EvidencePassage, Product


class Verdict(models.TextChoices):
    ALIGNED = "ALIGNED", "인정 범위 안"
    OVERREACH = "OVERREACH", "인정 범위보다 넓음"
    HOLD = "HOLD", "보류"


class HoldReason(models.TextChoices):
    NO_EVIDENCE = "NO_EVIDENCE", "신고 자료로 답할 수 없음"
    NOT_FUNCTIONAL = "NOT_FUNCTIONAL", "기능성 문구가 아님"
    CITATION_UNVERIFIED = "CITATION_UNVERIFIED", "인용을 원문에서 확인하지 못함"
    CHECK_FAILED = "CHECK_FAILED", "모델 판정이 코드 검사와 어긋남"


class ReviewRequest(models.Model):
    """검수 요청. 광고 원문과 어느 제품인지를 갖는다."""

    class Status(models.TextChoices):
        NEEDS_PRODUCT = "NEEDS_PRODUCT", "제품 확인 필요"
        READY = "READY", "검토 전"
        RUNNING = "RUNNING", "검토 중"
        DONE = "DONE", "검토 완료"
        FAILED = "FAILED", "검토 실패"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # 로그인했으면 `user:<id>`, 데모면 `demo:<세션 임의값>`. 남의 이력이 보이지 않게 나눈다.
    workspace = models.CharField("작업공간", max_length=60, db_index=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="작성자", null=True, blank=True, on_delete=models.SET_NULL
    )
    # 화면이 저장마다 만드는 값. 같은 값으로 다시 보내면 새로 만들지 않고 처음 것을 돌려준다.
    idempotency_key = models.CharField("중복 방지 키", max_length=64)
    product_query = models.CharField("입력한 제품명", max_length=120)
    company_hint = models.CharField("입력한 제조사", max_length=120, blank=True)
    ad_text = models.TextField("광고 원문")
    product = models.ForeignKey(
        Product, verbose_name="확정된 제품", null=True, blank=True, on_delete=models.PROTECT, related_name="reviews"
    )
    match_status = models.CharField("식별 상태", max_length=24)
    match_evidence = models.CharField("확정 근거", max_length=24, blank=True)
    status = models.CharField("상태", max_length=16, choices=Status.choices)
    created_at = models.DateTimeField("만든 시각", auto_now_add=True)
    updated_at = models.DateTimeField("고친 시각", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "idempotency_key"], name="review_once_per_key"),
            models.CheckConstraint(
                condition=models.Q(product__isnull=False) | models.Q(status="NEEDS_PRODUCT"),
                name="review_waits_until_product_is_confirmed",
            ),
        ]
        verbose_name = verbose_name_plural = "검수 요청"

    def __str__(self) -> str:
        return f"{self.product_query} ({self.created_at:%Y-%m-%d})"


class ReviewRun(models.Model):
    """검토 한 번. 같은 요청을 다른 방식으로 다시 돌리면 실행이 하나 더 생긴다."""

    class Method(models.TextChoices):
        RULES = "rules", "규칙"
        SINGLE = "single", "단일 LLM"
        MULTI = "multi", "Multi-Agent"

    class Status(models.TextChoices):
        RUNNING = "RUNNING", "실행 중"
        DONE = "DONE", "완료"
        FAILED = "FAILED", "실패"

    review = models.ForeignKey(ReviewRequest, verbose_name="검수 요청", on_delete=models.CASCADE, related_name="runs")
    method = models.CharField("방식", max_length=8, choices=Method.choices)
    provider = models.CharField("제공자", max_length=20)
    model = models.CharField("모델", max_length=60, blank=True)
    prompt_version = models.CharField("프롬프트 판", max_length=20, blank=True)
    status = models.CharField("상태", max_length=8, choices=Status.choices, default=Status.RUNNING)
    error_code = models.CharField("오류 코드", max_length=30, blank=True)
    started_at = models.DateTimeField("시작", auto_now_add=True)
    latency_ms = models.PositiveIntegerField("걸린 시간(ms)", default=0)
    input_tokens = models.PositiveIntegerField("입력 토큰", default=0)
    output_tokens = models.PositiveIntegerField("출력 토큰", default=0)

    class Meta:
        ordering = ["-started_at", "-id"]
        verbose_name = verbose_name_plural = "검토 실행"

    def __str__(self) -> str:
        return f"{self.get_method_display()} {self.get_status_display()}"


class AgentStep(models.Model):
    """실행 안의 한 단계. 무엇을 받아 무엇을 냈고 왜 실패했는지 남긴다."""

    run = models.ForeignKey(ReviewRun, verbose_name="실행", on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveSmallIntegerField("순서")
    role = models.CharField("역할", max_length=12)
    attempt = models.PositiveSmallIntegerField("시도", default=1)
    status = models.CharField("결과", max_length=8)
    input = models.JSONField("입력", default=dict)
    output = models.JSONField("출력", default=dict)
    failure_reason = models.CharField("실패 사유", max_length=300, blank=True)
    latency_ms = models.PositiveIntegerField("걸린 시간(ms)", default=0)
    input_tokens = models.PositiveIntegerField("입력 토큰", default=0)
    output_tokens = models.PositiveIntegerField("출력 토큰", default=0)

    class Meta:
        ordering = ["run_id", "order"]
        constraints = [models.UniqueConstraint(fields=["run", "order"], name="step_order_once_per_run")]
        verbose_name = verbose_name_plural = "에이전트 단계"

    def __str__(self) -> str:
        return f"{self.order}. {self.role} {self.status}"


class ClaimResult(models.Model):
    """광고 문구 하나의 검토 결과. start 와 end 는 광고 원문의 글자 위치다."""

    run = models.ForeignKey(ReviewRun, verbose_name="실행", on_delete=models.CASCADE, related_name="claims")
    order = models.PositiveSmallIntegerField("순서")
    text = models.CharField("문구", max_length=400)
    start = models.PositiveIntegerField("시작 위치")
    end = models.PositiveIntegerField("끝 위치")
    phrase = models.CharField("걸린 구절", max_length=400, blank=True)
    verdict = models.CharField("판정", max_length=10, choices=Verdict.choices)
    issues = models.JSONField("벗어난 방향", default=list)
    hold_reason = models.CharField("보류 사유", max_length=24, choices=HoldReason.choices, blank=True)
    expression_type = models.CharField("표현 유형", max_length=24, blank=True)
    rationale = models.TextField("판정 이유", blank=True)
    suggestion = models.TextField("수정 제안", blank=True)

    class Meta:
        ordering = ["run_id", "order"]
        constraints = [
            models.UniqueConstraint(fields=["run", "order"], name="claim_order_once_per_run"),
            models.CheckConstraint(
                condition=models.Q(verdict="HOLD") ^ models.Q(hold_reason=""), name="hold_has_reason"
            ),
        ]
        verbose_name = verbose_name_plural = "문구별 결과"

    def __str__(self) -> str:
        return f"{self.text[:40]} / {self.get_verdict_display()}"


class Citation(models.Model):
    """판정에 쓴 근거. 원문에 그대로 있는 구절만 저장한다."""

    claim = models.ForeignKey(ClaimResult, verbose_name="문구", on_delete=models.CASCADE, related_name="citations")
    passage = models.ForeignKey(
        EvidencePassage, verbose_name="근거 문단", on_delete=models.PROTECT, related_name="citations"
    )
    quote = models.TextField("인용")
    start = models.PositiveIntegerField("문단 안 시작 위치")
    end = models.PositiveIntegerField("문단 안 끝 위치")

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["claim", "passage", "start"], name="citation_once_per_place")]
        verbose_name = verbose_name_plural = "인용"

    def __str__(self) -> str:
        return self.quote[:60]


class HumanDecision(models.Model):
    """사람이 확정하거나 고친 판정. 고치지 않고 쌓기만 한다. 마지막 것이 지금 판정이다."""

    claim = models.ForeignKey(ClaimResult, verbose_name="문구", on_delete=models.CASCADE, related_name="decisions")
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="검토자", null=True, blank=True, on_delete=models.SET_NULL
    )
    idempotency_key = models.CharField("중복 방지 키", max_length=64)
    verdict = models.CharField("판정", max_length=10, choices=Verdict.choices)
    suggestion = models.TextField("고친 문구", blank=True)
    note = models.CharField("메모", max_length=500, blank=True)
    created_at = models.DateTimeField("시각", auto_now_add=True)

    class Meta:
        ordering = ["claim_id", "id"]
        constraints = [models.UniqueConstraint(fields=["claim", "idempotency_key"], name="decision_once_per_key")]
        verbose_name = verbose_name_plural = "사람 검토 기록"

    def __str__(self) -> str:
        return f"{self.get_verdict_display()} ({self.created_at:%Y-%m-%d %H:%M})"
