"""ProductSuggestion JSON and Arabic texts for matched products.

Every value comes from the catalog record or the calculated layout. ``fits`` is
true only when the placement was verified with exact measurements: it is false
when the layout relies on estimated sizes of the user's furniture, on fixed
elements whose size and position are unknown, or on an unknown room height for
a tall product.
"""

from decimal import Decimal

from apps.analyses.domain import arabic
from apps.analyses.domain.geometry import WALLS, facing_wall
from apps.analyses.domain.layout import Placement
from apps.analyses.domain.matching import CatalogProduct, MatchResult, Need, Selection

# Accusative: used as the object of "لم نقترح ...".
NEED_LABELS = {
    "seating": "مقعدًا إضافيًا",
    "storage": "وحدة تخزين",
    "reading_seat": "كرسيًا للقراءة",
    "coffee_table": "طاولة وسط",
    "side_table": "طاولة جانبية",
    "tv_unit": "وحدة تلفاز",
}
TALL_UNVERIFIED_CM = 200  # above this a product needs a known room height


def need_label(need: Need) -> str:
    if need.kind == "replace":
        return f"بديلًا لـ«{need.replaces['label']}»"
    return NEED_LABELS[need.kind]


def price_number(value: Decimal) -> int | float:
    """Same JSON form as the catalog API: 1850.00 -> 1850, 1999.90 -> 1999.9."""
    return int(value) if value == value.to_integral_value() else float(value)


def product_json(product: CatalogProduct) -> dict:
    """The frontend Product shape, exactly as the catalog API returns it."""
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "imageUrl": product.image_url,
        "widthCm": product.width,
        "depthCm": product.depth,
        "heightCm": product.height,
        "priceIls": price_number(product.price),
        "oldPriceIls": None if product.old_price is None else price_number(product.old_price),
        "colors": list(product.colors),
        "availability": product.availability,
    }


def build_suggestions(match: MatchResult, confirmed: dict) -> list[dict]:
    return [_suggestion(s, match, confirmed) for s in match.selections]


def unverified_reasons(match: MatchResult, confirmed: dict, product: CatalogProduct) -> list[str]:
    reasons = []
    estimated = [
        p.piece.label
        for p in match.layout.placements
        if p.piece.size_source == "default" and not p.piece.is_new
    ]
    if estimated:
        reasons.append(f"أبعاد {arabic.quoted(estimated)} تقديرية")
    fixed = [e["label"] for e in confirmed["room"]["fixedElements"]]
    if fixed:
        reasons.append(f"لا نعرف مقاس {arabic.quoted(fixed)} ومكانه الدقيق")
    unlisted = [u["label"] for u in confirmed["answers"].get("unlisted", [])]
    if unlisted:
        reasons.append(f"لم يدخل {arabic.quoted(unlisted)} في الحساب")
    if confirmed["room"]["heightCm"] is None and product.height > TALL_UNVERIFIED_CM:
        reasons.append("لم تُدخل ارتفاع الغرفة")
    return reasons


def _suggestion(selection: Selection, match: MatchResult, confirmed: dict) -> dict:
    product = selection.product
    placement = match.layout.placement(selection.item_id)
    unverified = unverified_reasons(match, confirmed, product)
    return {
        "product": product_json(product),
        "reason": _reason(selection, match, confirmed, placement),
        "fits": not unverified,
        "fitNote": _fit_note(product, placement, match, unverified),
    }


def _reason(selection: Selection, match: MatchResult, confirmed: dict, placement) -> str:
    product, need = selection.product, selection.need
    prefs = confirmed["preferences"]
    goal = arabic.GOAL_LABELS[confirmed["goal"]]
    parts = []
    if need.kind == "replace":
        old = need.replaces
        parts.append(f"بديل لـ«{old['label']}» الذي اخترت استبداله.")
        if old["widthCm"] is not None and old["depthCm"] is not None:
            old_area, new_area = old["widthCm"] * old["depthCm"], product.footprint
            if new_area < old_area:
                parts.append(
                    f"قاعدته {arabic.num(product.width)}×{arabic.num(product.depth)} سم، أصغر من "
                    f"قطعتك ({arabic.num(old['widthCm'])}×{arabic.num(old['depthCm'])} سم) "
                    f"بنحو {_m2(old_area - new_area)} من مساحة الأرض."
                )
            elif new_area > old_area:
                parts.append(
                    f"قاعدته أكبر من قطعتك بنحو {_m2(new_area - old_area)}، "
                    "وتحققنا من أنها ما زالت تتسع."
                )
    elif need.kind == "seating":
        seats = product.seat_count or 1
        parts.append(f"يضيف {arabic.count(seats, arabic.SEATS_ACC)} لهدفك «{goal}».")
    elif need.kind == "storage":
        parts.append(f"لا توجد قطعة تخزين بين أثاثك، وهدفك «{goal}» يحتاج مكانًا للكتب والأغراض.")
    elif need.kind == "reading_seat":
        near = placement and _near_window(placement, match)
        parts.append(
            "لا يوجد كرسي منفرد بين أثاثك، وهذا مقعد مريح للقراءة"
            + ("، وضعناه قرب النافذة." if near else ".")
        )
    elif need.kind == "coffee_table":
        parts.append("لا توجد طاولة وسط بين أثاثك، وهي تخدم الجلسة عند استقبال الضيوف.")
    elif need.kind == "side_table":
        parts.append("طاولة صغيرة في متناول اليد بجانب مكان الجلوس.")
    elif need.kind == "tv_unit":
        parts.append(f"لا توجد وحدة تلفاز بين أثاثك، وهدفك «{goal}».")
        sofa = next((p for p in match.layout.placements if p.piece.type == "sofa"), None)
        if placement and sofa and sofa.wall and placement.wall == facing_wall(sofa.wall):
            parts.append(f"وضعناها مقابل «{sofa.piece.label}».")

    matched_styles = [s for s in prefs["styles"] if s in product.styles]
    if matched_styles:
        styles = "، ".join(arabic.STYLE_LABELS[s] for s in matched_styles)
        parts.append(f"يناسب الطابع الذي اخترته ({styles}).")
    wanted = {c.casefold() for c in prefs["colors"]}
    matched_colors = [c for c in product.colors if c.casefold() in wanted]
    if matched_colors:
        parts.append(f"متوفر بلون {'، '.join(matched_colors)} الذي تفضّله.")

    price = f"سعره {arabic.ils(product.price)}"
    if product.old_price is not None:
        price += f" بدل {arabic.ils(product.old_price)}"
    if match.budget is not None:
        price += (
            f"، ومجموع كل المنتجات المقترحة {arabic.ils(match.total)} "
            f"ضمن ميزانيتك {arabic.ils(match.budget)}"
        )
    parts.append(price + ".")
    if product.availability == "made_to_order":
        parts.append("يُصنع حسب الطلب، لذلك قد يحتاج وقتًا إضافيًا قبل التوصيل.")
    return " ".join(parts)


def _fit_note(product: CatalogProduct, placement: Placement | None, match, unverified) -> str:
    size = (
        f"{arabic.num(product.width)}×{arabic.num(product.depth)}×{arabic.num(product.height)} سم"
    )
    if placement is None:  # cannot happen for a selection; kept defensive
        return f"مقاسه {size}."
    where = (
        f"بمحاذاة {arabic.WALL_LABELS[placement.wall]}"
        if placement.wall in WALLS
        else "في وسط الغرفة"
    )
    rotated = "، بعد تدويره" if placement.rect.w != product.width else ""
    floor = match.layout.score.floor if match.layout.score else None
    note = (
        f"مقاسه {size}. وضعناه في المخطط {where}{rotated} مع كل قطعك ومع المنتجات الأخرى المقترحة، "
        "دون تداخل ودون سد مدخل الباب"
    )
    if floor:
        note += f"، ويبقى نحو {_m2(floor.accessible_area)} من الأرض يمكن الوصول إليها من الباب"
    note += "."
    if unverified:
        note += f" لكن لا يمكننا ضمان المقاس لأن {' و'.join(unverified)}؛ تحقق قبل الشراء."
    return note


def _near_window(placement: Placement, match) -> bool:
    return any(placement.rect.gap(zone) <= 100 for _, zone in match.layout.window_zones)


def _m2(cm2: float) -> str:
    return f"{cm2 / 10000:.2f}".rstrip("0").rstrip(".") + " م²"
