"""Private file storage for room photos. Local disk only, never served by URL."""

import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage

PHOTO_DIR = "photos"


def private_storage() -> FileSystemStorage:
    # base_url=None plus no URL route: Django never serves these files.
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


def new_storage_key(extension: str) -> str:
    """Random relative path; reveals nothing about the owner or the original file name."""
    return f"{PHOTO_DIR}/{uuid.uuid4().hex}.{extension}"


def save_bytes(storage: FileSystemStorage, key: str, content: bytes) -> str:
    """Write a new file and return the key actually used."""
    return storage.save(key, ContentFile(content))
