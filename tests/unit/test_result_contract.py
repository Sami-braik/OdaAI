"""RoomResult with a calculated layout: truthful content and the frontend RoomResult shape.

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
ITEM_KEYS = {"id", "label", "kind", "xCm", "yCm", "widthCm", "depthCm", "approximate"}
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
    assert result["currentPlan"]["items"] == []  # original positions are unknown
    for item in result["proposedPlan"]["items"]:
        assert set(item) == ITEM_KEYS
        assert item["kind"] in ("kept", "moved")
        assert isinstance(item["approximate"], bool)
        assert all(isinstance(item[k], (int, float)) for k in ("xCm", "yCm", "widthCm", "depthCm"))
    for row in result["comparison"]:
        assert set(row) == {"label", "current", "proposed"}
    for rec in result["recommendations"]:
        assert set(rec) == {"id", "title", "detail"} and all(
            isinstance(v, str) for v in rec.values()
        )
    for warning in result["warnings"]:
        assert set(warning) == {"id", "level", "text"} and warning["level"] in ("info", "warn")
    assert len({w["id"] for w in result["warnings"]}) == len(result["warnings"])
    assert len({r["id"] for r in result["recommendations"]}) == len(result["recommendations"])


def test_plans_use_the_real_room_and_openings():
    result = result_for()
    plan = result["proposedPlan"]
    assert (plan["lengthCm"], plan["widthCm"]) == (450, 380)
    assert [(o["id"], o["wall"], o["offsetCm"], o["widthCm"]) for o in plan["openings"]] == [
        ("o1", "bottom", 40, 90), ("o2", "left", 110, 140),
    ]  # fmt: skip
    assert result["currentPlan"]["openings"] == plan["openings"]
    assert result["currentPlan"]["openings"] is not plan["openings"]


def test_proposed_items_are_inside_the_room_without_overlap_or_blocked_door():
    items = result_for()["proposedPlan"]["items"]
    assert [i["id"] for i in items] == ["f1", "f2", "f3", "f4"]  # every piece, input order
    rects = [(i["xCm"], i["yCm"], i["xCm"] + i["widthCm"], i["yCm"] + i["depthCm"]) for i in items]
    door = (40, 290, 130, 380)  # 90 cm deep zone in front of the bottom door
    for x1, y1, x2, y2 in rects:
        assert 0 <= x1 and 0 <= y1 and x2 <= 450 and y2 <= 380
        assert not (x1 < door[2] and door[0] < x2 and y1 < door[3] and door[1] < y2)
    for i, a in enumerate(rects):
        for b in rects[i + 1 :]:
            assert not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])
    sizes = {i["id"]: {i["widthCm"], i["depthCm"]} for i in items}
    assert sizes["f1"] == {230, 95} and sizes["f4"] == {120, 65}  # entered sizes, maybe rotated


def test_no_fabricated_products_current_layout_or_improvements():
    result = result_for()
    assert result["suggestions"] == []
    assert all(row["current"] == "غير معروف" for row in result["comparison"])
    ids = {w["id"] for w in result["warnings"]}
    # No catalog given: nothing is suggested and the unmet needs are explained.
    assert {"w-products-unmet", "w-no-vision", "w-illustrative", "w-current-unknown"} <= ids
    assert "w-no-products" not in ids
    assert "w-preliminary" not in ids
    assert "لم نحسب بعد" not in result["problemSummary"]
    assert "حسبنا ترتيبًا مقترحًا يضع كل قطعك" in result["problemSummary"]
    text = json.dumps(result, ensure_ascii=False)
    assert "زادت المساحة" not in text and "في مكانها الأصلي" not in text


def test_unknown_and_estimated_sizes_are_marked_approximate_and_warned():
    result = result_for()
    item = next(i for i in result["proposedPlan"]["items"] if i["id"] == "f2")
    assert item["approximate"] is True and {item["widthCm"], item["depthCm"]} == {80}
    warnings = {w["id"]: w for w in result["warnings"]}
    assert "«كرسي منفرد» 80×80 سم" in warnings["w-dims-default"]["text"]
    assert warnings["w-dims-default"]["level"] == "warn"
    answered = result_for(answers=[("q-width-f2", "70"), ("q-depth-f2", "75")])
    warnings = {w["id"]: w for w in answered["warnings"]}
    assert "w-dims-default" not in warnings
    assert "«كرسي منفرد»" in warnings["w-dims-estimated"]["text"]
    item = next(i for i in answered["proposedPlan"]["items"] if i["id"] == "f2")
    assert item["approximate"] is True and {item["widthCm"], item["depthCm"]} == {70, 75}
    entered = next(i for i in answered["proposedPlan"]["items"] if i["id"] == "f1")
    assert entered["approximate"] is False


def test_recommendations_are_grounded_in_the_layout():
    recs = {r["id"]: r for r in result_for()["recommendations"]}
    assert {"r-entrance", "r-movement", "r-measure"} <= set(recs)
    assert "90×90 سم أمام الباب على الجدار السفلي" in recs["r-entrance"]["detail"]
    retained = {w["id"]: w["text"] for w in result_for()["warnings"]}["w-replace-retained"]
    assert "«طاولة وسط»" in retained


def test_keep_on_a_confirmed_wall_stays_on_that_wall():
    result = result_for(answers=[("q-wall-f3", "الجدار الأيمن")])
    tv = next(i for i in result["proposedPlan"]["items"] if i["id"] == "f3")
    assert tv["kind"] == "kept" and tv["xCm"] + tv["widthCm"] == 450
    ids = {w["id"] for w in result["warnings"]}
    assert "w-keep-position" in ids and "w-keep-inferred" not in ids


def test_oversized_piece_is_reported_not_dropped():
    data = room_request()
    data["furniture"][0].update(widthCm=500, depthCm=400)  # fits neither way in 450x380
    result = result_for(data)
    assert "f1" not in {i["id"] for i in result["proposedPlan"]["items"]}
    warnings = {w["id"]: w for w in result["warnings"]}
    assert "«كنبة»" in warnings["w-unplaced"]["text"] and "w-height" in warnings
    recs = {r["id"]: r for r in result["recommendations"]}
    assert "أكبر من الغرفة" in recs["r-unplaced-f1"]["detail"]
    assert "3 من 4 قطع" in result["problemSummary"]
    data["furniture"][0].update(widthCm=400, depthCm=100)
    data["room"]["heightCm"] = 260
    ids = {w["id"] for w in result_for(data)["warnings"]}
    assert "w-unplaced" not in ids and "w-height" not in ids


def test_understanding_body_shape():
    serializer = RoomRequestSerializer(data=room_request())
    assert serializer.is_valid()
    body = build_understanding(serializer.snapshot(), photo_count=2).body()
    assert set(body) == UNDERSTANDING_BODY_KEYS
    for question in body["questions"]:
        assert question["kind"] in ("number", "choice", "text")
        assert set(question) <= {"id", "text", "kind", "unit", "options"}
        assert ("options" in question) == (question["kind"] == "choice")


def test_metric_texts_describe_what_was_calculated():
    result = result_for()
    recs = {r["id"]: r["detail"] for r in result["recommendations"]}
    items = {i["id"]: i for i in result["proposedPlan"]["items"]}
    sofa, table = items["f1"], items["f4"]
    # Edge to edge: front of the sofa to the near edge of the table.
    gap = (
        sofa["yCm"] - (table["yCm"] + table["depthCm"])
        if sofa["yCm"] > table["yCm"]
        else (table["yCm"] - (sofa["yCm"] + sofa["depthCm"]))
    )
    assert 40 <= gap <= 50
    assert f"نحو {gap:g} سم بين مقدمة الكنبة وحافة الطاولة" in recs["r-coffee-gap"]
    assert "وليست ممرًا" in recs["r-coffee-gap"]  # legroom is not presented as a walkway
    assert "مقدمة الكنبة ومقدمة وحدة التلفاز" in recs["r-place-f1"]
    assert "غير مشغولة" in recs["r-movement"] and "لا تتغير بتغيير الترتيب" in recs["r-movement"]
    rows = {r["label"]: r for r in result["comparison"]}
    accessible = rows["المساحة التي يمكن الوصول إليها من الباب"]["proposed"]
    assert accessible.endswith("م² غير مشغولة") and " من " in accessible


def test_tv_is_called_opposite_only_when_it_faces_the_sofa():
    from apps.analyses.domain import result as result_module
    from apps.analyses.domain.geometry import Rect
    from apps.analyses.domain.layout import Piece, Placement

    def place(pid, ptype, rect, wall):
        piece = Piece(pid, pid, ptype, "move", rect.w, rect.d, False, "entered", None)
        return Placement(piece, rect, wall)

    sofa = place("s", "sofa", Rect(115, 0, 220, 90), "top")
    side_tv = place("t", "tv_unit", Rect(410, 100, 40, 150), "right")
    from apps.analyses.domain.layout import generate_layout

    layout_input = {
        "room": {"lengthCm": 450, "widthCm": 380, "heightCm": None, "openings": [],
                 "fixedElements": []},
        "furniture": [], "goal": "more_space",
        "usage": {"hasKids": False, "receivesGuests": False, "keepWalkway": True, "notes": ""},
        "answers": {"windowReported": None, "preferredTvWall": None, "seatsTarget": None,
                    "storageNeeds": None},
    }  # fmt: skip
    layout = generate_layout(layout_input)
    layout.placements = [sofa, side_tv]
    confirmed = {"room": {"openings": []}, "furniture": []}
    match = result_module.match_products(
        {**layout_input, "preferences": {"noBudget": True, "budgetMaxIls": None, "odaOnly": True,
                                         "styles": [], "colors": [], "avoid": ""}},
        [], oda_supplier="oda",
    )  # fmt: skip
    recs = result_module._recommendations(confirmed, layout, result_module.LayoutConfig(), match)
    detail = next(r["detail"] for r in recs if r["id"] == "r-place-s")
    assert "مقابل" not in detail
