"""POST /room-analyses use case: store the request, then build the understanding."""

import logging
from collections.abc import Callable
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.analyses.domain.understanding import build_understanding
from apps.analyses.models import AnalysisPhoto, AnalysisStatus, RoomAnalysis
from apps.uploads.models import RoomPhoto
from apps.uploads.selectors import owned_unexpired_photos

logger = logging.getLogger(__name__)

PHOTOS_UNAVAILABLE = "One or more photos are unknown or expired. Upload them again."

# A vision provider returns detected items for the photos, or None when no
# visual analysis ran. Rules mode (the only mode in this phase) never looks at
# the photos. A real provider plugs in here without changing the API contract.
VisionProvider = Callable[[list[RoomPhoto], dict], list[dict] | None]


def rules_mode(photos: list[RoomPhoto], request: dict) -> None:
    return None


def create_analysis(
    owner_digest: str, request: dict, *, vision: VisionProvider = rules_mode
) -> dict:
    """``request`` is the validated RoomRequest snapshot. Returns the Understanding body."""
    photo_ids = request["photoIds"]
    owned = {str(photo.id): photo for photo in owned_unexpired_photos(owner_digest, photo_ids)}
    if len(owned) != len(photo_ids):
        # Missing, expired and foreign photos share one message.
        raise ValidationError({"photoIds": [PHOTOS_UNAVAILABLE]})
    photos = [owned[photo_id] for photo_id in photo_ids]

    with transaction.atomic():
        analysis = RoomAnalysis.objects.create(
            owner_digest=owner_digest,
            status=AnalysisStatus.ANALYZING,
            request_snapshot=request,
            expires_at=timezone.now() + timedelta(hours=settings.ANALYSIS_TTL_HOURS),
        )
        AnalysisPhoto.objects.bulk_create(
            AnalysisPhoto(analysis=analysis, photo=photo, ordinal=index)
            for index, photo in enumerate(photos)
        )

    # Outside the transaction: a future provider call may be slow.
    try:
        detected = vision(photos, request)
        draft = build_understanding(request, photo_count=len(photos), detected_items=detected)
    except Exception:
        RoomAnalysis.objects.filter(pk=analysis.pk).update(
            status=AnalysisStatus.FAILED,
            failure_code="understanding_error",
            updated_at=timezone.now(),
        )
        logger.exception("Understanding failed for an analysis.")
        raise

    understanding = {"analysisId": str(analysis.id), **draft.body()}
    analysis.understanding = understanding
    analysis.question_bindings = draft.bindings
    analysis.understanding_mode = "rules" if detected is None else "vision"
    analysis.status = AnalysisStatus.WAITING_CONFIRMATION
    analysis.save(
        update_fields=[
            "understanding",
            "question_bindings",
            "understanding_mode",
            "status",
            "updated_at",
        ]
    )
    logger.info("Created analysis with %d question(s).", len(draft.questions))
    return understanding
