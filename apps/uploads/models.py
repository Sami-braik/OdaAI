"""Metadata of private room photos. The image bytes live in PRIVATE_MEDIA_ROOT."""

import uuid

from django.db import models
from django.db.models import Q


class MediaType(models.TextChoices):
    JPEG = "image/jpeg", "JPEG"
    PNG = "image/png", "PNG"
    WEBP = "image/webp", "WebP"


class RoomPhoto(models.Model):
    """One uploaded photo, owned by an anonymous guest until it expires.

    ``storage_key`` is a random relative path inside the private storage. It is
    never exposed through the API and has no public URL.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_digest = models.CharField("owner digest", max_length=64, editable=False)
    storage_key = models.CharField("storage key", max_length=200, unique=True, editable=False)
    media_type = models.CharField("media type", max_length=20, choices=MediaType.choices)
    byte_length = models.PositiveIntegerField("size (bytes)")
    width_px = models.PositiveIntegerField("width (px)")
    height_px = models.PositiveIntegerField("height (px)")
    created_at = models.DateTimeField("created at", auto_now_add=True)
    expires_at = models.DateTimeField("expires at")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "room photo"
        verbose_name_plural = "room photos"
        indexes = [
            models.Index(fields=["owner_digest", "expires_at"], name="uploads_photo_owner_exp_idx"),
            models.Index(fields=["expires_at"], name="uploads_photo_expires_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(media_type__in=MediaType.values), name="uploads_photo_media_type_valid"
            ),
            models.CheckConstraint(
                condition=Q(byte_length__gt=0) & Q(width_px__gt=0) & Q(height_px__gt=0),
                name="uploads_photo_sizes_positive",
            ),
            models.CheckConstraint(
                condition=~Q(owner_digest="") & ~Q(storage_key=""),
                name="uploads_photo_keys_not_blank",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.id} ({self.media_type})"
