"""Minimal API error envelope (the part of deferred S03 that S05 needs).

Every DRF error response becomes ``{"message": str, "code": str}``. Validation
errors also carry ``fields`` (camelCase keys, lists of English messages). The
frontend client reads only ``message``.
"""

from typing import Any

from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

VALIDATION_MESSAGE = "Invalid request parameters."


def _flatten(detail: Any) -> list[str]:
    if isinstance(detail, dict):
        return [msg for value in detail.values() for msg in _flatten(value)]
    if isinstance(detail, list):
        return [msg for item in detail for msg in _flatten(item)]
    return [str(detail)]


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    response = exception_handler(exc, context)
    if response is None:
        # Unhandled errors stay 500s handled by Django; details go to logs only.
        return None

    if isinstance(exc, exceptions.ValidationError):
        detail = exc.detail
        fields = (
            {key: _flatten(value) for key, value in detail.items()}
            if isinstance(detail, dict)
            else {}
        )
        # The client shows only "message", so it names the first invalid field.
        first = next(((key, msgs[0]) for key, msgs in fields.items() if msgs), None)
        message = f"Invalid {first[0]}: {first[1]}" if first else VALIDATION_MESSAGE
        response.data = {"message": message, "code": "invalid", "fields": fields}
        response.status_code = status.HTTP_400_BAD_REQUEST
        return response

    if isinstance(exc, exceptions.APIException):
        codes = exc.get_codes()
        code = codes if isinstance(codes, str) else "error"
        messages = _flatten(exc.detail)
        response.data = {"message": messages[0] if messages else "Request failed.", "code": code}
    return response
