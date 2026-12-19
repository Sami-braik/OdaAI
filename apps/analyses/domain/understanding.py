"""Deterministic understanding of a validated RoomRequest (no vision, no I/O).

Produces the frontend ``Understanding`` body (without ``analysisId``) plus the
server-side question bindings that say what each answer means and which values
are allowed. A validated vision report (S13) adds detected items, up to three
extra questions and visual summary sentences; without one, nothing is claimed
about the photos and the summary says why.
"""

from dataclasses import dataclass, field

from apps.analyses.domain import arabic, vision

MAX_QUESTIONS = 12
FURNITURE_SIDE_MAX = 1000
SEATS_MAX = 50
CENTER = "center"
UNDECIDED = "undecided"
TALL_TYPES = {"bookshelf", "cabinet"}

CENTER_LABEL = "في وسط الغرفة"
UNDECIDED_LABEL = "لم أقرر بعد"
WINDOW_ABSENT_LABEL = "لا توجد نافذة"
WINDOW_PRESENT_LABEL = "نعم، توجد نافذة"


@dataclass
class UnderstandingDraft:
    summary: str
    detected_items: list[dict]
    questions: list[dict] = field(default_factory=list)
    bindings: dict[str, dict] = field(default_factory=dict)

    def body(self) -> dict:
        return {
            "summary": self.summary,
            "detectedItems": self.detected_items,
            "questions": self.questions,
        }


def build_understanding(
    request: dict,
    *,
    photo_count: int,
    detected_items: list[dict] | None = None,
    vision_report: dict | None = None,
    vision_status: str = "",
) -> UnderstandingDraft:
    if vision_report is not None:
        detected_items = vision.detected_items(vision_report, request)
    draft = UnderstandingDraft(
        summary=_summary(request, photo_count, vision_report=vision_report, status=vision_status),
        detected_items=list(detected_items or []),
    )
    candidates = _candidate_questions(request)
    if vision_report is not None:
        if vision.window_seen(vision_report):
            candidates = [_window_from_photos(q, b) for q, b in candidates]
        issued = {question["id"]: binding for question, binding in candidates}
        candidates += vision.vision_questions(
            vision_report, request, issued, side_max=FURNITURE_SIDE_MAX
        )
    for question, binding in candidates[:MAX_QUESTIONS]:
        draft.questions.append(question)
        draft.bindings[question["id"]] = binding
    return draft


def _window_from_photos(question: dict, binding: dict) -> tuple[dict, dict]:
    if question["id"] != "q-window":
        return question, binding
    return {**question, "text": "تظهر نافذة في الصور لكنك لم تُدخلها. هل في الغرفة نافذة؟"}, binding


# ---------- questions ----------


def _number(qid: str, text: str, unit: str, binding: dict) -> tuple[dict, dict]:
    return {"id": qid, "text": text, "kind": "number", "unit": unit}, {"type": "number", **binding}


def _choice(qid: str, text: str, options: dict[str, str], binding: dict) -> tuple[dict, dict]:
    question = {"id": qid, "text": text, "kind": "choice", "options": list(options)}
    return question, {"type": "choice", "options": options, **binding}


def _text(qid: str, text: str, binding: dict) -> tuple[dict, dict]:
    return {"id": qid, "text": text, "kind": "text"}, {"type": "text", **binding}


def _wall_options(extra_label: str, extra_value: str) -> dict[str, str]:
    options = {label: wall for wall, label in arabic.WALL_LABELS.items()}
    options[extra_label] = extra_value
    return options


def _candidate_questions(request: dict) -> list[tuple[dict, dict]]:
    """Every question that could change the plan, most important first."""
    room, furniture, goal = request["room"], request["furniture"], request["goal"]
    found: list[tuple[dict, dict]] = []
    size = {"min": 0, "exclusive_min": True, "max": FURNITURE_SIDE_MAX}

    # 1. Unknown sizes: width and depth separately (one answer cannot fix both).
    for item in furniture:
        if item["dimsUnknown"]:
            target = {"target": item["id"], **size}
            found.append(_number(
                f"q-width-{item['id']}", f"كم عرض «{item['label']}» تقريبًا؟", "سم",
                {"kind": "furniture_width", **target},
            ))  # fmt: skip
            found.append(_number(
                f"q-depth-{item['id']}", f"كم عمق «{item['label']}» تقريبًا؟", "سم",
                {"kind": "furniture_depth", **target},
            ))  # fmt: skip

    # 2. Pieces that stay where they are: their current position is unknown.
    for item in furniture:
        if item["decision"] == "keep":
            found.append(_choice(
                f"q-wall-{item['id']}", f"أين توجد «{item['label']}» حاليًا؟",
                _wall_options(CENTER_LABEL, CENTER),
                {"kind": "furniture_wall", "target": item["id"]},
            ))  # fmt: skip

    # 3. No window entered: ask instead of assuming either way.
    if not any(o["kind"] == "window" for o in room["openings"]):
        found.append(_choice(
            "q-window", "لم تُدخل أي نافذة. هل في الغرفة نافذة؟",
            {WINDOW_ABSENT_LABEL: "absent", WINDOW_PRESENT_LABEL: "present"},
            {"kind": "window_presence"},
        ))  # fmt: skip

    # 4. Fixed elements entered without a wall.
    for element in room["fixedElements"]:
        if element["wall"] is None:
            found.append(_choice(
                f"q-fixed-wall-{element['id']}", f"على أي جدار يقع «{element['label']}»؟",
                _wall_options(CENTER_LABEL, CENTER),
                {"kind": "fixed_wall", "target": element["id"]},
            ))  # fmt: skip

    # 5. Ceiling height matters only for tall storage.
    wants_tall = goal == "reading_storage" or any(f["type"] in TALL_TYPES for f in furniture)
    if room["heightCm"] is None and wants_tall:
        found.append(_number(
            "q-height", "كم ارتفاع سقف الغرفة تقريبًا؟", "سم",
            {"kind": "room_height", "min": 200, "max": 600},
        ))  # fmt: skip

    # 6. One goal-specific question.
    if goal in ("more_seating", "family_guests"):
        found.append(_number(
            "q-seats", "كم شخصًا تريد أن يتسع له الجلوس عادةً؟", "أشخاص",
            {"kind": "seating_target", "min": 1, "max": SEATS_MAX, "integer": True},
        ))  # fmt: skip
    elif goal == "tv_focus" and not any(f["type"] == "tv_unit" for f in furniture):
        found.append(_choice(
            "q-tv-wall", "على أي جدار تفضّل وضع التلفاز؟",
            _wall_options(UNDECIDED_LABEL, UNDECIDED),
            {"kind": "tv_wall"},
        ))  # fmt: skip
    elif goal == "reading_storage":
        found.append(_text(
            "q-storage", "ما الذي تريد تخزينه أو ترتيبه في هذا الركن؟",
            {"kind": "storage_needs"},
        ))  # fmt: skip
    return found


# ---------- summary ----------


def _summary(request: dict, photo_count: int, *, vision_report: dict | None, status: str) -> str:
    room, furniture, prefs = request["room"], request["furniture"], request["preferences"]
    openings = room["openings"]
    doors = sum(1 for o in openings if o["kind"] == "door")
    windows = len(openings) - doors

    height = (
        f"وارتفاع {arabic.num(room['heightCm'])} سم"
        if room["heightCm"] is not None
        else "دون ارتفاع مُدخل"
    )
    sentences = [
        f"غرفة مستطيلة بطول {arabic.num(room['lengthCm'])} سم "
        f"وعرض {arabic.num(room['widthCm'])} سم، {height}."
    ]

    contents = [arabic.count(doors, arabic.DOORS)]
    contents.append(arabic.count(windows, arabic.WINDOWS) if windows else "دون نوافذ مُدخلة")
    if room["fixedElements"]:
        contents.append(arabic.count(len(room["fixedElements"]), arabic.FIXED))
    sentences.append(f"فيها {arabic.join_and(contents)}.")

    if furniture:
        by_decision = {
            d: sum(1 for f in furniture if f["decision"] == d) for d in ("keep", "move", "replace")
        }
        parts = []
        if by_decision["keep"]:
            parts.append(f"{arabic.count(by_decision['keep'], arabic.ITEMS)} للإبقاء في مكانها")
        if by_decision["move"]:
            parts.append(f"{arabic.count(by_decision['move'], arabic.ITEMS)} للنقل")
        if by_decision["replace"]:
            parts.append(f"{arabic.count(by_decision['replace'], arabic.ITEMS)} للاستبدال")
        sentences.append(
            f"أدخلت {arabic.count(len(furniture), arabic.PIECES_ACC)}: {arabic.join_and(parts)}."
        )
        unknown = [f["label"] for f in furniture if f["dimsUnknown"]]
        if unknown:
            sentences.append(f"أبعاد {arabic.quoted(unknown)} غير معروفة.")
    else:
        sentences.append("لم تُدخل أي قطع أثاث حالية.")

    goal = f"هدفك: {arabic.GOAL_LABELS[request['goal']]}"
    budget = (
        "دون حد للميزانية"
        if prefs["noBudget"]
        else f"والميزانية حتى {arabic.ils(prefs['budgetMaxIls'])}"
    )
    sentences.append(f"{goal}، {budget}.")

    if vision_report is not None:
        sentences.extend(vision.summary_sentences(vision_report))
    else:
        sentences.append(
            f"استلمنا {arabic.count(photo_count, arabic.PHOTOS_ACC)}، "
            f"لكن {vision.not_analysed_reason(status)}، "
            "فهذا الملخص مبني على المعلومات التي أدخلتها فقط."
        )
    return " ".join(sentences)
