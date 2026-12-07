"""요청 검사와 응답 모양. 화면은 여기 나온 필드만 쓴다."""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from catalog.models import Product
from engine import identify, types
from engine.claims import split_claims
from engine.identify import STATUS_NOTE

from .models import AgentStep, Citation, ClaimResult, HumanDecision, ReviewRequest, ReviewRun, Verdict

KEY = {"min_length": 8, "max_length": 64}


class IdentifyInput(serializers.Serializer):
    query = serializers.CharField(max_length=120, error_messages={"blank": "제품명을 입력해 주세요."})
    company = serializers.CharField(max_length=120, required=False, default="", allow_blank=True)


MAX_PHOTO_BYTES = 8 * 1024 * 1024
PHOTO_TOO_LARGE = "사진은 8MB까지 읽습니다."


class PhotoInput(serializers.Serializer):
    photo = serializers.FileField(error_messages={"required": "사진을 골라 주세요.", "empty": "사진이 비어 있습니다."})

    def validate_photo(self, value):
        if value.size > MAX_PHOTO_BYTES:
            raise serializers.ValidationError(PHOTO_TOO_LARGE)
        return value


class ReviewInput(serializers.Serializer):
    idempotency_key = serializers.CharField(**KEY)
    product_query = serializers.CharField(max_length=120, error_messages={"blank": "제품명을 입력해 주세요."})
    company = serializers.CharField(max_length=120, required=False, default="", allow_blank=True)
    ad_text = serializers.CharField(
        max_length=4000,
        trim_whitespace=False,
        error_messages={"blank": "광고 문구를 입력해 주세요.", "max_length": "광고 문구는 4,000자까지입니다."},
    )


class ConfirmInput(serializers.Serializer):
    report_no = serializers.CharField(max_length=30)


class RunInput(serializers.Serializer):
    method = serializers.ChoiceField(choices=types.METHODS, default=lambda: settings.DEFAULT_METHOD)


class DecisionInput(serializers.Serializer):
    idempotency_key = serializers.CharField(**KEY)
    verdict = serializers.ChoiceField(choices=Verdict.choices)
    suggestion = serializers.CharField(max_length=1000, required=False, default="", allow_blank=True)
    note = serializers.CharField(max_length=500, required=False, default="", allow_blank=True)


class ProductOut(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["report_no", "name", "company", "reported_on", "primary_function", "source_url"]


class CitationOut(serializers.ModelSerializer):
    passage_id = serializers.IntegerField(source="passage.id")
    section = serializers.CharField(source="passage.section")
    section_label = serializers.CharField(source="passage.get_section_display")
    heading = serializers.CharField(source="passage.heading")
    text = serializers.CharField(source="passage.text")
    document_title = serializers.CharField(source="passage.document.title")
    source_name = serializers.CharField(source="passage.document.source_name")
    source_url = serializers.CharField(source="passage.document.source_url")
    as_of = serializers.DateField(source="passage.document.as_of")

    class Meta:
        model = Citation
        fields = [
            "id",
            "passage_id",
            "section",
            "section_label",
            "heading",
            "text",
            "quote",
            "start",
            "end",
            "document_title",
            "source_name",
            "source_url",
            "as_of",
        ]


class DecisionOut(serializers.ModelSerializer):
    reviewer = serializers.SerializerMethodField()

    class Meta:
        model = HumanDecision
        fields = ["id", "verdict", "suggestion", "note", "reviewer", "created_at"]

    def get_reviewer(self, decision: HumanDecision) -> str:
        return decision.reviewer.get_username() if decision.reviewer else "데모 사용자"


class ClaimOut(serializers.ModelSerializer):
    citations = CitationOut(many=True)
    decisions = DecisionOut(many=True)
    hold_label = serializers.CharField(source="get_hold_reason_display")

    class Meta:
        model = ClaimResult
        fields = [
            "id",
            "order",
            "text",
            "start",
            "end",
            "phrase",
            "verdict",
            "issues",
            "hold_reason",
            "hold_label",
            "expression_type",
            "rationale",
            "suggestion",
            "citations",
            "decisions",
        ]


class StepOut(serializers.ModelSerializer):
    class Meta:
        model = AgentStep
        fields = [
            "order",
            "role",
            "attempt",
            "status",
            "input",
            "output",
            "failure_reason",
            "latency_ms",
            "input_tokens",
            "output_tokens",
        ]


class RunOut(serializers.ModelSerializer):
    method_label = serializers.CharField(source="get_method_display")
    claims = ClaimOut(many=True)
    steps = StepOut(many=True)

    class Meta:
        model = ReviewRun
        fields = [
            "id",
            "method",
            "method_label",
            "provider",
            "model",
            "status",
            "error_code",
            "started_at",
            "latency_ms",
            "input_tokens",
            "output_tokens",
            "claims",
            "steps",
        ]


def candidate(item: identify.Candidate) -> dict:
    return {
        "report_no": item.row.report_no,
        "name": item.row.name,
        "company": item.row.company,
        "primary_function": item.row.primary_function,
        "signals": [{"label": s.label, "result": s.result, "detail": s.detail} for s in item.signals],
    }


def identification(result: identify.MatchResult, limit: int) -> dict:
    confirmed = result.status == identify.EXACT
    return {
        "status": result.status,
        "note": STATUS_NOTE[result.status],
        "confirmed": confirmed,
        "evidence": result.evidence,
        "candidates": [candidate(c) for c in result.candidates[: 1 if confirmed else limit]],
    }


def review_summary(review: ReviewRequest) -> dict:
    return {
        "id": str(review.pk),
        "status": review.status,
        "status_label": review.get_status_display(),
        "product_query": review.product_query,
        "company": review.company_hint,
        "ad_text": review.ad_text,
        "match_status": review.match_status,
        "match_note": STATUS_NOTE.get(review.match_status, ""),
        "match_evidence": review.match_evidence,
        "product": ProductOut(review.product).data if review.product else None,
        "created_at": review.created_at.isoformat(),
        "updated_at": review.updated_at.isoformat(),
    }


def held_claims(review: ReviewRequest) -> list[dict]:
    """제품이 확정되지 않았을 때 보일 문구 목록. 어떤 판정도 붙지 않는다."""
    return [
        {
            "order": c.id,
            "text": c.text,
            "start": c.start,
            "end": c.end,
            "verdict": types.HOLD,
            "hold_reason": types.HOLD_PRODUCT,
            "hold_label": "제품이 확정되지 않음",
        }
        for c in split_claims(review.ad_text)
    ]


def photo(read) -> dict:
    return {
        "product_query": read.product,
        "company": read.company,
        "phrases": [
            {"text": p.text, "picked": p.picked, "lines": [{"text": x.text, "quad": x.quad} for x in p.lines]}
            for p in read.phrases
        ],
    }
