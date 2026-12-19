"""Deterministic product matching against the layout engine (pure Python, no I/O).

1. ``identify_needs`` lists what the room actually lacks: a replacement for every
   piece marked "replace", plus goal-specific functions that no existing piece
   covers (e.g. storage for reading_storage when there is no bookshelf or cabinet).
   Pieces marked keep or move are always rearranged, never bought again; when the
   existing furniture covers the goal, there are no needs and nothing is bought.
2. ``eligible`` filters catalog products: purchasable (not out of stock), real
   dimensions and prices, supplier preference, room height, and the user's "avoid".
3. For each need in order, a bounded shortlist of products within the remaining
   budget is scored on everything known before placement, then each is placed by
   ``generate_layout`` together with all furniture and every product already
   chosen. A product is accepted only if it is placed, every piece that was
   placed before is still placed, and access from the door does not get worse
   beyond a small tolerance. The best accepted product is committed (budget and
   layout updated) before the next need, so the final set fits *together*.
   Trials use the same layout search as the baseline, so a product is never
   rejected because a weaker search rearranged the existing furniture worse.
4. The layout of the last accepted product is the final, jointly validated layout.
   At most ``max_trial_layouts`` trial layouts run per result.

Score (each part in [0, 1], weights in MatchConfig):
need 35% (type relevance; compactness for replacements), space 30% (the layout
score with the product), budget 15% (share of the remaining budget left, or
relative price without a budget), style 10% and color 10% (1.0 when the user chose
no preference, so nobody is penalised for not choosing).
"""

import copy
from dataclasses import dataclass, field
from decimal import Decimal

from apps.analyses.domain.geometry import Room
from apps.analyses.domain.layout import LayoutConfig, LayoutResult, generate_layout

SEATING = {"armchair": 1.0, "sofa": 0.8, "other": 0.7}  # "other" only with a seat count
STORAGE = {"bookshelf": 1.0, "cabinet": 0.9}


@dataclass(frozen=True)
class CatalogProduct:
    id: str
    sku: str
    name: str
    category: str
    furniture_type: str
    width: int
    depth: int
    height: int
    price: Decimal
    old_price: Decimal | None
    colors: tuple[str, ...]
    styles: tuple[str, ...]
    availability: str
    seat_count: int | None
    image_url: str | None
    supplier: str

    @property
    def footprint(self) -> int:
        return self.width * self.depth


@dataclass(frozen=True)
class MatchConfig:
    weights: dict = field(
        default_factory=lambda: {
            "need": 0.35,
            "space": 0.30,
            "budget": 0.15,
            "style": 0.10,
            "color": 0.10,
        }
    )
    max_suggestions: int = 3
    shortlist_per_need: int = 3  # bounded: at most this many layouts per need
    min_score: float = 0.5  # below this a product is not worth recommending
    movement_tolerance: float = 0.05  # allowed drop in the share of reachable floor
    isolated_tolerance_cm2: float = 2500  # allowed growth of floor cut off from the door
    max_trial_layouts: int = 9  # hard cap on layout runs for one result (time bound)


@dataclass(frozen=True)
class Need:
    id: str
    kind: str  # replace, seating, storage, reading_seat, coffee_table, side_table, tv_unit
    types: dict  # furniture type -> relevance in [0, 1]
    replaces: dict | None = None  # the user's furniture item to be replaced


@dataclass(frozen=True)
class Unmet:
    need: Need
    reason: str  # budget, space, no_catalog, low_score
    cheapest: Decimal | None = None  # cheapest suitable product, for budget reasons


@dataclass(frozen=True)
class Selection:
    product: CatalogProduct
    need: Need
    item_id: str  # id of the product's piece in the layout and the plan
    score: float
    components: dict


@dataclass
class MatchResult:
    selections: list[Selection]
    layout: LayoutResult
    baseline: LayoutResult
    needs: list[Need]
    unmet: list[Unmet]
    status: str  # selected, not_needed, budget, space, no_catalog, info
    total: Decimal
    budget: Decimal | None

    @property
    def remaining(self) -> Decimal | None:
        return None if self.budget is None else self.budget - self.total


# ---------- needs ----------


def identify_needs(confirmed: dict) -> list[Need]:
    furniture = confirmed["furniture"]
    present = [f["type"] for f in furniture]  # replaced pieces keep their function
    has = present.count
    needs = [
        Need(f"replace-{f['id']}", "replace", {f["type"]: 1.0}, f)
        for f in furniture
        if f["decision"] == "replace"
    ]
    seating = dict(SEATING)
    if has("sofa"):
        seating.pop("sofa")  # a second sofa is rarely what a living room needs
    goal = confirmed["goal"]
    if goal == "more_seating":
        needs += [Need("seating-1", "seating", seating), Need("seating-2", "seating", seating)]
    elif goal == "family_guests":
        if not (has("sofa") and has("armchair") >= 2):
            needs.append(Need("seating-1", "seating", seating))
        if not has("coffee_table"):
            needs.append(Need("coffee-table", "coffee_table", {"coffee_table": 1.0}))
    elif goal == "tv_focus":
        if not has("tv_unit"):
            needs.append(Need("tv-unit", "tv_unit", {"tv_unit": 1.0}))
        if not (has("sofa") or has("armchair")):
            needs.append(Need("seating-1", "seating", seating))
    elif goal == "reading_storage":
        if not (has("bookshelf") or has("cabinet")):
            needs.append(Need("storage", "storage", dict(STORAGE)))
        if not has("armchair"):
            needs.append(Need("reading-seat", "reading_seat", {"armchair": 1.0}))
        if not has("side_table"):
            needs.append(Need("side-table", "side_table", {"side_table": 1.0}))
    # more_space: rearranging is the answer; only replacements are considered.
    return needs


# ---------- filtering and scoring ----------


def eligible(product: CatalogProduct, confirmed: dict, *, oda_supplier: str) -> bool:
    prefs = confirmed["preferences"]
    if product.availability == "out_of_stock":
        return False
    if product.width <= 0 or product.depth <= 0 or product.height <= 0 or product.price < 0:
        return False
    if prefs["odaOnly"] and product.supplier != oda_supplier:
        return False
    height = confirmed["room"]["heightCm"]
    if height is not None and product.height > height:
        return False
    room = Room(confirmed["room"]["lengthCm"], confirmed["room"]["widthCm"])
    if not room.fits(product.width, product.depth):
        return False
    return not _avoided(product, prefs.get("avoid", ""))


def _avoided(product: CatalogProduct, avoid: str) -> bool:
    """The user's "avoid" text names this product's category, name or one of its colors."""
    text = avoid.casefold().strip()
    if not text:
        return False
    names = [product.category, product.name, *product.colors]
    return any(name.casefold() in text for name in names if name.strip())


def style_score(product: CatalogProduct, styles: list[str]) -> float:
    if not styles:
        return 1.0  # no preference: neutral for every product
    if not product.styles:
        return 0.5  # unknown
    return 1.0 if set(product.styles) & set(styles) else 0.0


def color_score(product: CatalogProduct, colors: list[str]) -> float:
    if not colors:
        return 1.0  # no preference: neutral for every product
    if not product.colors:
        return 0.5
    wanted = [c.casefold() for c in colors]
    have = [c.casefold() for c in product.colors]
    if set(wanted) & set(have):
        return 1.0
    if any(w in h or h in w for w in wanted for h in have):
        return 0.75  # e.g. "رمادي" and "رمادي فاتح"
    return 0.0


def budget_score(price: Decimal, remaining: Decimal | None, top_price: Decimal) -> float:
    if remaining is None:  # no budget: mildly prefer the lower price among candidates
        return 1.0 - 0.5 * float(price / top_price) if top_price > 0 else 1.0
    if remaining <= 0:
        return 0.0
    return max(0.0, 1.0 - float(price / remaining))


def need_score(product: CatalogProduct, need: Need, confirmed: dict) -> float | None:
    """Relevance of the product for the need; None when it must not be used for it."""
    relevance = need.types.get(product.furniture_type)
    if relevance is None:
        return None
    if product.furniture_type == "other" and need.kind == "seating" and not product.seat_count:
        return None
    if need.kind != "replace":
        return relevance
    old = need.replaces
    if old["widthCm"] is None or old["depthCm"] is None:
        return 0.7  # compactness unknown
    old_area = old["widthCm"] * old["depthCm"]
    if confirmed["goal"] == "more_space" and product.footprint > old_area:
        return None  # a larger replacement cannot serve "more space"
    saving = (old_area - product.footprint) / old_area
    return min(1.0, 0.7 + max(-0.3, saving) * 1.5)


# ---------- search ----------


def match_products(
    confirmed: dict,
    catalog: list[CatalogProduct],
    *,
    oda_supplier: str,
    layout_config: LayoutConfig | None = None,
    config: MatchConfig | None = None,
) -> MatchResult:
    config = config or MatchConfig()
    layout_config = layout_config or LayoutConfig()
    prefs = confirmed["preferences"]
    budget = None if prefs["noBudget"] else Decimal(str(prefs["budgetMaxIls"]))
    baseline = generate_layout(confirmed, layout_config)
    needs = identify_needs(confirmed)
    if not needs:
        return MatchResult([], baseline, baseline, needs, [], "not_needed", Decimal(0), budget)

    pool = sorted(
        (p for p in catalog if eligible(p, confirmed, oda_supplier=oda_supplier)),
        key=lambda p: p.sku,
    )
    current = copy.deepcopy(confirmed)
    current_layout = baseline
    selections: list[Selection] = []
    unmet: list[Unmet] = []
    total = Decimal(0)
    trials = 0

    for need in needs:
        if len(selections) == config.max_suggestions:
            break
        chosen = {s.product.id for s in selections}
        typed = [
            (p, n)
            for p in pool
            if p.id not in chosen and (n := need_score(p, need, confirmed)) is not None
        ]
        if not typed:
            unmet.append(Unmet(need, "no_catalog"))
            continue
        remaining = None if budget is None else budget - total
        affordable = [(p, n) for p, n in typed if remaining is None or p.price <= remaining]
        if not affordable:
            unmet.append(Unmet(need, "budget", min(p.price for p, _ in typed)))
            continue
        top_price = max(p.price for p, _ in affordable)

        def prelim(pair, remaining=remaining, top_price=top_price):
            product, relevance = pair
            parts = {
                "need": relevance,
                "budget": budget_score(product.price, remaining, top_price),
                "style": style_score(product, prefs["styles"]),
                "color": color_score(product, prefs["colors"]),
            }
            weights = {k: config.weights[k] for k in parts}
            return sum(weights[k] * parts[k] for k in parts) / sum(weights.values()), parts

        shortlist = sorted(
            affordable, key=lambda pair: (-round(prelim(pair)[0], 6), pair[0].price, pair[0].sku)
        )[: config.shortlist_per_need]

        best = None
        for product, relevance in shortlist:
            if trials == config.max_trial_layouts:
                break
            trials += 1
            item_id = f"new-{product.id}"
            trial = _with_product(current, product, item_id, need)
            layout = generate_layout(trial, layout_config)
            if not _acceptable(layout, current_layout, item_id, need, config):
                continue
            _, parts = prelim((product, relevance))
            parts = {**parts, "space": layout.score.total if layout.score else 0.0}
            score = sum(config.weights[k] * parts[k] for k in parts) / sum(config.weights.values())
            key = (round(score, 6), -product.price, product.sku)
            if best is None or key > best[0]:
                best = (key, product, item_id, trial, layout, score, parts)
        if best is None:
            unmet.append(Unmet(need, "space"))
            continue
        _, product, item_id, trial, layout, score, parts = best
        if score < config.min_score:
            unmet.append(Unmet(need, "low_score"))
            continue
        selections.append(Selection(product, need, item_id, score, parts))
        current, current_layout, total = trial, layout, total + product.price

    status = _status(selections, unmet, current_layout)
    return MatchResult(selections, current_layout, baseline, needs, unmet, status, total, budget)


def _with_product(confirmed: dict, product: CatalogProduct, item_id: str, need: Need) -> dict:
    trial = copy.deepcopy(confirmed)
    if need.replaces is not None:
        trial["furniture"] = [f for f in trial["furniture"] if f["id"] != need.replaces["id"]]
    trial["furniture"].append(
        {
            "id": item_id,
            "type": product.furniture_type,
            "label": product.name,
            "widthCm": product.width,
            "depthCm": product.depth,
            "heightCm": product.height,
            "dimsUnknown": False,
            "decision": "new",
            "productId": product.id,
        }
    )
    return trial


def _acceptable(layout: LayoutResult, before: LayoutResult, item_id: str, need, config) -> bool:
    placed = {p.piece.id for p in layout.placements}
    if item_id not in placed:
        return False
    required = {p.piece.id for p in before.placements}
    if need.replaces is not None:
        required.discard(need.replaces["id"])
    if not required <= placed:
        return False  # never drop a piece that was placed before
    if layout.score is None or before.score is None:
        return True
    movement, previous = layout.score.components["movement"], before.score.components["movement"]
    if movement < previous - config.movement_tolerance:
        return False
    return layout.score.isolated_area <= before.score.isolated_area + config.isolated_tolerance_cm2


def _status(selections, unmet, layout: LayoutResult) -> str:
    if selections:
        return "selected"
    reasons = {u.reason for u in unmet}
    if "space" in reasons:
        estimated = any(p.piece.size_source == "default" for p in layout.placements)
        return "info" if estimated else "space"
    if "budget" in reasons:
        return "budget"
    return "no_catalog"
