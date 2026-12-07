"""제품 검색 색인과 근거 문단 준비."""

from __future__ import annotations

import hashlib
import threading

from django.db import transaction

from engine.identify import NameIndex
from engine.passages import split_product

from .models import DataSnapshot, EvidenceDocument, EvidencePassage, Product

_lock = threading.Lock()
_index: tuple[int, NameIndex] | None = None


def name_index() -> NameIndex:
    """신고명 색인. 적재가 새로 일어나면 다시 만든다.

    마지막 적재에 있는 제품만 넣는다. 신고가 사라진 제품은 지난 검수 이력에만 남는다.
    """
    global _index
    version = DataSnapshot.objects.order_by("-id").values_list("id", flat=True).first() or 0
    if _index and _index[0] == version:
        return _index[1]
    with _lock:
        if not _index or _index[0] != version:
            rows = (
                Product.objects.filter(snapshot_id=version)
                .order_by("id")
                .only("report_no", "name", "name_norm", "company", "primary_function", "raw_materials")
            )
            _index = (version, NameIndex(rows.iterator(chunk_size=5000)))
        return _index[1]


def content_hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:16]


def current_document(product: Product) -> EvidenceDocument:
    """이 제품의 근거 문서. 없으면 신고 내용을 문단으로 나눠 만든다."""
    found = product.documents.filter(content_hash=product.content_hash).first()
    if found:
        return found
    with transaction.atomic():
        # 같은 제품을 동시에 처음 검수해도 문서가 둘 생기지 않게 제품 행을 잠근다.
        locked = Product.objects.select_for_update().select_related("snapshot").get(pk=product.pk)
        found = locked.documents.filter(content_hash=locked.content_hash).first()
        if found:
            return found
        locked.documents.filter(is_current=True).update(is_current=False)
        document = EvidenceDocument.objects.create(
            kind=EvidenceDocument.Kind.PRODUCT,
            product=locked,
            title=f"{locked.name} 품목제조신고",
            source_name=locked.snapshot.source_name,
            source_url=locked.source_url,
            as_of=locked.snapshot.data_date,
            content_hash=locked.content_hash,
        )
        chunks = split_product(
            primary_function=locked.primary_function,
            intake=locked.intake,
            standard=locked.standard,
            raw_materials=locked.raw_materials,
            caution=locked.caution,
        )
        EvidencePassage.objects.bulk_create(
            EvidencePassage(document=document, order=order, section=c.section, heading=c.heading, text=c.text)
            for order, c in enumerate(chunks)
        )
        return document
