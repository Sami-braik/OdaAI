"""Guest cookie, owner digest and trusted Origin checks."""

import pytest
from django.core import signing
from django.test import override_settings
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory

from apps.common import guest as guest_module
from apps.common.guest import (
    Guest,
    attach_guest_cookie,
    read_guest,
    read_or_create_guest,
    require_trusted_origin,
)

pytestmark = pytest.mark.unit
factory = APIRequestFactory()
TRUSTED = "http://localhost:5173"


def request_with(cookie: str | None = None, **headers):
    request = factory.post("/api/v1/room-analyses", **headers)
    if cookie is not None:
        request.COOKIES["oda_guest"] = cookie
    return request


def test_new_guest_has_random_token_and_hex_digest():
    first, second = read_or_create_guest(request_with()), read_or_create_guest(request_with())
    assert first.token != second.token
    assert len(first.digest) == 64 and int(first.digest, 16) >= 0
    assert first.digest == Guest(first.token).digest  # stable
    assert first.token not in first.digest


def test_cookie_round_trip_and_attributes():
    guest = Guest("synthetic-token")
    response = attach_guest_cookie(Response(), guest)
    morsel = response.cookies["oda_guest"]
    assert morsel["httponly"] and morsel["samesite"] == "Lax"
    assert morsel["path"] == "/api/v1/"
    assert int(morsel["max-age"]) == 24 * 3600
    assert read_guest(request_with(morsel.value)) == guest


@override_settings(GUEST_COOKIE_SECURE=True)
def test_cookie_secure_flag_follows_settings():
    response = attach_guest_cookie(Response(), Guest("t"))
    assert response.cookies["oda_guest"]["secure"]


@pytest.mark.parametrize("cookie", ["", "garbage", "synthetic-token:forged:signature"])
def test_invalid_cookies_are_ignored(cookie):
    assert read_guest(request_with(cookie)) is None


def test_expired_cookie_is_ignored(monkeypatch):
    value = signing.TimestampSigner(salt=guest_module._SIGNING_SALT).sign("synthetic-token")
    monkeypatch.setattr(guest_module, "_max_age_seconds", lambda: -1)
    assert read_guest(request_with(value)) is None


def test_trusted_origin_passes():
    require_trusted_origin(request_with(HTTP_ORIGIN=TRUSTED, HTTP_SEC_FETCH_SITE="same-origin"))


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"HTTP_ORIGIN": "null"},
        {"HTTP_ORIGIN": "https://evil.example"},
        {"HTTP_ORIGIN": TRUSTED, "HTTP_SEC_FETCH_SITE": "cross-site"},
    ],
)
def test_untrusted_origins_are_denied(headers):
    with pytest.raises(PermissionDenied, match="origin"):
        require_trusted_origin(request_with(**headers))
