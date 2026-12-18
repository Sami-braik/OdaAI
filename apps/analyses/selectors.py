"""Database reads for room analyses."""

import uuid

from django.utils import timezone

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
