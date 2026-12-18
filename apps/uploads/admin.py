"""Read-only metadata view. Images are private and are not shown or linked here."""

from django.contrib import admin

from apps.uploads.models import RoomPhoto


@admin.register(RoomPhoto)
class RoomPhotoAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "media_type",
        "width_px",
        "height_px",
        "byte_length",
        "created_at",
        "expires_at",
    ]
    list_filter = ["media_type"]
    ordering = ["-created_at"]
    exclude = ["owner_digest", "storage_key"]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
