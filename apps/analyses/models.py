"""Room analysis sessions, their ordered photos and the one saved result.

Nested request data is kept as validated JSON snapshots (immutable once
written); only the keys that are filtered on are relational columns.
"""

import uuid

from django.db import models
from django.db.models import Q


class AnalysisStatus(models.TextChoices):
    ANALYZING = "analyzing", "Analyzing"
    WAITING_CONFIRMATION = "waiting_confirmation", "Waiting for confirmation"
    GENERATING = "generating", "Generating result"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class RoomAnalysis(models.Model):
    """Lifecycle: analyzing -> waiting_confirmation -> generating -> completed (or failed)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_digest = models.CharField("owner digest", max_length=64, editable=False)
    status = models.CharField(
        "status", max_length=24, choices=AnalysisStatus.choices, default=AnalysisStatus.ANALYZING
    )
    understanding_mode = models.CharField(
        "understanding mode",
        max_length=20,
        default="rules",
        help_text="Source of the understanding: 'rules' means no visual analysis ran.",
    )
    vision_status = models.CharField(
        "vision status",
        max_length=24,
        blank=True,
        help_text="Outcome of the optional visual analysis (for example ok, no_consent, timeout).",
    )
    vision_key = models.CharField(
        "vision request key",
        max_length=64,
        blank=True,
        editable=False,
        help_text="Hash of the exact provider input; reused within the same guest only.",
    )
    vision_report = models.JSONField(
        "validated vision report",
        null=True,
        blank=True,
        help_text="Validated, server-normalized observations. Never the raw provider payload.",
    )
    request_snapshot = models.JSONField("validated request")
    understanding = models.JSONField("understanding", null=True, blank=True)
    question_bindings = models.JSONField(
        "question bindings",
        default=dict,
        blank=True,
        help_text="Server-side meaning of each issued question ID and its allowed answers.",
    )
    confirmation = models.JSONField("normalized confirmation", null=True, blank=True)
    confirmed_snapshot = models.JSONField("confirmed information", null=True, blank=True)
    confirmation_hash = models.CharField("confirmation hash", max_length=64, blank=True)
    lease_token = models.UUIDField("lease token", null=True, blank=True, editable=False)
    lease_until = models.DateTimeField("lease until", null=True, blank=True)
    failure_code = models.CharField("failure code", max_length=40, blank=True)
    created_at = models.DateTimeField("created at", auto_now_add=True)
    updated_at = models.DateTimeField("updated at", auto_now=True)
    expires_at = models.DateTimeField("expires at")
    photos = models.ManyToManyField(
        "uploads.RoomPhoto", through="AnalysisPhoto", related_name="analyses"
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "room analysis"
        verbose_name_plural = "room analyses"
        indexes = [
            models.Index(fields=["owner_digest", "created_at"], name="analyses_owner_created_idx"),
            models.Index(fields=["status", "lease_until"], name="analyses_status_lease_idx"),
            models.Index(fields=["expires_at"], name="analyses_expires_idx"),
            models.Index(fields=["owner_digest", "vision_key"], name="analyses_owner_vision_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=AnalysisStatus.values), name="analyses_status_valid"
            ),
            models.CheckConstraint(
                condition=~Q(owner_digest=""), name="analyses_owner_digest_not_blank"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.id} ({self.status})"


class AnalysisPhoto(models.Model):
    """Ordered link. Deleting an analysis removes its links; a linked photo is protected."""

    analysis = models.ForeignKey(RoomAnalysis, on_delete=models.CASCADE, related_name="photo_links")
    photo = models.ForeignKey(
        "uploads.RoomPhoto", on_delete=models.PROTECT, related_name="analysis_links"
    )
    ordinal = models.PositiveSmallIntegerField("ordinal")

    class Meta:
        ordering = ["analysis", "ordinal"]
        verbose_name = "analysis photo"
        verbose_name_plural = "analysis photos"
        constraints = [
            models.UniqueConstraint(
                fields=["analysis", "photo"], name="analyses_photo_unique_pair"
            ),
            models.UniqueConstraint(
                fields=["analysis", "ordinal"], name="analyses_photo_unique_ordinal"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.analysis_id} #{self.ordinal}"


class AnalysisResult(models.Model):
    """The immutable RoomResult snapshot returned by confirm. One per analysis."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.OneToOneField(RoomAnalysis, on_delete=models.CASCADE, related_name="result")
    payload = models.JSONField("result")
    engine_version = models.CharField("engine version", max_length=40)
    created_at = models.DateTimeField("created at", auto_now_add=True)

    class Meta:
        verbose_name = "analysis result"
        verbose_name_plural = "analysis results"

    def __str__(self) -> str:
        return f"{self.analysis_id} ({self.engine_version})"
