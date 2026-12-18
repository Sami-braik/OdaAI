"""Use cases for private room photos."""

import logging
import uuid
from collections.abc import Sequence
from datetime import timedelta

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.uploads import storage as photo_storage
from apps.uploads.images import ImageRejected, SanitizedImage, sanitize_image
from apps.uploads.models import RoomPhoto

logger = logging.getLogger(__name__)


def store_photos(owner_digest: str, files: Sequence[UploadedFile]) -> list[RoomPhoto]:
    """Validate every file first, then write all files and rows, or nothing.

    A rejected file rejects the whole batch before anything is written. If a
    write or the database insert fails, files already written are removed.
    """
    max_files = settings.PHOTO_MAX_FILES
    if not files:
        raise ValidationError({"photos": ["Add at least one photo in the photos field."]})
    if len(files) > max_files:
        raise ValidationError({"photos": [f"Upload at most {max_files} photos."]})

    sanitized: list[SanitizedImage] = []
    for index, upload in enumerate(files):
        upload.seek(0)
        try:
            sanitized.append(
                sanitize_image(
                    upload,
                    max_bytes=settings.PHOTO_MAX_FILE_BYTES,
                    max_pixels=settings.PHOTO_MAX_PIXELS,
                )
            )
        except ImageRejected as exc:
            raise ValidationError({"photos": [f"Photo {index + 1}: {exc}"]}) from None

    storage = photo_storage.private_storage()
    expires_at = timezone.now() + timedelta(hours=settings.PHOTO_TTL_HOURS)
    written: list[str] = []
    try:
        photos = []
        for image in sanitized:
            key = photo_storage.save_bytes(
                storage, photo_storage.new_storage_key(image.extension), image.content
            )
            written.append(key)
            photos.append(
                RoomPhoto(
                    id=uuid.uuid4(),
                    owner_digest=owner_digest,
                    storage_key=key,
                    media_type=image.media_type,
                    byte_length=len(image.content),
                    width_px=image.width,
                    height_px=image.height,
                    expires_at=expires_at,
                )
            )
        with transaction.atomic():
            RoomPhoto.objects.bulk_create(photos)
    except Exception:
        delete_files(written)
        raise
    logger.info("Stored %d room photo(s).", len(photos))
    return photos


def delete_files(keys: Sequence[str]) -> list[str]:
    """Best-effort deletion. Returns the keys that could not be deleted (retry later)."""
    storage = photo_storage.private_storage()
    failed = []
    for key in keys:
        try:
            storage.delete(key)
        except OSError:
            failed.append(key)
            logger.warning("Could not delete a private photo file; it will be retried.")
    return failed
