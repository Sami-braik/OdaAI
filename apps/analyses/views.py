"""Room Assistant analysis routes. Thin: origin and guest checks, validation, one service call."""

import uuid

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analyses.serializers import ConfirmRequestSerializer, RoomRequestSerializer
from apps.analyses.services.confirm import ANALYSIS_NOT_FOUND, confirm_analysis
from apps.analyses.services.create import PHOTOS_UNAVAILABLE, create_analysis
from apps.common.guest import attach_guest_cookie, read_guest, require_trusted_origin


class GuestAPIView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]


class RoomAnalysisCreateAPIView(GuestAPIView):
    def post(self, request: Request) -> Response:
        require_trusted_origin(request)
        serializer = RoomRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        guest = read_guest(request)
        if guest is None:
            # Photos are only reachable through the cookie issued with the upload.
            raise ValidationError({"photoIds": [PHOTOS_UNAVAILABLE]})
        understanding = create_analysis(guest.digest, serializer.snapshot())
        return attach_guest_cookie(Response(understanding, status=status.HTTP_201_CREATED), guest)


class RoomAnalysisConfirmAPIView(GuestAPIView):
    def post(self, request: Request, analysis_id: str) -> Response:
        require_trusted_origin(request)
        guest = read_guest(request)
        try:
            parsed = uuid.UUID(analysis_id)
        except ValueError:
            parsed = None
        if guest is None or parsed is None:
            raise NotFound(ANALYSIS_NOT_FOUND)
        serializer = ConfirmRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = confirm_analysis(guest.digest, parsed, serializer.validated_data)
        return attach_guest_cookie(Response(result, status=status.HTTP_200_OK), guest)
