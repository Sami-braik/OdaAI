"""POST /uploads/photos: private room photos for the Room Assistant."""

from django.conf import settings
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.exceptions import PayloadTooLarge
from apps.common.guest import attach_guest_cookie, read_or_create_guest, require_trusted_origin
from apps.uploads import services

# Room for multipart boundaries and part headers around the image bytes.
MULTIPART_OVERHEAD_BYTES = 1024 * 1024


class PhotoUploadAPIView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser]

    def post(self, request: Request) -> Response:
        require_trusted_origin(request)
        limit = settings.PHOTO_MAX_REQUEST_BYTES
        # Checked before the body is parsed, so oversized requests are not spooled.
        if _content_length(request) > limit + MULTIPART_OVERHEAD_BYTES:
            raise PayloadTooLarge(f"The upload exceeds the {limit // (1024 * 1024)} MiB limit.")
        files = request.FILES.getlist("photos")
        if sum(f.size or 0 for f in files) > limit:
            raise PayloadTooLarge(f"The upload exceeds the {limit // (1024 * 1024)} MiB limit.")

        guest = read_or_create_guest(request)
        photos = services.store_photos(guest.digest, files)
        response = Response(
            {"photoIds": [str(photo.id) for photo in photos]}, status=status.HTTP_201_CREATED
        )
        return attach_guest_cookie(response, guest)


def _content_length(request: Request) -> int:
    try:
        return int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        return 0
