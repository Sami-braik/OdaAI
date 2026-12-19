"""RoomResult from confirmed user information, the layout engine and catalog matching.

- proposedPlan: coordinates calculated by the layout engine for the user's
  furniture plus the matched catalog products (``kind: "new"`` with ``productId``);
  a replaced piece is left out of the proposed floor and named in the texts.
- currentPlan: the room outline and openings only. The original positions of
  the pieces are not known (no measured anchors; photos give only relative
  observations), so no current arrangement is drawn and the comparison labels
  every current value unknown.
- suggestions: exactly the matched products drawn in proposedPlan, validated
  together in one layout and within the budget.
- Visual findings (S13) the user accepted are linked to calculated facts of the
  proposed layout; they never change geometry, products or numbers.
Customer-facing text is Arabic and describes only calculated or entered facts.
"""

from collections.abc import Sequence

from apps.analyses.domain import arabic, scoring, vision
from apps.analyses.domain.geometry import WALLS, distance
from apps.analyses.domain.layout import TALL_TYPES, LayoutConfig, LayoutResult
from apps.analyses.domain.matching import CatalogProduct, MatchResult, match_products
from apps.analyses.domain.suggestions import build_suggestions, need_label

ENGINE_VERSION = "layout-match-1"
UNKNOWN = "غير معروف"


def build_result(
    analysis_id: str,
    confirmed: dict,
    *,
    visual_analysis: bool = False,
    config: LayoutConfig | None = None,
    catalog: Sequence[CatalogProduct] = (),
    oda_supplier: str | None = None,
    vision_report: dict | None = None,
    vision_status: str = "",
) -> dict:
    config = config or LayoutConfig()
    findings = vision.visual_findings(vision_report, confirmed.get("confirmations", {}), confirmed)
    if findings["unlisted"]:
        # Confirmed but unmeasured objects: reported and they make fits unverified,
        # but they never enter the layout.
        answers = confirmed["answers"]
        confirmed = {
            **confirmed,
            "answers": {**answers, "unlisted": answers.get("unlisted", []) + findings["unlisted"]},
        }
    visual_analysis = visual_analysis or vision_report is not None
    match = match_products(
        confirmed, list(catalog), oda_supplier=oda_supplier, layout_config=config
    )
    layout = match.layout
    room = confirmed["room"]
    openings = [
        {key: opening[key] for key in ("id", "kind", "wall", "offsetCm", "widthCm")}
        for opening in room["openings"]
    ]
    outline = {"lengthCm": room["lengthCm"], "widthCm": room["widthCm"]}
    return {
        "analysisId": analysis_id,
        "problemSummary": _problem_summary(confirmed, layout, match, findings),
        "recommendations": _recommendations(confirmed, layout, config, match)
        + _visual_recommendations(confirmed, layout, config, findings),
        "currentPlan": {**outline, "openings": openings, "items": []},
        "proposedPlan": {
            **outline,
            "openings": [dict(o) for o in openings],
            "items": _plan_items(layout),
        },
        "comparison": _comparison(layout),
        "suggestions": build_suggestions(match, confirmed),
        "warnings": _warnings(
            confirmed,
            layout,
            config,
            match,
            visual_analysis=visual_analysis,
            vision_status=vision_status,
            findings=findings,
        ),
    }


def _n(value: float) -> int | float:
    """JSON number for the plan: integral values as int, others to 0.1 cm."""
    rounded = round(value, 1)
    return int(rounded) if float(rounded).is_integer() else rounded


def _plan_items(layout: LayoutResult) -> list[dict]:
    items = []
    for p in layout.placements:
        item = {
            "id": p.piece.id,
            "label": p.piece.label,
            # The original position is unknown, so nothing claims to be in place:
            # "kept" marks a piece the user keeps (on its confirmed wall when known).
            "kind": "new" if p.piece.is_new else "kept" if p.piece.decision == "keep" else "moved",
            "xCm": _n(p.rect.x),
            "yCm": _n(p.rect.y),
            "widthCm": _n(p.rect.w),
            "depthCm": _n(p.rect.d),
            "approximate": p.piece.approximate,
        }
        if p.piece.is_new:
            item["productId"] = p.piece.product_id
        items.append(item)
    return items


def _area_m2(cm2: float) -> str:
    return f"{cm2 / 10000:.1f}".rstrip("0").rstrip(".") + " م²"


def _comparison(layout: LayoutResult) -> list[dict]:
    """Proposed-plan metrics only; current values are unknown (no original positions)."""
    if not layout.placements or layout.score is None:
        return []
    floor, narrowest = layout.score.floor, layout.score.narrowest
    side = arabic.num(int(floor.largest_open_square))
    rows = [
        {"label": "مدخل الباب", "current": UNKNOWN, "proposed": "حر"},
        {
            "label": "المساحة التي يمكن الوصول إليها من الباب",
            "current": UNKNOWN,
            "proposed": f"{_area_m2(floor.accessible_area)} "
            f"من {_area_m2(floor.free_area)} غير مشغولة",
        },
        {"label": "أكبر مربع خالٍ من الأثاث", "current": UNKNOWN, "proposed": f"{side}×{side} سم"},
    ]
    if narrowest:
        rows.append({
            "label": "أضيق فراغ بين القطع أو بينها وبين الجدار",
            "current": UNKNOWN,
            "proposed": f"{arabic.num(_n(narrowest.width))} سم",
        })  # fmt: skip
    return rows


# ---------- summary ----------


def _problem_summary(
    confirmed: dict, layout: LayoutResult, match: MatchResult, findings: dict
) -> str:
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

    own = [p for p in layout.placements if not p.piece.is_new]
    total = len(own) + len(layout.unplaced)
    if total == 0:
        parts.append("لم تُدخل قطع أثاث، فلا يوجد ترتيب لحسابه.")
    elif not own:
        parts.append("لم نجد ترتيبًا صالحًا لأي قطعة دون تداخل أو سد للباب.")
    else:
        placed = len(own)
        which = "كل قطعك" if placed == total else f"{placed} من {total} قطع"
        parts.append(
            f"حسبنا ترتيبًا مقترحًا يضع {which} داخل الغرفة دون تداخل، "
            "مع إبقاء المساحة أمام الباب خالية."
        )
    seen = list(dict.fromkeys(vision.PROBLEMS[p["type"]] for p in findings["problems"]))
    if seen:
        parts.append(f"وفي صورك لاحظنا ما يشير إلى: {'، و'.join(seen)}.")
    parts.append(_products_sentence(match))
    return " ".join(parts)


def _visual_recommendations(
    confirmed: dict, layout: LayoutResult, config: LayoutConfig, findings: dict
) -> list[dict]:
    """Each accepted visual problem next to what the calculated layout does about it."""
    own = [p for p in layout.placements if not p.piece.is_new]
    if not findings["problems"] or not own:
        return []
    types = {p["type"] for p in findings["problems"]}
    label = lambda group: "، و".join(vision.PROBLEMS[t] for t in group if t in types)  # noqa: E731
    walkway = arabic.num(int(config.walkway_cm))
    sentences = []
    door_types = ("entrance_obstruction", "blocked_path")
    if types & set(door_types) and layout.door_zones:
        sentences.append(
            f"لاحظنا {label(door_types)}؛ في الترتيب المقترح تبقى منطقة بعمق "
            f"{arabic.num(int(config.door_clearance_cm))} سم أمام الباب خالية من الأثاث."
        )
    if "window_blocked" in types and layout.window_zones:
        blocking = [
            p.piece.label
            for p in layout.placements
            if (p.piece.type in TALL_TYPES or (p.piece.height or 0) >= config.tall_cm)
            and any(p.rect.overlaps(zone) for _, zone in layout.window_zones)
        ]
        sentences.append(
            f"لاحظنا {label(['window_blocked'])}؛ "
            + (
                f"ما زالت {arabic.quoted(blocking)} أمام النافذة في المخطط لعدم وجود مكان أنسب."
                if blocking
                else "في الترتيب المقترح لا تقف أي مكتبة أو خزانة أمام النافذة."
            )
        )
    space_types = (
        "crowded_area",
        "oversized_furniture",
        "poor_arrangement",
        "unused_area",
        "other",
    )
    if types & set(space_types):
        area = layout.score.floor.accessible_area / 10_000
        sentences.append(
            f"لاحظنا {label(space_types)}؛ في الترتيب المقترح يبقى نحو "
            f"{arabic.num(round(area, 1))} م² من الأرض يمكن الوصول إليها من الباب "
            f"بممر عرضه {walkway} سم على الأقل."
        )
    if not sentences:
        return []
    return [{"id": "r-visual", "title": "ما لاحظناه في الصور", "detail": " ".join(sentences)}]


def _products_sentence(match: MatchResult) -> str:
    if match.selections:
        count = arabic.count(len(match.selections), arabic.PRODUCTS_ACC)
        return (
            f"واخترنا {count} من كتالوج أوضة بمجموع {arabic.ils(match.total)}، "
            "تتسع كلها معًا في المخطط المقترح."
        )
    return {
        "not_needed": "قطعك الحالية تغطي هدفك بعد إعادة ترتيبها، فلا نقترح شراء شيء.",
        "budget": "لم نجد منتجات مناسبة ضمن ميزانيتك.",
        "space": "لا توجد مساحة كافية لإضافة منتجات دون تداخل أو سد الباب أو تضييق الحركة.",
        "info": "لم نتمكن من التحقق من مكان لمنتجات جديدة لأن أبعاد بعض قطعك تقديرية.",
        "no_catalog": "لا توجد حاليًا في الكتالوج منتجات تناسب ما تحتاجه الغرفة وتفضيلاتك.",
    }[match.status]


# ---------- recommendations ----------


def _wall(wall: str | None) -> str:
    return arabic.WALL_LABELS[wall] if wall in WALLS else "وسط الغرفة"


def _recommendations(
    confirmed: dict, layout: LayoutResult, config: LayoutConfig, match: MatchResult
) -> list[dict]:
    recs: list[dict] = []
    by_type = {}
    for p in layout.placements:
        by_type.setdefault(p.piece.type, p)
    sofa, tv, table = by_type.get("sofa"), by_type.get("tv_unit"), by_type.get("coffee_table")

    if sofa and sofa.wall:
        detail = f"ضعها بمحاذاة {_wall(sofa.wall)} ليبقى وسط الغرفة مفتوحًا للحركة."
        viewing = scoring.viewing_distance(sofa, tv) if tv else None
        if viewing is not None:
            detail = (
                f"ضعها على {_wall(sofa.wall)} مقابل «{tv.piece.label}» على {_wall(tv.wall)}؛ "
                "المسافة الحرة بين مقدمة الكنبة ومقدمة وحدة التلفاز "
                f"نحو {arabic.num(round(viewing))} سم."
            )
        recs.append({
            "id": f"r-place-{sofa.piece.id}",
            "title": f"«{sofa.piece.label}» على الجدار",
            "detail": detail,
        })  # fmt: skip
    if sofa and table and sofa.wall and scoring.coffee_in_front(sofa, table.rect):
        gap = arabic.num(round(scoring.front_gap(sofa, table.rect)))
        recs.append({
            "id": "r-coffee-gap",
            "title": "طاولة الوسط أمام الكنبة",
            "detail": f"ضع «{table.piece.label}» أمام «{sofa.piece.label}» مع ترك نحو {gap} سم "
            "بين مقدمة الكنبة وحافة الطاولة؛ مسافة لمدّ الرجلين والوصول إلى الطاولة، وليست ممرًا.",
        })  # fmt: skip
    seats = [p for p in layout.placements if p.piece.type in ("sofa", "armchair")]
    for side in (p for p in layout.placements if p.piece.type == "side_table"):
        seat = scoring.side_seat(side.rect, seats)
        if seat:
            recs.append({
                "id": f"r-side-{side.piece.id}",
                "title": f"«{side.piece.label}» بجانب مكان الجلوس",
                "detail": f"ضع «{side.piece.label}» ملاصقة لجانب «{seat.piece.label}» "
                "لتكون في متناول اليد دون أن تعترض الحركة أمامها.",
            })  # fmt: skip
    if sofa and sofa.wall:
        hi = config.seat_group_cm[1]
        for chair in (p for p in layout.placements if p.piece.type == "armchair"):
            dist = distance(chair.rect.center, sofa.rect.center)
            if scoring.chair_out_in_room(sofa, chair.rect) and dist <= hi:
                recs.append({
                    "id": f"r-seat-{chair.piece.id}",
                    "title": f"«{chair.piece.label}» ضمن الجلسة",
                    "detail": f"ضع «{chair.piece.label}» أمام جانب «{sofa.piece.label}» "
                    "لا على الجدار نفسه، فيبعد مركزه عن مركز الكنبة نحو "
                    f"{arabic.num(round(dist))} سم ويكوّنان جلسة واحدة.",
                })  # fmt: skip
    if layout.door_zones and layout.placements:
        door = next(o for o in confirmed["room"]["openings"] if o["kind"] == "door")
        zone = layout.door_zones[0]
        recs.append({
            "id": "r-entrance",
            "title": "أبقِ مدخل الغرفة حرًا",
            "detail": f"حجزنا مساحة {arabic.num(round(zone.w))}×{arabic.num(round(zone.d))} سم "
            f"أمام الباب على {_wall(door['wall'])} ولم نضع فيها أي قطعة.",
        })  # fmt: skip
    if layout.score and layout.placements:
        floor = layout.score.floor
        recs.append({
            "id": "r-movement",
            "title": "مساحة الحركة",
            "detail": f"من أصل {_area_m2(floor.free_area)} غير مشغولة بالأثاث، "
            "يمكن لشخص يدخل من الباب أن يصل إلى نحو "
            f"{_area_m2(floor.accessible_area)} عبر ممرات لا يقل عرضها عن "
            f"{arabic.num(int(config.walkway_cm))} سم. "
            "المساحة غير المشغولة نفسها لا تتغير بتغيير الترتيب.",
        })  # fmt: skip
    for item in layout.unplaced:
        p = item.piece
        size = f"{arabic.num(p.width)}×{arabic.num(p.depth)} سم"
        reason = {
            "oversize": f"أبعادها ({size}) أكبر من الغرفة بأي اتجاه.",
            "no_space": f"لم نجد لها ({size}) مكانًا دون أن تسد الباب أو تتداخل مع قطع أخرى. "
            "فكّر بقطعة أصغر أو بالاستغناء عنها.",
            "anchor_conflict": f"طلبت إبقاءها على {_wall(p.anchor)}، ولم نجد لها ({size}) "
            "مكانًا هناك دون سد الباب أو التداخل مع قطع أخرى.",
        }[item.reason]
        recs.append({"id": f"r-unplaced-{p.id}", "title": f"لم نضع «{p.label}»", "detail": reason})
    estimated = [p.piece.label for p in layout.placements if p.piece.size_source == "default"]
    estimated += [u.piece.label for u in layout.unplaced if u.piece.size_source == "default"]
    if estimated:
        recs.append({
            "id": "r-measure",
            "title": "قِس القطع غير المعروفة",
            "detail": f"قِس الأبعاد الناقصة لـ{arabic.quoted(estimated)} بالسنتيمتر، "
            "فالترتيب الدقيق يحتاج قياسات حقيقية.",
        })  # fmt: skip
    for selection in (s for s in match.selections if s.need.kind == "replace"):
        old = selection.need.replaces["label"]
        recs.append({
            "id": f"r-replace-{selection.need.replaces['id']}",
            "title": f"استبدال «{old}»",
            "detail": f"في المخطط المقترح أزلنا «{old}» ووضعنا مكانها «{selection.product.name}» "
            "من كتالوج أوضة؛ أعدنا حساب الترتيب كله بعد الاستبدال.",
        })  # fmt: skip
    if match.selections:
        detail = f"مجموع أسعار المنتجات المقترحة {arabic.ils(match.total)}"
        if match.budget is not None:
            detail += (
                f" من ميزانيتك {arabic.ils(match.budget)}، "
                f"ويبقى منها {arabic.ils(match.remaining)}."
            )
        else:
            detail += "، ولم تحدد ميزانية."
        recs.append({"id": "r-budget", "title": "الميزانية", "detail": detail})
    return recs


# ---------- warnings ----------


def _no_vision_text(status: str) -> str:
    if status in (vision.NO_CONSENT, vision.THROTTLED) or status in vision.CALLED:
        return f"{vision.not_analysed_reason(status)}؛ اعتمدنا فقط على المعلومات التي أدخلتها."
    return "لم نحلل الصور بصريًا؛ اعتمدنا فقط على المعلومات التي أدخلتها."


def _unmet_text(unmet, match: MatchResult) -> str:
    label = need_label(unmet.need)
    if unmet.reason == "budget":
        left = arabic.ils(match.remaining) if match.remaining is not None else ""
        return (
            f"لم نقترح {label} لأن أرخص خيار مناسب في الكتالوج سعره {arabic.ils(unmet.cheapest)} "
            f"والمتبقي من ميزانيتك {left}."
        )
    if unmet.reason == "space":
        return (
            f"لم نقترح {label} لأن أي خيار مناسب من الكتالوج لا يتسع مع قطعك "
            "دون تداخل أو سد الباب أو تضييق الحركة."
        )
    return f"لم نقترح {label} لعدم وجود منتج مناسب في الكتالوج لأبعاد غرفتك وتفضيلاتك."


def _warnings(
    confirmed: dict,
    layout: LayoutResult,
    config: LayoutConfig,
    match: MatchResult,
    *,
    visual_analysis: bool,
    vision_status: str = "",
    findings: dict | None = None,
) -> list[dict]:
    room, answers = confirmed["room"], confirmed["answers"]
    placed = layout.placements
    labels = arabic.quoted
    findings = findings or {"problems": [], "conflicts": []}
    conflicts = list(dict.fromkeys(vision.CONFLICTS[c["type"]] for c in findings["conflicts"]))
    unlisted = [u["label"] for u in answers.get("unlisted", [])]
    unmet = " ".join(dict.fromkeys(_unmet_text(u, match) for u in match.unmet))  # no repeats
    estimated_layout = match.status == "info"
    default_sized = [p.piece for p in placed if p.piece.size_source == "default"]
    answered = [p.piece.label for p in placed if p.piece.size_source == "answered"]
    unplaced = [u.piece.label for u in layout.unplaced]
    keep_wall = [p.piece for p in placed if p.piece.decision == "keep" and p.piece.anchor]
    keep_guess = [
        p.piece.label for p in placed if p.piece.decision == "keep" and not p.piece.anchor
    ]
    retained = [p.piece.label for p in placed if p.piece.decision == "replace"]
    tall_at_window = [
        p.piece.label
        for p in placed
        if p.piece.type in TALL_TYPES and any(p.rect.overlaps(z) for _, z in layout.window_zones)
    ]
    floor = layout.score.floor if layout.score else None
    unreachable = _area_m2(layout.score.isolated_area) if floor else ""
    names = {p.piece.id: p.piece.label for p in placed}
    narrow = "، ".join(
        f"{arabic.num(_n(g.width))} سم بين «{names[g.first]}» و"
        + (f"«{names[g.second]}»" if g.second in names else _wall(g.second.removeprefix("wall:")))
        for g in (layout.score.narrow_gaps if layout.score and placed else ())
    )
    window_unplaced = answers["windowReported"] and not any(
        o["kind"] == "window" for o in room["openings"]
    )
    fixed = [e["label"] for e in room["fixedElements"]]
    sizes = "، ".join(
        f"«{p.label}» {arabic.num(p.width)}×{arabic.num(p.depth)} سم" for p in default_sized
    )

    # (condition, id, level, Arabic text); kept in display order.
    candidates = [
        (not confirmed["furniture"], "w-no-furniture", "info",
         "لم تُدخل قطع أثاث، لذلك يعرض المخطط حدود الغرفة وأبوابها ونوافذها فقط."),
        (bool(unplaced), "w-unplaced", "warn",
         f"لم نتمكن من وضع {labels(unplaced)} في المخطط؛ السبب موضح في التوصيات."),
        (bool(placed), "w-current-unknown", "info",
         "لا نعرف أماكن قطعك الحالية، لذلك يعرض «الوضع الحالي» حدود الغرفة فقط، "
         "والمقارنة تبيّن قيم الترتيب المقترح فقط."),
        (bool(default_sized), "w-dims-default", "warn",
         f"استخدمنا مقاسًا شائعًا تقريبيًا لأن الأبعاد غير معروفة كاملة: {sizes}. "
         "رسمناها بإطار متقطع؛ تحقق من القياس قبل الاعتماد على المخطط."),
        (bool(answered), "w-dims-estimated", "info",
         f"أبعاد {labels(answered)} تقديرية كما أجبت، فتعامل معها كقياس تقريبي."),
        (bool(keep_wall), "w-keep-position", "info",
         f"أبقينا {labels([p.label for p in keep_wall])} على الجدار الذي ذكرته، "
         "لكن مكانها الدقيق على الجدار تقديري."),
        (bool(keep_guess), "w-keep-inferred", "info",
         f"لا نعرف مكان {labels(keep_guess)} الحالي، "
         "فاقترحنا لها مكانًا قد لا يطابق مكانها الفعلي."),
        (bool(retained), "w-replace-retained", "info",
         f"أبقينا {labels(retained)} في المخطط لأننا لم نجد بديلًا مناسبًا يتسع ضمن ميزانيتك."),
        (bool(tall_at_window), "w-window-tall", "warn",
         f"{labels(tall_at_window)} أمام نافذة؛ قد تحجب الضوء إن كانت عالية."),
        (bool(narrow), "w-narrow-gaps", "info",
         f"في المخطط فراغات أضيق من ممر مريح ({arabic.num(int(config.walkway_cm))} سم): {narrow}. "
         "لا تصلح للمرور، ويمكن تقليلها بإلصاق القطعة بالجدار أو بإبعادها قليلًا."),
        (bool(floor) and bool(placed) and layout.score.isolated_area >= 2500, "w-walkway", "warn",
         f"نحو {unreachable} من المساحة غير المشغولة لا يمكن الوصول إليها من الباب "
         f"بممر عرضه {arabic.num(int(config.walkway_cm))} سم."),
        (bool(fixed), "w-fixed-unchecked", "info",
         f"لم نتحقق من تعارض الترتيب المقترح مع {labels(fixed)} "
         "لأن الأبعاد والمكان الدقيق غير معروفة."),
        (match.status == "not_needed" and bool(confirmed["furniture"]), "w-no-purchase", "info",
         "لا نقترح شراء منتجات: قطعك الحالية تغطي هدفك بعد إعادة ترتيبها."),
        (bool(unmet), "w-products-unmet", "info", unmet),
        (estimated_layout, "w-products-info", "warn",
         "لا يمكننا التحقق من مكان لمنتجات جديدة لأن أبعاد بعض قطعك تقديرية؛ "
         "قِسها ثم أعد التحليل."),
        (not visual_analysis, "w-no-vision", "info", _no_vision_text(vision_status)),
        (visual_analysis, "w-vision", "info",
         "ملاحظات الصور تقديرية وتصف الغرفة فقط؛ المقاسات والمواضع في المخطط محسوبة "
         "من المعلومات التي أدخلتها."),
        (bool(conflicts), "w-vision-conflicts", "warn",
         f"أكّدت اختلافًا بين الصور وما أدخلته: {'، '.join(conflicts)}. اعتمدنا في الحساب على "
         "ما أدخلته؛ صحّحه وأعد التحليل إن لزم."),
        (bool(unlisted), "w-unlisted", "warn",
         f"أكّدت وجود {labels(unlisted)} في الغرفة، لكن مقاسها ومكانها غير مُدخلين فلم تدخل "
         "في حساب المخطط؛ أضفها مع مقاسها في خطوة الأثاث أو الغرفة ثم أعد التحليل قبل شراء "
         "أي منتج."),
        (room["heightCm"] is None, "w-height", "info",
         "لم تُدخل ارتفاع الغرفة، فلا يمكن التحقق من القطع العالية."),
        (window_unplaced, "w-window", "info",
         "ذكرت أن في الغرفة نافذة لم تُدخل مكانها. أضفها في خطوة الغرفة حتى نأخذها بالحسبان."),
        (True, "w-illustrative", "info",
         "المخطط توضيحي وليس تصميمًا هندسيًا معتمدًا؛ عرض الممرات "
         f"({arabic.num(int(config.walkway_cm))} سم) ومساحة الباب "
         "تفضيلات تصميم وليست معايير بناء."),
    ]  # fmt: skip
    return [
        {"id": warning_id, "level": level, "text": text}
        for condition, warning_id, level, text in candidates
        if condition
    ]
