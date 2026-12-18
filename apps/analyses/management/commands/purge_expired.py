"""Delete expired analyses, expired or abandoned photos and orphaned photo files.

Order matters: analyses go first (their photo links and results cascade), then
expired photos no longer linked to any analysis, then the files. Files are
deleted only after the database commit; a failed file deletion is reported and
retried by the next run (via the orphan sweep). Run it from a scheduler, e.g.
hourly:  python manage.py purge_expired --settings=config.settings.local
"""

from datetime import timedelta
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.analyses.models import AnalysisStatus, RoomAnalysis
from apps.uploads.models import RoomPhoto
from apps.uploads.services import delete_files
from apps.uploads.storage import PHOTO_DIR, private_storage

# Files without a row are only removed when older than this, so an upload that
# is between writing its files and committing its rows is never touched.
ORPHAN_GRACE = timedelta(hours=1)


class Command(BaseCommand):
    help = "Delete expired room analyses and photos, and orphaned private photo files."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report without deleting.")

    def handle(self, *args, dry_run: bool = False, **options):
        now = timezone.now()
        analyses = RoomAnalysis.objects.filter(expires_at__lte=now).exclude(
            status=AnalysisStatus.GENERATING,
            lease_until__gt=now,  # never purge an active lease
        )
        photos = RoomPhoto.objects.filter(expires_at__lte=now)
        orphans = self._orphan_files(now)

        if dry_run:
            linked_photos = photos.filter(analysis_links__analysis__expires_at__gt=now).distinct()
            self.stdout.write(
                f"Dry run: {analyses.count()} expired analyses, "
                f"{photos.count() - linked_photos.count()} expired photos, "
                f"{len(orphans)} orphaned files would be deleted."
            )
            return

        with transaction.atomic():
            analysis_count, _ = analyses.delete()
            # Still linked to a live analysis: protected, kept until it expires.
            deletable = photos.filter(analysis_links__isnull=True)
            keys = list(deletable.values_list("storage_key", flat=True))
            photo_count, _ = deletable.delete()
        failed = delete_files(keys + orphans)

        self.stdout.write(
            f"Deleted {analysis_count} database rows for expired analyses, {photo_count} photo "
            f"rows and {len(keys) + len(orphans) - len(failed)} files "
            f"({len(orphans)} orphaned)."
        )
        if failed:
            self.stderr.write(f"{len(failed)} files could not be deleted; the next run retries.")

    def _orphan_files(self, now) -> list[str]:
        storage = private_storage()
        folder = Path(storage.location) / PHOTO_DIR
        if not folder.is_dir():
            return []
        known = set(RoomPhoto.objects.values_list("storage_key", flat=True))
        cutoff = (now - ORPHAN_GRACE).timestamp()
        return [
            f"{PHOTO_DIR}/{path.name}"
            for path in folder.iterdir()
            if path.is_file()
            and f"{PHOTO_DIR}/{path.name}" not in known
            and path.stat().st_mtime < cutoff
        ]
