"""`data/` 의 제품 파일과 광고 기준을 DB 에 넣는다. 여러 번 돌려도 결과가 같다."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog import c003
from catalog.models import DataSnapshot, EvidenceDocument, EvidencePassage, Product
from catalog.services import content_hash, current_document
from engine.text import normalize_name

# 이보다 작은 데이터는 근거 문단을 미리 만들어 둔다. 전체 데이터는 처음 검수할 때 만든다.
EAGER_LIMIT = 5000
FIELDS = {
    "name": "PRDLST_NM",
    "company": "BSSH_NM",
    "primary_function": "PRIMARY_FNCLTY",
    "intake": "NTK_MTHD",
    "standard": "STDR_STND",
    "raw_materials": "RAWMTRL_NM",
    "caution": "IFTKN_ATNT_MATR_CN",
}


class Command(BaseCommand):
    help = "제품 신고 데이터와 광고 기준을 적재한다."

    def add_arguments(self, parser):
        parser.add_argument("--dir", type=Path, default=settings.CATALOG_DIR, help="c003-*.json 이 있는 폴더")

    def handle(self, *args, **options):
        directory: Path = options["dir"]
        if not (directory / "c003-meta.json").exists():
            raise CommandError(f"{directory} 에 c003-meta.json 이 없다.")
        with transaction.atomic():
            snapshot, created = self._load_products(directory)
            passages = self._load_regulations(settings.DATA_ROOT / "regulation" / "food-ad-standards.json")
        self.stdout.write(
            self.style.SUCCESS(f"{snapshot}{'' if created else ' (이미 적재됨)'}, 광고 기준 {passages}문단")
        )
        if created and snapshot.row_count <= EAGER_LIMIT:
            for product in Product.objects.filter(snapshot=snapshot).iterator():
                current_document(product)
            self.stdout.write(f"근거 문단 {EvidencePassage.objects.count():,}개")

    def _load_products(self, directory: Path) -> tuple[DataSnapshot, bool]:
        meta = c003.read_meta(directory)
        digest = meta["artifacts"]["c003-details.json.gz"]["sha256"]
        latest = DataSnapshot.objects.order_by("-id").first()
        if latest and latest.content_hash == digest:
            return latest, False
        snapshot = DataSnapshot.objects.create(
            service_id=meta["serviceId"],
            source_name=meta["source"],
            dataset_page=meta["datasetPage"],
            license=meta["license"],
            data_date=date.fromisoformat(meta["dataDate"]) if meta["dataDate"] else None,
            collected_at=datetime.fromisoformat(meta["collectedAt"]),
            row_count=meta["rowCount"],
            official_total=meta["officialTotalCount"],
            is_sample="sampleOf" in meta,
            content_hash=digest,
        )
        rows = []
        for row in c003.read_details(directory):
            values = {field: row[source] for field, source in FIELDS.items()}
            reported = c003.format_date(row["PRMS_DT"])
            rows.append(
                Product(
                    report_no=row["PRDLST_REPORT_NO"],
                    name_norm=normalize_name(values["name"]),
                    reported_on=date.fromisoformat(reported) if reported else None,
                    content_hash=content_hash(*values.values()),
                    snapshot=snapshot,
                    **values,
                )
            )
        Product.objects.bulk_create(
            rows,
            batch_size=1000,
            update_conflicts=True,
            unique_fields=["report_no"],
            update_fields=[*FIELDS, "name_norm", "reported_on", "content_hash", "snapshot"],
        )
        return snapshot, True

    def _load_regulations(self, path: Path) -> int:
        total = 0
        for doc in json.loads(path.read_text(encoding="utf-8"))["documents"]:
            digest = content_hash(*(p["text"] for p in doc["passages"]))
            document, created = EvidenceDocument.objects.get_or_create(
                kind=EvidenceDocument.Kind.REGULATION,
                product=None,
                title=doc["title"],
                content_hash=digest,
                defaults={
                    "source_name": doc["source_name"],
                    "source_url": doc["source_url"],
                    "as_of": date.fromisoformat(doc["as_of"]),
                },
            )
            if created:
                EvidenceDocument.objects.filter(kind=EvidenceDocument.Kind.REGULATION, title=doc["title"]).exclude(
                    pk=document.pk
                ).update(is_current=False)
                EvidencePassage.objects.bulk_create(
                    EvidencePassage(
                        document=document,
                        order=order,
                        section=EvidencePassage.Section.REGULATION,
                        heading=p["heading"],
                        text=p["text"],
                    )
                    for order, p in enumerate(doc["passages"])
                )
            total += document.passages.count()
        return total
