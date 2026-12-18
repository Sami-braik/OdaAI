"""Preliminary RoomResult: truthful content and the frontend RoomResult shape.

Key sets mirror the live frontend interfaces in src/api/types.ts
(RoomResult, Plan, Opening, Recommendation, Warning, Understanding, FollowUpQuestion).
"""

import json

import pytest

from apps.analyses.domain.confirmation import apply_answers, normalize_confirmation
from apps.analyses.domain.result import build_result
from apps.analyses.domain.understanding import build_understanding
from apps.analyses.serializers import RoomRequestSerializer
from tests.room_samples import room_request

pytestmark = pytest.mark.unit

ROOM_RESULT_KEYS = {
    "analysisId", "problemSummary", "recommendations", "currentPlan", "proposedPlan",
    "comparison", "suggestions", "warnings",
}  # fmt: skip
PLAN_KEYS = {"lengthCm", "widthCm", "openings", "items"}
OPENING_KEYS = {"id", "kind", "wall", "offsetCm", "widthCm"}
UNDERSTANDING_BODY_KEYS = {"summary", "detectedItems", "questions"}


def result_for(data=None, answers=()):
    serializer = RoomRequestSerializer(data=data or room_request())
    assert serializer.is_valid(), serializer.errors
    request = serializer.snapshot()
    draft = build_understanding(request, photo_count=2)
    command = {"confirmations": [], "answers": [{"questionId": q, "value": v} for q, v in answers]}
    normalized = normalize_confirmation(command, detected_items=[], bindings=draft.bindings)
    return build_result("an-1", apply_answers(request, normalized, draft.bindings))


def test_room_result_shape_matches_frontend_types():
    result = json.loads(json.dumps(result_for(), ensure_ascii=False))  # survives JSON
    assert set(result) == ROOM_RESULT_KEYS
    assert result["analysisId"] == "an-1"
    assert isinstance(result["problemSummary"], str) and result["problemSummary"]
    for plan in (result["currentPlan"], result["proposedPlan"]):
        assert set(plan) == PLAN_KEYS
        assert all(set(o) == OPENING_KEYS for o in plan["openings"])
        assert plan["items"] == []
    for rec in result["recommendations"]:
        assert set(rec) == {"id", "title", "detail"} and all(
            isinstance(v, str) for v in rec.values()
        )
    for warning in result["warnings"]:
        assert set(warning) == {"id", "level", "text"} and warning["level"] in ("info", "warn")
    assert len({w["id"] for w in result["warnings"]}) == len(result["warnings"])
    assert len({r["id"] for r in result["recommendations"]}) == len(result["recommendations"])


def test_plans_use_the_real_room_and_openings_and_place_nothing():
    result = result_for()
    plan = result["proposedPlan"]
    assert (plan["lengthCm"], plan["widthCm"]) == (450, 380)
    assert [(o["id"], o["wall"], o["offsetCm"], o["widthCm"]) for o in plan["openings"]] == [
        ("o1", "bottom", 40, 90), ("o2", "left", 110, 140),
    ]  # fmt: skip
    assert result["currentPlan"]["openings"] == plan["openings"]
    assert result["currentPlan"]["openings"] is not plan["openings"]


def test_no_fabricated_products_comparisons_or_improvements():
    result = result_for()
    assert result["suggestions"] == [] and result["comparison"] == []
    ids = {w["id"] for w in result["warnings"]}
    assert {"w-preliminary", "w-no-products", "w-no-vision", "w-illustrative"} <= ids
    assert "لم نحسب بعد ترتيبًا مقترحًا" in result["problemSummary"]


def test_unknown_and_estimated_sizes_are_warned_about():
    unknown = {w["id"]: w for w in result_for()["warnings"]}
    assert "«كرسي منفرد»" in unknown["w-dims-unknown"]["text"]
    assert unknown["w-dims-unknown"]["level"] == "warn"
    answered = {
        w["id"]: w
        for w in result_for(answers=[("q-width-f2", "80"), ("q-depth-f2", "75")])["warnings"]
    }
    assert "w-dims-unknown" not in answered
    assert "«كرسي منفرد»" in answered["w-dims-estimated"]["text"]


def test_recommendations_are_grounded_in_the_input():
    recs = {r["id"]: r for r in result_for()["recommendations"]}
    assert set(recs) == {"r-measure", "r-walkway", "r-replace"}
    assert "الجدار السفلي بعرض 90 سم" in recs["r-walkway"]["detail"]
    assert "«طاولة وسط»" in recs["r-replace"]["detail"]


def test_oversized_piece_and_missing_height_warnings():
    data = room_request()
    data["furniture"][0].update(widthCm=500, depthCm=400)  # fits neither way in 450x380
    ids = {w["id"] for w in result_for(data)["warnings"]}
    assert {"w-oversize", "w-height"} <= ids
    data["furniture"][0].update(widthCm=400, depthCm=100)
    data["room"]["heightCm"] = 260
    ids = {w["id"] for w in result_for(data)["warnings"]}
    assert "w-oversize" not in ids and "w-height" not in ids


def test_understanding_body_shape():
    serializer = RoomRequestSerializer(data=room_request())
    assert serializer.is_valid()
    body = build_understanding(serializer.snapshot(), photo_count=2).body()
    assert set(body) == UNDERSTANDING_BODY_KEYS
    for question in body["questions"]:
        assert question["kind"] in ("number", "choice", "text")
        assert set(question) <= {"id", "text", "kind", "unit", "options"}
        assert ("options" in question) == (question["kind"] == "choice")
