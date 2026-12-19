"""Read-only overview of analyses for operators. Guest identities are not shown."""

from django.contrib import admin

from apps.analyses.models import RoomAnalysis


@admin.register(RoomAnalysis)
class RoomAnalysisAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "status",
        "understanding_mode",
        "vision_status",
        "created_at",
        "expires_at",
    ]
    list_filter = ["status", "understanding_mode", "vision_status"]
    ordering = ["-created_at"]
    exclude = ["owner_digest", "lease_token"]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
