from collections.abc import Callable

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.health import database_is_ready

NOT_READY_MESSAGE = "Service is temporarily unavailable. Please try again shortly."


class LivenessAPIView(APIView):
    """Process is up. Performs no dependency I/O."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class ReadinessAPIView(APIView):
    """Database answers a short query. Failure details stay in server logs."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    # Injectable through as_view(checker=...) for tests.
    checker: Callable[[], bool] = staticmethod(database_is_ready)

    def get(self, request: Request) -> Response:
        if self.checker():
            return Response({"status": "ready"}, status=status.HTTP_200_OK)
        return Response(
            {"status": "unavailable", "message": NOT_READY_MESSAGE},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
