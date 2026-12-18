"""Analysis routes without a database: services and selectors are stubbed."""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.test import APIClient

from apps.analyses import views
from apps.analyses.models import AnalysisStatus, RoomAnalysis
from apps.analyses.services import confirm as confirm_service
from apps.common.exceptions import Conflict
from apps.common.guest import Guest, attach_guest_cookie
from tests.room_samples import room_request

pytestmark = pytest.mark.unit
ORIGIN = {"HTTP_ORIGIN": "http://localhost:5173"}
CREATE_URL = "/api/v1/room-analyses"
GUEST = Guest("synthetic-guest-token")
OTHER_GUEST = Guest("another-synthetic-token")


def client_for(guest: Guest | None = GUEST) -> APIClient:
    client = APIClient()
    if guest is not None:
        client.cookies["oda_guest"] = (
            attach_guest_cookie(Response(), guest).cookies["oda_guest"].value
        )
    return client


def confirm_url(analysis_id: str) -> str:
    return f"/api/v1/room-analyses/{analysis_id}/confirm"


@pytest.fixture
def calls(monkeypatch):
    seen: dict[str, list] = {"create": [], "confirm": []}

    def fake_create(owner_digest, request):
        seen["create"].append((owner_digest, request))
        return {"analysisId": "an", "summary": "s", "detectedItems": [], "questions": []}

    def fake_confirm(owner_digest, analysis_id, command):
        seen["confirm"].append((owner_digest, analysis_id, command))
        return {"analysisId": str(analysis_id)}

    monkeypatch.setattr(views, "create_analysis", fake_create)
    monkeypatch.setattr(views, "confirm_analysis", fake_confirm)
    return seen


def test_create_passes_the_validated_snapshot_and_owner(calls):
    response = client_for().post(CREATE_URL, room_request(), format="json", **ORIGIN)
    assert response.status_code == 201
    owner, snapshot = calls["create"][0]
    assert owner == GUEST.digest
    assert snapshot["photoIds"] == room_request()["photoIds"]
    assert "oda_guest" in response.cookies  # lifetime refreshed


def test_create_without_guest_cookie_cannot_reach_any_photo(calls):
    response = client_for(None).post(CREATE_URL, room_request(), format="json", **ORIGIN)
    assert response.status_code == 400
    assert response.json()["fields"] == {
        "photoIds": ["One or more photos are unknown or expired. Upload them again."]
    }
    assert calls["create"] == []


def test_create_validation_error_uses_envelope_with_dotted_paths(calls):
    data = room_request()
    data["room"]["openings"][0]["widthCm"] = 500
    response = client_for().post(CREATE_URL, data, format="json", **ORIGIN)
    body = response.json()
    assert response.status_code == 400
    assert set(body) == {"message", "code", "fields"} and body["code"] == "invalid"
    assert list(body["fields"]) == ["room.openings.0"]
    assert body["message"].startswith("Invalid room.openings.0: The opening extends past")
    assert calls["create"] == []


def test_create_rejects_form_data_and_untrusted_origin(calls):
    assert client_for().post(CREATE_URL, {"goal": "x"}, **ORIGIN).status_code == 415
    response = client_for().post(CREATE_URL, room_request(), format="json")
    assert response.status_code == 403 and calls["create"] == []


def test_routes_have_no_trailing_slash(calls):
    assert (
        client_for().post(CREATE_URL + "/", room_request(), format="json", **ORIGIN).status_code
        == 404
    )


def test_confirm_calls_service_with_owner_and_uuid(calls):
    analysis_id = uuid.uuid4()
    body = {"confirmations": [], "answers": [{"questionId": "q-width-f2", "value": "85"}]}
    response = client_for().post(confirm_url(str(analysis_id)), body, format="json", **ORIGIN)
    assert response.status_code == 200
    owner, parsed, command = calls["confirm"][0]
    assert (owner, parsed) == (GUEST.digest, analysis_id)
    assert command["answers"][0]["value"] == "85"


@pytest.mark.parametrize("guest", [None, GUEST])
def test_confirm_malformed_id_or_missing_cookie_is_404(calls, guest):
    analysis_id = "not-a-uuid" if guest else str(uuid.uuid4())
    response = client_for(guest).post(
        confirm_url(analysis_id), {"confirmations": [], "answers": []}, format="json", **ORIGIN
    )
    assert response.status_code == 404
    assert response.json() == {"message": "Analysis not found.", "code": "not_found"}


def test_confirm_in_progress_is_409_with_retry_after(monkeypatch):
    def busy(*args):
        raise Conflict("This analysis is being confirmed. Retry shortly.", wait=2)

    monkeypatch.setattr(views, "confirm_analysis", busy)
    response = client_for().post(
        confirm_url(str(uuid.uuid4())),
        {"confirmations": [], "answers": []},
        format="json",
        **ORIGIN,
    )
    assert response.status_code == 409
    assert response["Retry-After"] == "2"
    assert response.json()["message"] == "This analysis is being confirmed. Retry shortly."


# ---------- confirm service decisions (no database: selectors are stubbed) ----------


def analysis(status, **fields) -> RoomAnalysis:
    return RoomAnalysis(
        id=uuid.uuid4(), owner_digest=GUEST.digest, status=status,
        understanding={"detectedItems": []}, question_bindings={}, **fields,
    )  # fmt: skip


def test_service_unknown_or_foreign_analysis_is_404(monkeypatch):
    from rest_framework.exceptions import NotFound

    monkeypatch.setattr(confirm_service.selectors, "get_owned_analysis", lambda owner, pk: None)
    with pytest.raises(NotFound):
        confirm_service.confirm_analysis(
            OTHER_GUEST.digest, uuid.uuid4(), {"confirmations": [], "answers": []}
        )


def test_repeated_identical_confirmation_returns_saved_result(monkeypatch):
    from apps.analyses.domain.confirmation import confirmation_hash

    empty = {"confirmations": {}, "answers": {}}
    done = analysis(AnalysisStatus.COMPLETED, confirmation_hash=confirmation_hash(empty))
    saved = {"analysisId": str(done.id), "saved": True}
    monkeypatch.setattr(confirm_service.selectors, "get_owned_analysis", lambda owner, pk: done)
    monkeypatch.setattr(confirm_service.selectors, "get_result_payload", lambda pk: saved)
    result = confirm_service.confirm_analysis(
        GUEST.digest, done.id, {"confirmations": [], "answers": []}
    )
    assert result is saved


def test_different_confirmation_of_completed_analysis_is_409(monkeypatch):
    done = analysis(AnalysisStatus.COMPLETED, confirmation_hash="0" * 64)
    monkeypatch.setattr(confirm_service.selectors, "get_owned_analysis", lambda owner, pk: done)
    with pytest.raises(Conflict, match="Create a new analysis"):
        confirm_service.confirm_analysis(
            GUEST.digest, done.id, {"confirmations": [], "answers": []}
        )


def test_active_lease_is_409_with_wait(monkeypatch):
    busy = analysis(AnalysisStatus.GENERATING, lease_until=timezone.now() + timedelta(seconds=20))
    monkeypatch.setattr(confirm_service.selectors, "get_owned_analysis", lambda owner, pk: busy)
    with pytest.raises(Conflict) as exc:
        confirm_service.confirm_analysis(
            GUEST.digest, busy.id, {"confirmations": [], "answers": []}
        )
    assert exc.value.wait == 2


@pytest.mark.parametrize("status", [AnalysisStatus.ANALYZING, AnalysisStatus.FAILED])
def test_unfinished_or_failed_analysis_cannot_be_confirmed(monkeypatch, status):
    monkeypatch.setattr(
        confirm_service.selectors, "get_owned_analysis", lambda owner, pk: analysis(status)
    )
    with pytest.raises(Conflict, match="cannot be confirmed"):
        confirm_service.confirm_analysis(
            GUEST.digest, uuid.uuid4(), {"confirmations": [], "answers": []}
        )


def test_invalid_answer_becomes_400_with_field_path(monkeypatch):
    from rest_framework.exceptions import ValidationError

    waiting = analysis(AnalysisStatus.WAITING_CONFIRMATION)
    monkeypatch.setattr(confirm_service.selectors, "get_owned_analysis", lambda owner, pk: waiting)
    with pytest.raises(ValidationError) as exc:
        confirm_service.confirm_analysis(
            GUEST.digest, waiting.id,
            {"confirmations": [], "answers": [{"questionId": "q-nope", "value": "1"}]},
        )  # fmt: skip
    assert exc.value.detail == {"answers.0.questionId": ["Unknown question."]}
