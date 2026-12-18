"""Confirmation normalisation, hashing and answer application (pure)."""

import copy

import pytest

from apps.analyses.domain.confirmation import (
    ConfirmationError,
    apply_answers,
    confirmation_hash,
    normalize_confirmation,
)
from apps.analyses.domain.understanding import build_understanding
from apps.analyses.serializers import RoomRequestSerializer
from tests.room_samples import room_request

pytestmark = pytest.mark.unit


@pytest.fixture
def issued():
    data = room_request(goal="reading_storage")
    data["room"]["openings"] = [o for o in data["room"]["openings"] if o["kind"] == "door"]
    serializer = RoomRequestSerializer(data=data)
    assert serializer.is_valid(), serializer.errors
    request = serializer.snapshot()
    draft = build_understanding(request, photo_count=1)
    return request, draft


def normalize(draft, answers=(), confirmations=(), detected=None):
    command = {
        "confirmations": [{"itemId": i, "status": s} for i, s in confirmations],
        "answers": [{"questionId": q, "value": v} for q, v in answers],
    }
    return normalize_confirmation(
        command, detected_items=detected if detected is not None else draft.detected_items,
        bindings=draft.bindings,
    )  # fmt: skip


def test_no_answers_is_valid(issued):
    _, draft = issued
    assert normalize(draft) == {"confirmations": {}, "answers": {}}


def test_numbers_accept_arabic_digits_and_decimal_separator(issued):
    _, draft = issued
    result = normalize(draft, [("q-width-f2", "٨٥"), ("q-depth-f2", "٧٠٫٥"), ("q-height", "2,60")])
    assert result["answers"] == {"q-depth-f2": 70.5, "q-height": 260, "q-width-f2": 85}


@pytest.mark.parametrize(
    ("question", "value", "message"),
    [
        ("q-width-f2", "abc", "Enter a number."),
        ("q-width-f2", "0", "greater than 0"),
        ("q-width-f2", "-4", "greater than 0"),
        ("q-width-f2", "1001", "at most 1000"),
        ("q-width-f2", "NaN", "Enter a number."),
        ("q-height", "150", "at least 200"),
        ("q-window", "ربما", "offered options"),
        ("q-wall-f3", "top", "offered options"),
    ],
)
def test_invalid_answer_values(issued, question, value, message):
    _, draft = issued
    with pytest.raises(ConfirmationError, match=message) as exc:
        normalize(draft, [(question, value)])
    assert exc.value.field == "answers.0.value"


def test_unknown_question_and_item_ids(issued):
    _, draft = issued
    with pytest.raises(ConfirmationError, match="Unknown question") as exc:
        normalize(draft, [("q-width-f9", "10")])
    assert exc.value.field == "answers.0.questionId"
    with pytest.raises(ConfirmationError, match="Unknown detected item"):
        normalize(draft, confirmations=[("d1", "confirmed")])


def test_low_confidence_items_need_a_decision(issued):
    _, draft = issued
    detected = [{"id": "d1", "label": "x", "note": "y", "confidence": "low"},
                {"id": "d2", "label": "x", "note": "y", "confidence": "high"}]  # fmt: skip
    with pytest.raises(ConfirmationError, match="d1"):
        normalize(draft, detected=detected)
    result = normalize(draft, confirmations=[("d1", "rejected")], detected=detected)
    assert result["confirmations"] == {"d1": "rejected"}


def test_choices_map_to_internal_values(issued):
    _, draft = issued
    result = normalize(draft, [("q-window", "نعم، توجد نافذة"), ("q-wall-f3", "الجدار الأيمن")])
    assert result["answers"] == {"q-wall-f3": "right", "q-window": "present"}


def test_hash_ignores_order_and_whitespace(issued):
    _, draft = issued
    a = normalize(draft, [("q-width-f2", "85"), ("q-height", "260")])
    b = normalize(draft, [("q-height", " ٢٦٠ "), ("q-width-f2", "85.0")])
    assert confirmation_hash(a) == confirmation_hash(b)
    c = normalize(draft, [("q-width-f2", "86")])
    assert confirmation_hash(a) != confirmation_hash(c)


def test_apply_answers_preserves_the_original_request(issued):
    request, draft = issued
    original = copy.deepcopy(request)
    normalized = normalize(draft, [
        ("q-width-f2", "85"), ("q-wall-f3", "في وسط الغرفة"), ("q-height", "260"),
        ("q-window", "نعم، توجد نافذة"), ("q-storage", "كتب وألعاب"),
    ])  # fmt: skip
    confirmed = apply_answers(request, normalized, draft.bindings)
    assert request == original
    chair = next(f for f in confirmed["furniture"] if f["id"] == "f2")
    assert (chair["widthCm"], chair["widthSource"]) == (85, "answered")
    assert (chair["depthCm"], chair["depthSource"]) == (None, "unknown")
    assert chair["dimsUnknown"] is True  # width alone does not make the size known
    sofa = next(f for f in confirmed["furniture"] if f["id"] == "f1")
    assert (sofa["widthSource"], sofa["currentWall"]) == ("entered", None)
    tv = next(f for f in confirmed["furniture"] if f["id"] == "f3")
    assert tv["currentWall"] == "center"
    assert (confirmed["room"]["heightCm"], confirmed["room"]["heightSource"]) == (260, "answered")
    assert confirmed["answers"]["windowReported"] is True
    assert confirmed["answers"]["storageNeeds"] == "كتب وألعاب"
