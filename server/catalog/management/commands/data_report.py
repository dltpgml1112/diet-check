"""적재된 데이터의 건수, 중복, 결측, 출처, 기준일을 DB 에서 직접 세어 보여 준다."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count

from catalog.models import DataSnapshot, EvidenceDocument, EvidencePassage, Product

FIELDS = {
    "primary_function": "인정 기능성",
    "intake": "섭취방법",
    "standard": "기준규격",
    "raw_materials": "원재료",
    "caution": "섭취 시 주의사항",
    "company": "제조사",
}


class Command(BaseCommand):
    help = "데이터 실측 보고"

    def handle(self, *args, **options):
        snapshot = DataSnapshot.objects.order_by("-id").first()
        if snapshot is None:
            raise CommandError("적재된 데이터가 없다. 먼저 `manage.py load_catalog` 을 돌린다.")
        products = Product.objects.filter(snapshot=snapshot)
        total = products.count()
        repeated = products.values("name_norm").annotate(n=Count("id")).filter(n__gt=1)
        dates = products.exclude(reported_on=None).order_by("reported_on").values_list("reported_on", flat=True)

        lines = [
            ("출처", snapshot.source_name),
            ("이용허락범위", snapshot.license),
            ("기준일", snapshot.data_date),
            ("수집 시각", f"{snapshot.collected_at:%Y-%m-%d %H:%M} UTC"),
            ("종류", "샘플" if snapshot.is_sample else "전체"),
            (
                "제품",
                f"{total:,}건 (적재 기록 {snapshot.row_count:,}건, API 가 알린 총건수 {snapshot.official_total:,}건)",
            ),
            ("신고번호 중복", f"{total - products.values('report_no').distinct().count():,}건"),
            ("같은 이름을 쓰는 제품", f"{sum(r['n'] for r in repeated):,}건 (이름 {len(repeated):,}개)"),
            ("신고일 범위", f"{dates.first()} ~ {dates.last()}"),
            ("마지막 적재에 없는 제품", f"{Product.objects.exclude(snapshot=snapshot).count():,}건"),
            *((f"결측 {label}", f"{products.filter(**{field: ''}).count():,}건") for field, label in FIELDS.items()),
            ("근거 문서", f"{EvidenceDocument.objects.count():,}개, 문단 {EvidencePassage.objects.count():,}개"),
        ]
        for label, value in lines:
            self.stdout.write(f"{label}: {value}")
