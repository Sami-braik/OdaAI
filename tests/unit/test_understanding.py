"""Rule-based understanding: summary, questions and bindings (pure)."""

import pytest

from apps.analyses.domain import arabic
from apps.analyses.domain.understanding import MAX_QUESTIONS, build_understanding
from apps.analyses.serializers import RoomRequestSerializer
from tests.room_samples import room_request

pytestmark = pytest.mark.unit


def understand(data: dict | None = None, photo_count: int = 2):
    serializer = RoomRequestSerializer(data=data or room_request())
    assert serializer.is_valid(), serializer.errors
    return build_understanding(serializer.snapshot(), photo_count=photo_count)


def ids(draft) -> list[str]:
    return [q["id"] for q in draft.questions]


def test_no_detected_items_without_vision():
    assert understand().detected_items == []
    assert understand().body()["detectedItems"] == []


def test_sample_questions_are_relevant_and_stable():
    draft = understand()
    assert ids(draft) == ["q-width-f2", "q-depth-f2", "q-wall-f3", "q-seats"]
    assert ids(understand()) == ids(draft)  # deterministic
    assert set(draft.bindings) == set(ids(draft))


def test_unknown_size_asks_width_and_depth_as_numbers_in_cm():
    width, depth = understand().questions[:2]
    assert width == {
        "id": "q-width-f2",
        "text": "كم عرض «كرسي منفرد» تقريبًا؟",
        "kind": "number",
        "unit": "سم",
    }
    assert depth["text"] == "كم عمق «كرسي منفرد» تقريبًا؟"


def test_no_size_questions_when_all_sizes_are_known():
    data = room_request()
    data["furniture"] = [f for f in data["furniture"] if not f["dimsUnknown"]]
    assert not any(q.startswith(("q-width", "q-depth")) for q in ids(understand(data)))


def test_keep_items_ask_for_their_wall_with_frontend_wall_labels():
    question = next(q for q in understand().questions if q["id"] == "q-wall-f3")
    assert question["kind"] == "choice"
    assert question["options"] == [*arabic.WALL_LABELS.values(), "في وسط الغرفة"]
    binding = understand().bindings["q-wall-f3"]
    assert binding["options"]["الجدار العلوي"] == "top" and binding["target"] == "f3"


def test_window_question_only_when_no_window_entered():
    assert "q-window" not in ids(understand())
    data = room_request()
    data["room"]["openings"] = [o for o in data["room"]["openings"] if o["kind"] == "door"]
    question = next(q for q in understand(data).questions if q["id"] == "q-window")
    assert question["options"] == ["لا توجد نافذة", "نعم، توجد نافذة"]


def test_fixed_element_without_wall_is_asked_about():
    data = room_request()
    data["room"]["fixedElements"].append({"id": "x2", "label": "مدفأة", "wall": None})
    assert "q-fixed-wall-x2" in ids(understand(data))
    assert "q-fixed-wall-x1" not in ids(understand(data))  # x1 already has a wall


def test_height_asked_only_when_missing_and_relevant():
    assert "q-height" not in ids(understand())  # no tall furniture, not a storage goal
    data = room_request(goal="reading_storage")
    assert "q-height" in ids(understand(data))
    data["room"]["heightCm"] = 260
    assert "q-height" not in ids(understand(data))


@pytest.mark.parametrize(
    ("goal", "expected", "kind"),
    [
        ("more_seating", "q-seats", "number"),
        ("family_guests", "q-seats", "number"),
        ("tv_focus", None, None),  # the sample already has a TV unit
        ("reading_storage", "q-storage", "text"),
        ("more_space", None, None),
    ],
)
def test_goal_questions(goal, expected, kind):
    draft = understand(room_request(goal=goal))
    goal_ids = [q for q in draft.questions if q["id"] in ("q-seats", "q-tv-wall", "q-storage")]
    if expected is None:
        assert goal_ids == []
    else:
        assert [(q["id"], q["kind"]) for q in goal_ids] == [(expected, kind)]


def test_tv_wall_question_when_no_tv_unit():
    data = room_request(goal="tv_focus")
    data["furniture"] = [f for f in data["furniture"] if f["type"] != "tv_unit"]
    assert "q-tv-wall" in ids(understand(data))


def test_question_count_is_capped():
    furniture = [
        {"id": f"u{i}", "type": "other", "label": f"قطعة {i}", "widthCm": None, "depthCm": None,
         "dimsUnknown": True, "decision": "keep"}
        for i in range(10)
    ]  # fmt: skip
    draft = understand(room_request(furniture=furniture))
    assert len(draft.questions) == MAX_QUESTIONS
    assert len(set(ids(draft))) == MAX_QUESTIONS


def test_summary_uses_only_entered_facts_and_says_no_visual_analysis():
    summary = understand().summary
    assert "بطول 450 سم وعرض 380 سم" in summary
    assert "دون ارتفاع مُدخل" in summary
    assert "باب واحد ونافذة واحدة وعنصر ثابت واحد" in summary
    assert "أدخلت 4 قطع أثاث" in summary
    assert "أبعاد «كرسي منفرد» غير معروفة" in summary
    assert "غرفة للعائلة والضيوف" in summary and "₪2,000" in summary
    assert "استلمنا صورتين" in summary and "لم يُجرَ أي تحليل بصري" in summary


def test_summary_for_empty_furniture_and_no_budget():
    data = room_request(furniture=[])
    data["preferences"].update(noBudget=True, budgetMaxIls=None)
    summary = understand(data, photo_count=1).summary
    assert "لم تُدخل أي قطع أثاث" in summary
    assert "دون حد للميزانية" in summary
    assert "استلمنا صورة واحدة" in summary


@pytest.mark.parametrize(
    ("n", "text"),
    [(1, "باب واحد"), (2, "بابان"), (3, "3 أبواب"), (10, "10 أبواب"), (11, "11 بابًا")],
)
def test_arabic_counting(n, text):
    assert arabic.count(n, arabic.DOORS) == text
