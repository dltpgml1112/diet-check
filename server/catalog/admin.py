from django.contrib import admin

from .models import DataSnapshot, EvidenceDocument, EvidencePassage, Product


class ReadOnlyAdmin(admin.ModelAdmin):
    """공식 자료는 관리 화면에서 고치지 않는다. 적재 명령으로만 바뀐다."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DataSnapshot)
class DataSnapshotAdmin(ReadOnlyAdmin):
    list_display = ["service_id", "data_date", "row_count", "official_total", "is_sample", "loaded_at"]


@admin.register(Product)
class ProductAdmin(ReadOnlyAdmin):
    list_display = ["name", "company", "report_no", "reported_on"]
    search_fields = ["name", "company", "report_no"]
    show_full_result_count = False


class PassageInline(admin.TabularInline):
    model = EvidencePassage
    extra = 0
    can_delete = False
    fields = readonly_fields = ["order", "section", "heading", "text"]


@admin.register(EvidenceDocument)
class EvidenceDocumentAdmin(ReadOnlyAdmin):
    list_display = ["title", "kind", "as_of", "is_current"]
    list_filter = ["kind", "is_current"]
    search_fields = ["title"]
    inlines = [PassageInline]
