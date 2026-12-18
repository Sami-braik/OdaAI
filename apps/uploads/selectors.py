"""Database reads for room photos."""

import uuid
from collections.abc import Sequence

from django.utils import timezone

from apps.uploads.models import RoomPhoto


def owned_unexpired_photos(
    owner_digest: str, photo_ids: Sequence[uuid.UUID | str]
) -> list[RoomPhoto]:
    """Photos among ``photo_ids`` that belong to this guest and have not expired."""
    return list(
        RoomPhoto.objects.filter(
            id__in=list(photo_ids), owner_digest=owner_digest, expires_at__gt=timezone.now()
        )
    )
