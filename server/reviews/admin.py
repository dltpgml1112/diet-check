from django.contrib import admin

from catalog.admin import ReadOnlyAdmin

from .models import AgentStep, Citation, ClaimResult, HumanDecision, ReviewRequest, ReviewRun


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class RunInline(ReadOnlyInline):
    model = ReviewRun
    fields = ["method", "provider", "model", "status", "error_code", "latency_ms", "started_at"]


class ClaimInline(ReadOnlyInline):
    model = ClaimResult
    fields = ["order", "text", "verdict", "issues", "hold_reason"]


class StepInline(ReadOnlyInline):
    model = AgentStep
    fields = ["order", "role", "attempt", "status", "input", "output", "failure_reason", "latency_ms"]


class CitationInline(ReadOnlyInline):
    model = Citation
    fields = ["passage", "quote"]


class DecisionInline(ReadOnlyInline):
    model = HumanDecision
    fields = ["verdict", "suggestion", "note", "reviewer", "created_at"]


@admin.register(ReviewRequest)
class ReviewRequestAdmin(ReadOnlyAdmin):
    list_display = ["product_query", "product", "status", "match_status", "owner", "created_at"]
    list_filter = ["status", "match_status"]
    search_fields = ["product_query", "product__name"]
    date_hierarchy = "created_at"
    inlines = [RunInline]


@admin.register(ReviewRun)
class ReviewRunAdmin(ReadOnlyAdmin):
    list_display = ["review", "method", "provider", "status", "latency_ms", "started_at"]
    list_filter = ["method", "provider", "status"]
    inlines = [ClaimInline, StepInline]


@admin.register(ClaimResult)
class ClaimResultAdmin(ReadOnlyAdmin):
    list_display = ["text", "verdict", "hold_reason", "last_decision", "run"]
    list_filter = ["verdict", "hold_reason", "run__method"]
    search_fields = ["text"]
    inlines = [CitationInline, DecisionInline]

    @admin.display(description="사람 판정")
    def last_decision(self, claim: ClaimResult) -> str:
        decision = claim.decisions.last()
        return decision.get_verdict_display() if decision else ""
