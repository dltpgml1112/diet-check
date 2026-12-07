from __future__ import annotations

from urllib.parse import quote

from django.db import models


class DataSnapshot(models.Model):
    """언제, 어디서 받은 데이터인가. 화면에 적는 건수와 기준일은 여기서 나온다."""

    service_id = models.CharField("서비스", max_length=20)
    source_name = models.CharField("출처", max_length=200)
    dataset_page = models.URLField("데이터셋 안내")
    license = models.CharField("이용허락범위", max_length=100)
    data_date = models.DateField("기준일", null=True)
    collected_at = models.DateTimeField("수집 시각")
    row_count = models.PositiveIntegerField("적재 건수")
    official_total = models.PositiveIntegerField("API 총건수")
    is_sample = models.BooleanField("샘플", default=False)
    content_hash = models.CharField("파일 해시", max_length=64)
    loaded_at = models.DateTimeField("적재 시각", auto_now_add=True)

    class Meta:
        ordering = ["-loaded_at"]
        verbose_name = verbose_name_plural = "데이터 적재 기록"

    def __str__(self) -> str:
        kind = "샘플" if self.is_sample else "전체"
        return f"{self.service_id} {kind} {self.row_count:,}건 ({self.data_date})"


class Product(models.Model):
    """식약처에 신고된 건강기능식품. 신고번호가 제품을 가리키는 유일한 식별자다."""

    report_no = models.CharField("신고번호", max_length=30, unique=True)
    name = models.CharField("제품명", max_length=300)
    name_norm = models.CharField("비교용 이름", max_length=300, db_index=True)
    company = models.CharField("제조사", max_length=200)
    reported_on = models.DateField("신고일", null=True)
    primary_function = models.TextField("인정 기능성", blank=True)
    intake = models.TextField("섭취방법", blank=True)
    standard = models.TextField("기준규격", blank=True)
    raw_materials = models.TextField("원재료", blank=True)
    caution = models.TextField("섭취 시 주의사항", blank=True)
    content_hash = models.CharField("내용 해시", max_length=16)
    snapshot = models.ForeignKey(
        DataSnapshot, verbose_name="적재 기록", on_delete=models.PROTECT, related_name="products"
    )

    class Meta:
        ordering = ["name"]
        verbose_name = verbose_name_plural = "제품"

    def __str__(self) -> str:
        return f"{self.name} ({self.company})"

    @property
    def source_url(self) -> str:
        """이 제품의 식약처 원문 레코드. 공개된 sample 키라서 누구나 열 수 있다."""
        return f"http://openapi.foodsafetykorea.go.kr/api/sample/C003/json/1/1/PRDLST_REPORT_NO={quote(self.report_no)}"


class EvidenceDocument(models.Model):
    """근거 문서. 제품 신고 내용이거나 광고 기준 법령이다.

    신고 내용이 바뀌면 새 문서를 만들고 옛 문서는 남긴다. 지난 검수가 인용한 문단이
    데이터를 새로 받았다고 바뀌면 안 되기 때문이다.
    """

    class Kind(models.TextChoices):
        PRODUCT = "PRODUCT", "제품 신고 자료"
        REGULATION = "REGULATION", "광고 기준"

    kind = models.CharField("종류", max_length=12, choices=Kind.choices)
    product = models.ForeignKey(
        Product, verbose_name="제품", null=True, blank=True, on_delete=models.CASCADE, related_name="documents"
    )
    title = models.CharField("제목", max_length=300)
    source_name = models.CharField("출처", max_length=200)
    source_url = models.URLField("출처 링크", max_length=500)
    as_of = models.DateField("기준일", null=True)
    content_hash = models.CharField("내용 해시", max_length=16)
    is_current = models.BooleanField("현재 판", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product", "content_hash"],
                condition=models.Q(product__isnull=False),
                name="document_once_per_product_version",
            ),
            models.UniqueConstraint(
                fields=["title", "content_hash"],
                condition=models.Q(product__isnull=True),
                name="regulation_once_per_version",
            ),
            models.CheckConstraint(
                condition=models.Q(kind="REGULATION", product__isnull=True)
                | models.Q(kind="PRODUCT", product__isnull=False),
                name="document_kind_matches_product",
            ),
        ]
        verbose_name = verbose_name_plural = "근거 문서"

    def __str__(self) -> str:
        return self.title


class EvidencePassage(models.Model):
    """검색하고 인용하는 단위. 원문에서 그대로 떼어낸 문단이다."""

    class Section(models.TextChoices):
        FUNCTION = "FUNCTION", "인정 기능성"
        INTAKE = "INTAKE", "섭취방법"
        STANDARD = "STANDARD", "기준규격"
        MATERIALS = "MATERIALS", "원재료"
        CAUTION = "CAUTION", "섭취 시 주의사항"
        REGULATION = "REGULATION", "광고 기준"

    document = models.ForeignKey(
        EvidenceDocument, verbose_name="문서", on_delete=models.CASCADE, related_name="passages"
    )
    order = models.PositiveIntegerField("순서")
    section = models.CharField("항목", max_length=12, choices=Section.choices)
    heading = models.CharField("소제목", max_length=200, blank=True)
    text = models.TextField("원문")

    class Meta:
        ordering = ["document_id", "order"]
        constraints = [models.UniqueConstraint(fields=["document", "order"], name="passage_order_once_per_document")]
        verbose_name = verbose_name_plural = "근거 문단"

    def __str__(self) -> str:
        return f"{self.get_section_display()} {self.heading}".strip()
