"""Anonymous guest identity and Origin checks for the Room Assistant.

The browser holds a signed, HttpOnly cookie with a random token. The database
only ever stores a keyed digest of that token (``owner_digest``), so a database
leak does not reveal usable cookies. No accounts, sessions or CORS are involved:
the frontend reaches the API on the same origin through the Vite proxy, and
fetch sends same-origin cookies by default.
"""

import secrets
from dataclasses import dataclass

from django.conf import settings
from django.core import signing
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response

_SIGNING_SALT = "oda.guest.cookie"
_DIGEST_SALT = "oda.guest.owner-digest"
ORIGIN_DENIED = "Request origin is not allowed."


@dataclass(frozen=True)
class Guest:
    token: str

    @property
    def digest(self) -> str:
        """64 hex characters, keyed with SECRET_KEY."""
        return salted_hmac(_DIGEST_SALT, self.token, algorithm="sha256").hexdigest()


def _max_age_seconds() -> int:
    return settings.GUEST_COOKIE_TTL_HOURS * 3600


def read_guest(request: Request) -> Guest | None:
    """The guest from a valid, unexpired cookie, or None."""
    raw = request.COOKIES.get(settings.GUEST_COOKIE_NAME)
    if not raw:
        return None
    try:
        token = signing.TimestampSigner(salt=_SIGNING_SALT).unsign(raw, max_age=_max_age_seconds())
    except signing.BadSignature:  # also covers SignatureExpired
        return None
    return Guest(token=token) if token else None


def read_or_create_guest(request: Request) -> Guest:
    return read_guest(request) or Guest(token=secrets.token_urlsafe(32))


def attach_guest_cookie(response: Response, guest: Guest) -> Response:
    """(Re)issue the cookie; each successful call extends its lifetime."""
    value = signing.TimestampSigner(salt=_SIGNING_SALT).sign(guest.token)
    response.set_cookie(
        settings.GUEST_COOKIE_NAME,
        value,
        max_age=_max_age_seconds(),
        path=settings.GUEST_COOKIE_PATH,
        secure=settings.GUEST_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )
    return response


def require_trusted_origin(request: Request) -> None:
    """CSRF defence for cookie-backed unsafe requests.

    Browsers always send Origin on POST. A missing, "null" or unlisted Origin,
    or cross-site fetch metadata, is refused. Postman and curl must send a
    trusted Origin header explicitly.
    """
    origin = request.headers.get("Origin", "").strip()
    if not origin or origin == "null" or origin not in settings.GUEST_TRUSTED_ORIGINS:
        raise PermissionDenied(ORIGIN_DENIED)
    if request.headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
        raise PermissionDenied(ORIGIN_DENIED)
