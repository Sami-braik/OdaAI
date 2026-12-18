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


def _field_paths(detail: Any, prefix: str = "") -> dict[str, list[str]]:
    """Nested serializer errors as dotted paths: {"room.openings.0.widthCm": [...]}."""

    def join(key: object) -> str:
        return f"{prefix}.{key}" if prefix else str(key)

    paths: dict[str, list[str]] = {}
    if isinstance(detail, dict):
        children = [
            # Object-level errors of a nested serializer belong to the object's path.
            (prefix if key == "non_field_errors" and prefix else join(key), value)
            for key, value in detail.items()
        ]
    elif isinstance(detail, list) and any(isinstance(item, dict | list) for item in detail):
        # ListSerializer reports valid items as {}; they are skipped below.
        children = [(join(index), item) for index, item in enumerate(detail) if item]
    else:
        messages = _flatten(detail)
        return {prefix: messages} if messages else {}
    for path, value in children:
        for key, messages in _field_paths(value, path).items():
            paths.setdefault(key, []).extend(messages)
    return paths


class Conflict(exceptions.APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state."
    default_code = "conflict"

    def __init__(self, detail: str | None = None, code: str | None = None, wait: int | None = None):
        super().__init__(detail, code)
        # DRF's handler turns ``wait`` into a Retry-After header.
        self.wait = wait


class PayloadTooLarge(exceptions.APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "The request body is too large."
    default_code = "payload_too_large"


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    response = exception_handler(exc, context)
    if response is None:
        # Unhandled errors stay 500s handled by Django; details go to logs only.
        return None

    if isinstance(exc, exceptions.ValidationError):
        detail = exc.detail
        fields = _field_paths(detail) if isinstance(detail, dict) else {}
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
