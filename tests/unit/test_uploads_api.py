"""POST /uploads/photos without a database: the row insert is stubbed, files go to tmp_path."""

import contextlib

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

from apps.uploads import services
from apps.uploads.models import RoomPhoto
from tests.room_samples import image_bytes, noisy_png

pytestmark = pytest.mark.unit
URL = "/api/v1/uploads/photos"
ORIGIN = {"HTTP_ORIGIN": "http://localhost:5173"}


@pytest.fixture
def storage_dir(tmp_path, monkeypatch):
    """Private storage in a temp dir, and an in-memory stand-in for the INSERT."""
    saved: list[list[RoomPhoto]] = []
    monkeypatch.setattr(services.transaction, "atomic", contextlib.nullcontext)
    monkeypatch.setattr(RoomPhoto.objects, "bulk_create", lambda rows: saved.append(rows) or rows)
    with override_settings(PRIVATE_MEDIA_ROOT=tmp_path):
        yield tmp_path, saved


def stored_files(root):
    return sorted(p for p in root.rglob("*") if p.is_file())


def jpeg(name="room.jpg"):
    return SimpleUploadedFile(name, image_bytes("JPEG"), content_type="image/jpeg")


def post(files, client=None, **extra):
    return (client or APIClient()).post(
        URL, {"photos": files}, format="multipart", **{**ORIGIN, **extra}
    )


def test_valid_upload_returns_ids_in_order_and_sets_guest_cookie(storage_dir):
    root, saved = storage_dir
    png = SimpleUploadedFile("b.png", image_bytes("PNG"), content_type="image/png")
    response = post([jpeg(), png])
    assert response.status_code == 201
    body = response.json()
    assert list(body) == ["photoIds"]
    rows = saved[0]
    assert body["photoIds"] == [str(row.id) for row in rows]
    assert [row.media_type for row in rows] == ["image/jpeg", "image/png"]
    assert len({row.owner_digest for row in rows}) == 1
    cookie = response.cookies["oda_guest"]
    assert cookie["httponly"] and cookie["path"] == "/api/v1/"
    # Files are stored privately under random names; nothing in the response points at them.
    files = stored_files(root)
    assert len(files) == 2
    assert all(f.parent.name == "photos" and f.stem not in body["photoIds"] for f in files)
    assert "room" not in " ".join(f.name for f in files)
    assert str(root) not in response.content.decode()


def test_existing_cookie_keeps_the_same_owner(storage_dir):
    _, saved = storage_dir
    client = APIClient()
    post([jpeg()], client=client)
    post([jpeg()], client=client)
    assert saved[0][0].owner_digest == saved[1][0].owner_digest


def test_eight_photos_allowed_nine_rejected(storage_dir):
    assert post([jpeg(f"{i}.jpg") for i in range(8)]).status_code == 201
    response = post([jpeg(f"{i}.jpg") for i in range(9)])
    assert response.status_code == 400
    assert "at most 8" in response.json()["message"]


def test_missing_photos_field_is_rejected(storage_dir):
    response = APIClient().post(URL, {"other": jpeg()}, format="multipart", **ORIGIN)
    assert response.status_code == 400
    assert response.json()["fields"] == {"photos": ["Add at least one photo in the photos field."]}


def test_one_invalid_file_rejects_the_whole_batch(storage_dir):
    root, saved = storage_dir
    bad = SimpleUploadedFile("fake.jpg", b"not an image", content_type="image/jpeg")
    response = post([jpeg(), bad])
    assert response.status_code == 400
    assert response.json()["message"] == "Invalid photos: Photo 2: The file is not a valid image."
    assert stored_files(root) == [] and saved == []


@override_settings(PHOTO_MAX_FILE_BYTES=500)
def test_file_size_limit(storage_dir):
    big = SimpleUploadedFile("big.png", noisy_png(), "image/png")
    response = post([big])
    assert response.status_code == 400
    assert "exceeds" in response.json()["message"]


@override_settings(PHOTO_MAX_PIXELS=1000)
def test_resolution_limit(storage_dir):
    assert post([jpeg()]).status_code == 400  # 64x48 = 3072 px


@override_settings(PHOTO_MAX_REQUEST_BYTES=1)
def test_oversized_request_is_413_before_parsing(storage_dir):
    response = post([jpeg()], CONTENT_LENGTH=str(5 * 1024 * 1024))
    assert response.status_code == 413
    assert response.json()["code"] == "payload_too_large"


def test_database_failure_removes_written_files(storage_dir, monkeypatch):
    root, _ = storage_dir

    def fail(rows):
        raise RuntimeError("insert failed")

    monkeypatch.setattr(RoomPhoto.objects, "bulk_create", fail)
    with pytest.raises(RuntimeError):
        services.store_photos("d" * 64, [jpeg(), jpeg()])
    assert stored_files(root) == []


def test_json_body_is_415(storage_dir):
    response = APIClient().post(URL, {"photos": []}, format="json", **ORIGIN)
    assert response.status_code == 415
    assert "message" in response.json()


@pytest.mark.parametrize("origin", [None, "https://evil.example"])
def test_untrusted_origin_is_403_and_nothing_is_stored(storage_dir, origin):
    root, _ = storage_dir
    extra = {"HTTP_ORIGIN": origin} if origin else {}
    response = APIClient().post(URL, {"photos": [jpeg()]}, format="multipart", **extra)
    assert response.status_code == 403
    assert response.json()["message"] == "Request origin is not allowed."
    assert stored_files(root) == []
    assert "oda_guest" not in response.cookies


def test_get_is_not_allowed(storage_dir):
    assert APIClient().get(URL).status_code == 405
