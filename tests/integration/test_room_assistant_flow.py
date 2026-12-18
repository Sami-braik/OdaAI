"""Room Assistant on SQL Server: upload -> analysis -> confirm, ownership, idempotency, purge."""

from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.analyses.models import AnalysisPhoto, AnalysisResult, AnalysisStatus, RoomAnalysis
from apps.uploads.models import RoomPhoto
from tests.room_samples import image_bytes, room_request

pytestmark = [pytest.mark.sqlserver, pytest.mark.django_db(transaction=True)]
ORIGIN = {"HTTP_ORIGIN": "http://localhost:5173"}


@pytest.fixture(autouse=True)
def private_media(tmp_path):
    with override_settings(PRIVATE_MEDIA_ROOT=tmp_path):
        yield tmp_path


def upload(client: APIClient, count: int = 2) -> list[str]:
    files = [
        SimpleUploadedFile(f"{i}.jpg", image_bytes("JPEG"), "image/jpeg") for i in range(count)
    ]
    response = client.post(
        "/api/v1/uploads/photos", {"photos": files}, format="multipart", **ORIGIN
    )
    assert response.status_code == 201, response.json()
    return response.json()["photoIds"]


def create(client: APIClient, photo_ids: list[str]):
    return client.post(
        "/api/v1/room-analyses", room_request(photoIds=photo_ids), format="json", **ORIGIN
    )


def confirm(client: APIClient, analysis_id: str, answers=()):
    body = {"confirmations": [], "answers": [{"questionId": q, "value": v} for q, v in answers]}
    return client.post(
        f"/api/v1/room-analyses/{analysis_id}/confirm", body, format="json", **ORIGIN
    )


def test_full_flow_persists_snapshots_with_arabic_and_ordered_photos(private_media):
    client = APIClient()
    photo_ids = upload(client, 3)
    assert RoomPhoto.objects.count() == 3
    assert len(list((private_media / "photos").iterdir())) == 3

    understanding = create(client, list(reversed(photo_ids)))
    assert understanding.status_code == 201
    body = understanding.json()
    analysis = RoomAnalysis.objects.get(id=body["analysisId"])
    assert analysis.status == AnalysisStatus.WAITING_CONFIRMATION
    assert analysis.request_snapshot["furniture"][0]["label"] == "كنبة"  # Arabic round trip
    assert analysis.request_snapshot["room"]["heightCm"] is None
    links = AnalysisPhoto.objects.filter(analysis=analysis).order_by("ordinal")
    assert [str(link.photo_id) for link in links] == list(reversed(photo_ids))
    assert body["detectedItems"] == []

    result = confirm(client, body["analysisId"], [("q-width-f2", "٨٥")])
    assert result.status_code == 200
    analysis.refresh_from_db()
    assert analysis.status == AnalysisStatus.COMPLETED
    assert analysis.request_snapshot["furniture"][1]["widthCm"] is None  # original preserved
    assert analysis.confirmed_snapshot["furniture"][1]["widthCm"] == 85
    assert AnalysisResult.objects.get(analysis=analysis).payload == result.json()


def test_repeated_confirmation_returns_saved_result_and_different_one_conflicts():
    client = APIClient()
    analysis_id = create(client, upload(client)).json()["analysisId"]
    first = confirm(client, analysis_id, [("q-width-f2", "85")])
    again = confirm(client, analysis_id, [("q-width-f2", " 85 ")])
    assert again.status_code == 200 and again.json() == first.json()
    assert AnalysisResult.objects.filter(analysis_id=analysis_id).count() == 1
    other = confirm(client, analysis_id, [("q-width-f2", "90")])
    assert other.status_code == 409


def test_other_guests_cannot_use_photos_or_analyses():
    owner, intruder = APIClient(), APIClient()
    photo_ids = upload(owner)
    upload(intruder, 1)  # the intruder has its own valid cookie
    assert create(intruder, photo_ids).status_code == 400
    analysis_id = create(owner, photo_ids).json()["analysisId"]
    assert confirm(intruder, analysis_id).status_code == 404
    assert confirm(APIClient(), analysis_id).status_code == 404  # no cookie at all
    assert RoomAnalysis.objects.get(id=analysis_id).status == AnalysisStatus.WAITING_CONFIRMATION


def test_expired_photos_and_analyses_are_unavailable():
    client = APIClient()
    photo_ids = upload(client)
    RoomPhoto.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert create(client, photo_ids).status_code == 400

    fresh = upload(client)
    analysis_id = create(client, fresh).json()["analysisId"]
    RoomAnalysis.objects.filter(id=analysis_id).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert confirm(client, analysis_id).status_code == 404


def test_expired_lease_can_be_reclaimed():
    client = APIClient()
    analysis_id = create(client, upload(client)).json()["analysisId"]
    RoomAnalysis.objects.filter(id=analysis_id).update(
        status=AnalysisStatus.GENERATING, lease_until=timezone.now() + timedelta(seconds=30)
    )
    busy = confirm(client, analysis_id)
    assert busy.status_code == 409 and busy["Retry-After"] == "2"
    RoomAnalysis.objects.filter(id=analysis_id).update(
        lease_until=timezone.now() - timedelta(seconds=1)
    )
    assert confirm(client, analysis_id).status_code == 200


def test_purge_removes_expired_rows_and_files_but_protects_linked_photos(private_media):
    client = APIClient()
    linked = upload(client)
    analysis_id = create(client, linked).json()["analysisId"]
    abandoned = upload(client, 1)
    RoomPhoto.objects.update(expires_at=timezone.now() - timedelta(seconds=1))

    call_command("purge_expired")  # the live analysis still protects its photos
    assert set(map(str, RoomPhoto.objects.values_list("id", flat=True))) == set(linked)
    assert not RoomPhoto.objects.filter(id=abandoned[0]).exists()

    RoomAnalysis.objects.filter(id=analysis_id).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    call_command("purge_expired")
    assert RoomAnalysis.objects.count() == 0 and RoomPhoto.objects.count() == 0
    assert list((private_media / "photos").iterdir()) == []
