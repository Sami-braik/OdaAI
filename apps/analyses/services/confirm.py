"""POST /room-analyses/{id}/confirm use case.

State changes use conditional UPDATEs scoped by owner, status and lease token,
so only one request can turn an analysis into a result:

- waiting_confirmation -> generating (claim, new lease token)
- generating -> completed (only the lease holder, together with the result row)

Repeating the same confirmation returns the saved result. A different
confirmation of a completed analysis is a 409. A confirmation in progress is a
409 with Retry-After. An expired lease (crashed worker) can be reclaimed.
"""

import logging
import uuid
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.analyses import selectors
from apps.analyses.domain.confirmation import (
    ConfirmationError,
    apply_answers,
    confirmation_hash,
    normalize_confirmation,
)
from apps.analyses.domain.result import ENGINE_VERSION, build_result
from apps.analyses.models import AnalysisResult, AnalysisStatus, RoomAnalysis
from apps.analyses.services.products import catalog_for
from apps.catalog.models import ODA_SUPPLIER
from apps.common.exceptions import Conflict

logger = logging.getLogger(__name__)

ANALYSIS_NOT_FOUND = "Analysis not found."
LEASE_SECONDS = 30
RETRY_AFTER_SECONDS = 2
DIFFERENT_CONFIRMATION = (
    "This analysis was already confirmed with different answers. Create a new analysis."
)
IN_PROGRESS = "This analysis is being confirmed. Retry shortly."
NOT_CONFIRMABLE = "This analysis cannot be confirmed. Create a new analysis."


def confirm_analysis(owner_digest: str, analysis_id: uuid.UUID, command: dict) -> dict:
    analysis = selectors.get_owned_analysis(owner_digest, analysis_id)
    if analysis is None:
        raise NotFound(ANALYSIS_NOT_FOUND)
    if analysis.status in (AnalysisStatus.ANALYZING, AnalysisStatus.FAILED):
        raise Conflict(NOT_CONFIRMABLE)

    try:
        normalized = normalize_confirmation(
            command,
            detected_items=analysis.understanding["detectedItems"],
            bindings=analysis.question_bindings,
        )
    except ConfirmationError as exc:
        raise ValidationError({exc.field: [exc.message]}) from None
    digest = confirmation_hash(normalized)

    existing = _settled_result(analysis, digest)
    if existing is not None:
        return existing

    now = timezone.now()
    token = uuid.uuid4()
    claimed = (
        RoomAnalysis.objects.filter(id=analysis.id, owner_digest=owner_digest)
        .filter(
            Q(status=AnalysisStatus.WAITING_CONFIRMATION)
            | Q(status=AnalysisStatus.GENERATING, lease_until__lt=now)
        )
        .update(
            status=AnalysisStatus.GENERATING,
            lease_token=token,
            lease_until=now + timedelta(seconds=LEASE_SECONDS),
            confirmation_hash=digest,
            updated_at=now,
        )
    )
    if claimed != 1:
        # Someone else changed the state in between: decide from the fresh row.
        analysis.refresh_from_db()
        existing = _settled_result(analysis, digest)
        if existing is not None:
            return existing
        raise Conflict(IN_PROGRESS, wait=RETRY_AFTER_SECONDS)

    # Computed outside any transaction: one catalog read, then pure layout and matching.
    confirmed = apply_answers(analysis.request_snapshot, normalized, analysis.question_bindings)
    result = build_result(
        str(analysis.id),
        confirmed,
        vision_report=analysis.vision_report,
        vision_status=analysis.vision_status,
        catalog=catalog_for(confirmed),
        oda_supplier=ODA_SUPPLIER,
    )

    with transaction.atomic():
        finished = RoomAnalysis.objects.filter(
            id=analysis.id, status=AnalysisStatus.GENERATING, lease_token=token
        ).update(
            status=AnalysisStatus.COMPLETED,
            lease_token=None,
            lease_until=None,
            updated_at=timezone.now(),
        )
        if finished != 1:
            # The lease expired and another request took over: do not write.
            raise Conflict(IN_PROGRESS, wait=RETRY_AFTER_SECONDS)
        analysis.confirmation = normalized
        analysis.confirmed_snapshot = confirmed
        analysis.save(update_fields=["confirmation", "confirmed_snapshot", "updated_at"])
        AnalysisResult.objects.create(
            analysis=analysis, payload=result, engine_version=ENGINE_VERSION
        )
    logger.info("Completed analysis confirmation (engine %s).", ENGINE_VERSION)
    return result


def _settled_result(analysis: RoomAnalysis, digest: str) -> dict | None:
    """The saved result for a repeated confirmation, or a 409, or None to proceed."""
    if analysis.status == AnalysisStatus.COMPLETED:
        if analysis.confirmation_hash != digest:
            raise Conflict(DIFFERENT_CONFIRMATION)
        payload = selectors.get_result_payload(analysis.id)
        if payload is None:  # cannot happen: result and status are written together
            raise Conflict(NOT_CONFIRMABLE)
        return payload
    if analysis.status == AnalysisStatus.GENERATING and analysis.lease_until is not None:
        if analysis.lease_until >= timezone.now():
            raise Conflict(IN_PROGRESS, wait=RETRY_AFTER_SECONDS)
    if analysis.status in (AnalysisStatus.ANALYZING, AnalysisStatus.FAILED):
        raise Conflict(NOT_CONFIRMABLE)
    return None
