"""POST /room-analyses use case: store the request, then build the understanding."""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.analyses.domain import vision as vision_domain
from apps.analyses.domain.understanding import build_understanding
from apps.analyses.models import AnalysisPhoto, AnalysisStatus, RoomAnalysis
from apps.analyses.services import vision
from apps.uploads.selectors import owned_unexpired_photos

logger = logging.getLogger(__name__)

PHOTOS_UNAVAILABLE = "One or more photos are unknown or expired. Upload them again."
_CONFIGURED = object()


def create_analysis(
    owner_digest: str,
    request: dict,
    *,
    provider: object = _CONFIGURED,  # a VisionProvider, or None to skip vision
    image_loader=vision.load_images,
) -> dict:
    """``request`` is the validated RoomRequest snapshot. Returns the Understanding body.

    ``provider`` defaults to the configured vision provider (None when AI is off).
    """
    if provider is _CONFIGURED:
        provider = vision.configured_provider()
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

    # Outside the transaction: the provider call may take seconds. Ownership and
    # upload validation of every photo were checked above.
    try:
        outcome = vision.analyse_photos(
            owner_digest, request, photos, provider=provider, image_loader=image_loader
        )
        draft = build_understanding(
            request,
            photo_count=len(photos),
            vision_report=outcome.report,
            vision_status=outcome.status,
        )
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
    analysis.understanding_mode = "vision" if outcome.status in vision_domain.VISUAL else "rules"
    analysis.vision_status = outcome.status
    analysis.vision_key = outcome.key
    analysis.vision_report = outcome.report
    analysis.status = AnalysisStatus.WAITING_CONFIRMATION
    analysis.save(
        update_fields=[
            "understanding",
            "question_bindings",
            "understanding_mode",
            "vision_status",
            "vision_key",
            "vision_report",
            "status",
            "updated_at",
        ]
    )
    logger.info(
        "Created analysis with %d question(s); vision %s.", len(draft.questions), outcome.status
    )
    return understanding
