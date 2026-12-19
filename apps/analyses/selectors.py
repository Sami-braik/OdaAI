"""Database reads for room analyses."""

import uuid

from django.utils import timezone

from apps.analyses.domain.vision import CALLED, VISUAL
from apps.analyses.models import AnalysisResult, RoomAnalysis


def get_owned_analysis(owner_digest: str, analysis_id: uuid.UUID) -> RoomAnalysis | None:
    """Unknown, foreign and expired analyses are indistinguishable (all None)."""
    return RoomAnalysis.objects.filter(
        id=analysis_id, owner_digest=owner_digest, expires_at__gt=timezone.now()
    ).first()


def get_result_payload(analysis_id: uuid.UUID) -> dict | None:
    return (
        AnalysisResult.objects.filter(analysis_id=analysis_id)
        .values_list("payload", flat=True)
        .first()
    )


def reusable_vision_report(owner_digest: str, key: str, *, since) -> dict | None:
    """A validated report for the identical provider input, same guest only."""
    return (
        RoomAnalysis.objects.filter(
            owner_digest=owner_digest,
            vision_key=key,
            vision_status__in=VISUAL,
            vision_report__isnull=False,
            created_at__gte=since,
        )
        .order_by("-created_at")
        .values_list("vision_report", flat=True)
        .first()
    )


def count_vision_calls(*, since, owner_digest: str | None = None) -> int:
    """Analyses whose creation reached the provider (successful or not)."""
    analyses = RoomAnalysis.objects.filter(vision_status__in=CALLED, created_at__gte=since)
    if owner_digest is not None:
        analyses = analyses.filter(owner_digest=owner_digest)
    return analyses.count()
