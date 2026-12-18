"""Preliminary RoomResult built only from confirmed user information.

This is the rules-only milestone: no layout engine, product matching or vision
has run, so the result says so. Plans carry the real room size and openings
with no furniture placements, comparison and suggestions are empty, and Arabic
warnings explain what is missing. Later engines replace ``build_result``
without changing the response shape.
"""

from apps.analyses.domain import arabic

ENGINE_VERSION = "rules-preliminary-1"


def build_result(analysis_id: str, confirmed: dict, *, visual_analysis: bool = False) -> dict:
    room = confirmed["room"]
    openings = [
        {key: opening[key] for key in ("id", "kind", "wall", "offsetCm", "widthCm")}
        for opening in room["openings"]
    ]
    plan = {
        "lengthCm": room["lengthCm"],
        "widthCm": room["widthCm"],
        "openings": openings,
        "items": [],
    }
    return {
        "analysisId": analysis_id,
        "problemSummary": _problem_summary(confirmed),
        "recommendations": _recommendations(confirmed),
        "currentPlan": plan,
        "proposedPlan": {**plan, "openings": [dict(o) for o in openings], "items": []},
        "comparison": [],
        "suggestions": [],
        "warnings": _warnings(confirmed, visual_analysis=visual_analysis),
    }


def _problem_summary(confirmed: dict) -> str:
    room, usage = confirmed["room"], confirmed["usage"]
    goal = arabic.GOAL_LABELS[confirmed["goal"]]
    parts = [
        f"هدفك «{goal}» في غرفة بطول {arabic.num(room['lengthCm'])} سم "
        f"وعرض {arabic.num(room['widthCm'])} سم."
    ]
    needs = []
    if usage["keepWalkway"]:
        needs.append("إبقاء ممر حر من الباب")
    if usage["hasKids"]:
        needs.append("مراعاة وجود أطفال")
    if usage["receivesGuests"]:
        needs.append("استقبال الضيوف")
    seats = confirmed["answers"]["seatsTarget"]
    if seats:
        needs.append(f"جلوسًا يتسع لـ{arabic.count(seats, arabic.PEOPLE_GEN)}")
    if needs:
        parts.append(f"طلبت أيضًا {arabic.join_and(needs)}.")
    parts.append(
        "هذه نتيجة أولية مبنية على معلوماتك فقط: لم نحسب بعد ترتيبًا مقترحًا للأثاث "
        "ولم نختر منتجات، لذلك لا نعرض مقارنة قبل وبعد."
    )
    return " ".join(parts)


def _recommendations(confirmed: dict) -> list[dict]:
    furniture, room = confirmed["furniture"], confirmed["room"]
    recs = []
    unknown = [f["label"] for f in furniture if f["dimsUnknown"]]
    if unknown:
        recs.append({
            "id": "r-measure",
            "title": "قِس القطع غير المعروفة",
            "detail": f"قِس الأبعاد الناقصة لـ{arabic.quoted(unknown)} بالسنتيمتر، "
            "فالترتيب الدقيق يحتاج قياسات حقيقية.",
        })  # fmt: skip
    doors = [o for o in room["openings"] if o["kind"] == "door"]
    if confirmed["usage"]["keepWalkway"] and doors:
        where = arabic.join_and([
            f"{arabic.WALL_LABELS[d['wall']]} بعرض {arabic.num(d['widthCm'])} سم" for d in doors
        ])  # fmt: skip
        recs.append({
            "id": "r-walkway",
            "title": "أبقِ مدخل الغرفة حرًا",
            "detail": f"طلبت إبقاء ممر حر. الباب على {where}، "
            "فتجنّب وضع قطع ثابتة أمامه أو في مسار فتحه.",
        })  # fmt: skip
    replace = [f["label"] for f in furniture if f["decision"] == "replace"]
    if replace:
        recs.append({
            "id": "r-replace",
            "title": "القطع التي تريد استبدالها",
            "detail": f"اخترت استبدال {arabic.quoted(replace)}. "
            "سنقترح بدائل من كتالوج أوضة عندما تتوفر مطابقة المنتجات.",
        })  # fmt: skip
    return recs


def _warnings(confirmed: dict, *, visual_analysis: bool) -> list[dict]:
    room, furniture, answers = confirmed["room"], confirmed["furniture"], confirmed["answers"]
    unknown = [f["label"] for f in furniture if f["dimsUnknown"]]
    answered = [
        f["label"]
        for f in furniture
        if not f["dimsUnknown"] and "answered" in (f["widthSource"], f["depthSource"])
    ]
    too_big = [f["label"] for f in furniture if not f["dimsUnknown"] and not _fits(f, room)]
    window_unplaced = answers["windowReported"] and not any(
        o["kind"] == "window" for o in room["openings"]
    )
    unplaced = [
        e["label"] for e in room["fixedElements"] if e["wall"] is None and not e.get("inCenter")
    ]

    # (condition, id, level, Arabic text); kept in display order.
    candidates = [
        (True, "w-preliminary", "warn",
         "هذه نتيجة أولية: لم نحسب بعد أماكن للأثاث، لذلك يعرض المخطط حدود الغرفة "
         "وأبوابها ونوافذها فقط."),
        (True, "w-no-products", "info",
         "اقتراح منتجات من كتالوج أوضة غير متاح بعد في هذه المرحلة، لذلك لا تظهر منتجات مقترحة."),
        (not visual_analysis, "w-no-vision", "info",
         "لم نحلل الصور بصريًا؛ اعتمدنا فقط على المعلومات التي أدخلتها."),
        (bool(unknown), "w-dims-unknown", "warn",
         f"أبعاد {arabic.quoted(unknown)} ما زالت غير معروفة كاملة، "
         "فلا يمكن التحقق من ملاءمتها للمساحة."),
        (bool(answered), "w-dims-estimated", "info",
         f"أبعاد {arabic.quoted(answered)} تقديرية كما أجبت، فتعامل معها كقياس تقريبي."),
        (bool(too_big), "w-oversize", "warn",
         f"أبعاد {arabic.quoted(too_big)} أكبر من مساحة الغرفة المُدخلة بأي اتجاه. "
         "راجع القياسات."),
        (room["heightCm"] is None, "w-height", "info",
         "لم تُدخل ارتفاع الغرفة، فلا يمكن التحقق من القطع العالية."),
        (window_unplaced, "w-window", "info",
         "ذكرت أن في الغرفة نافذة لم تُدخل مكانها. أضفها في خطوة الغرفة حتى نأخذها بالحسبان."),
        (bool(unplaced), "w-fixed-unplaced", "info",
         f"مكان {arabic.quoted(unplaced)} غير محدد، فلن نعتمد عليه في الحساب."),
        (True, "w-illustrative", "info",
         "أي مخطط نعرضه توضيحي وليس تصميمًا هندسيًا معتمدًا."),
    ]  # fmt: skip
    return [
        {"id": warning_id, "level": level, "text": text}
        for condition, warning_id, level, text in candidates
        if condition
    ]


def _fits(item: dict, room: dict) -> bool:
    """Axis-aligned footprint fits the room at 0 or 90 degrees (plain arithmetic)."""
    w, d, length, width = item["widthCm"], item["depthCm"], room["lengthCm"], room["widthCm"]
    return (w <= length and d <= width) or (d <= length and w <= width)
