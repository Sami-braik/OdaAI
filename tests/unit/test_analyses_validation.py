"""RoomRequest and ConfirmRequest validation (serializers only, no database)."""

import pytest

from apps.analyses.serializers import ConfirmRequestSerializer, RoomRequestSerializer
from apps.common.exceptions import _field_paths
from tests.room_samples import room_request

pytestmark = pytest.mark.unit


def errors_for(data: dict) -> dict[str, list[str]]:
    serializer = RoomRequestSerializer(data=data)
    assert not serializer.is_valid()
    return _field_paths(serializer.errors)


def with_room(**changes) -> dict:
    data = room_request()
    data["room"].update(changes)
    return data


def with_item(index: int, **changes) -> dict:
    data = room_request()
    data["furniture"][index].update(changes)
    return data


def with_prefs(**changes) -> dict:
    data = room_request()
    data["preferences"].update(changes)
    return data


def test_frontend_sample_is_valid_and_snapshot_is_plain_json():
    serializer = RoomRequestSerializer(data=room_request())
    assert serializer.is_valid(), serializer.errors
    snapshot = serializer.snapshot()
    assert snapshot["photoIds"] == room_request()["photoIds"]
    assert type(snapshot["room"]) is dict and type(snapshot["furniture"][0]) is dict
    assert snapshot["room"]["lengthCm"] == 450 and isinstance(snapshot["room"]["lengthCm"], int)
    assert snapshot["furniture"][0]["label"] == "كنبة"


def test_fractional_numbers_are_accepted_as_sent():
    data = with_room(lengthCm=452.5)
    serializer = RoomRequestSerializer(data=data)
    assert serializer.is_valid(), serializer.errors
    assert serializer.snapshot()["room"]["lengthCm"] == 452.5


def test_empty_furniture_is_valid():
    assert RoomRequestSerializer(data=room_request(furniture=[])).is_valid()


@pytest.mark.parametrize(
    ("data", "path"),
    [
        (room_request(extra=1), "extra"),
        (with_room(shape="l_shape"), "room.shape"),
        (with_room(lengthCm=149), "room.lengthCm"),
        (with_room(widthCm=2001), "room.widthCm"),
        (with_room(lengthCm="450"), "room.lengthCm"),
        (with_room(lengthCm=True), "room.lengthCm"),
        (with_room(heightCm=150), "room.heightCm"),
        (with_room(heightCm=601), "room.heightCm"),
        (with_room(openings=[]), "room.openings"),
        (with_room(openings=[{"id": "o1", "kind": "window", "wall": "top", "offsetCm": 0,
                              "widthCm": 100}]), "room.openings"),
        (with_room(openings=[{"id": "o1", "kind": "door", "wall": "up", "offsetCm": 0,
                              "widthCm": 90}]), "room.openings.0.wall"),
        (with_room(openings=[{"id": "o1", "kind": "door", "wall": "top", "offsetCm": -1,
                              "widthCm": 90}]), "room.openings.0.offsetCm"),
        (with_room(openings=[{"id": "o1", "kind": "door", "wall": "top", "offsetCm": 0,
                              "widthCm": 0}]), "room.openings.0.widthCm"),
        (with_room(fixedElements=[{"id": "x1", "label": "  ", "wall": None}]),
         "room.fixedElements.0.label"),
        (with_room(fixedElements=[{"id": "x1", "label": "a", "wall": None},
                                  {"id": "x1", "label": "b", "wall": None}]), "room.fixedElements"),
        (with_item(0, type="bed"), "furniture.0.type"),
        (with_item(0, decision="sell"), "furniture.0.decision"),
        (with_item(0, label=""), "furniture.0.label"),
        (with_item(0, widthCm=-5), "furniture.0.widthCm"),
        (with_item(0, widthCm=1001), "furniture.0.widthCm"),
        (with_item(0, dimsUnknown="false"), "furniture.0.dimsUnknown"),
        (with_item(0, id="bad id!"), "furniture.0.id"),
        (with_item(1, id="f1"), "furniture"),
        (room_request(goal="party"), "goal"),
        (room_request(usage={"hasKids": 1, "receivesGuests": True, "keepWalkway": True,
                             "notes": ""}), "usage.hasKids"),
        (with_prefs(styles=["modern", "modern"]), "preferences.styles"),
        (with_prefs(styles=["boho"]), "preferences.styles.0"),
        (with_prefs(colors=["بيج", "بيج"]), "preferences.colors"),
        (with_prefs(budgetMaxIls=0), "preferences.budgetMaxIls"),
        (with_prefs(budgetMaxIls=None), "preferences.budgetMaxIls"),
        (with_prefs(noBudget=True), "preferences.budgetMaxIls"),
        (room_request(photoIds=[]), "photoIds"),
        (room_request(photoIds=["not-a-uuid"]), "photoIds.0"),
        (room_request(photoIds=[room_request()["photoIds"][0]] * 2), "photoIds"),
    ],
)  # fmt: skip
def test_invalid_requests_name_the_field(data, path):
    assert path in errors_for(data)


def test_nine_photo_ids_are_rejected():
    ids = [f"7f1c1c52-8a4e-4a0c-9d0e-2b1f4f5a6b{i:02d}" for i in range(9)]
    assert "photoIds" in errors_for(room_request(photoIds=ids))


def test_no_budget_requires_null_budget():
    assert RoomRequestSerializer(data=with_prefs(noBudget=True, budgetMaxIls=None)).is_valid()


def test_unknown_dimensions_must_both_be_null_and_known_ones_both_present():
    assert "furniture.1" in errors_for(with_item(1, widthCm=80))  # dimsUnknown true with a value
    assert "furniture.0" in errors_for(with_item(0, depthCm=None))  # known but depth missing


def test_opening_must_fit_its_own_wall():
    # Left/right walls are as long as widthCm (380); top/bottom as long as lengthCm (450).
    door = {"id": "o1", "kind": "door", "wall": "left", "offsetCm": 300, "widthCm": 90}
    errors = errors_for(with_room(openings=[door]))
    assert "left wall" in errors["room.openings.0"][0]
    door["wall"] = "top"
    assert RoomRequestSerializer(data=with_room(openings=[door])).is_valid()


def test_overlapping_openings_on_a_wall_are_rejected_touching_ones_allowed():
    door = {"id": "o1", "kind": "door", "wall": "top", "offsetCm": 0, "widthCm": 100}
    window = {"id": "o2", "kind": "window", "wall": "top", "offsetCm": 99, "widthCm": 50}
    assert "overlaps" in errors_for(with_room(openings=[door, window]))["room.openings.1"][0]
    window["offsetCm"] = 100
    assert RoomRequestSerializer(data=with_room(openings=[door, window])).is_valid()
    window.update(offsetCm=50, wall="bottom")  # same offsets, different wall
    assert RoomRequestSerializer(data=with_room(openings=[door, window])).is_valid()


def test_duplicate_opening_ids_are_rejected():
    door = {"id": "o1", "kind": "door", "wall": "top", "offsetCm": 0, "widthCm": 90}
    other = {**door, "wall": "bottom"}
    assert "room.openings" in errors_for(with_room(openings=[door, other]))


# ---------- ConfirmRequest ----------


def test_confirm_request_shape():
    ok = ConfirmRequestSerializer(
        data={"confirmations": [], "answers": [{"questionId": "q-width-f2", "value": " 85 "}]}
    )
    assert ok.is_valid(), ok.errors
    assert ok.validated_data["answers"][0]["value"] == "85"


@pytest.mark.parametrize(
    "data",
    [
        {"answers": []},
        {"confirmations": [], "answers": [], "extra": True},
        {"confirmations": [], "answers": [{"questionId": "q", "value": ""}]},
        {"confirmations": [], "answers": [{"questionId": "q", "value": "1"},
                                          {"questionId": "q", "value": "2"}]},
        {"confirmations": [{"itemId": "d1", "status": "confirmed"},
                           {"itemId": "d1", "status": "rejected"}], "answers": []},
        {"confirmations": [{"itemId": "d1", "status": "maybe"}], "answers": []},
    ],
)  # fmt: skip
def test_invalid_confirm_requests(data):
    assert not ConfirmRequestSerializer(data=data).is_valid()
