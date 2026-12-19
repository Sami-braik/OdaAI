"""S12 product matching: filtering, budget, geometry validation, replacements, contract.

Synthetic catalog records only (no database); the selector is covered by the
SQL Server integration suite.
"""

import json
import uuid
from decimal import Decimal
from itertools import combinations

import pytest

from apps.analyses.domain import matching
from apps.analyses.domain.matching import CatalogProduct, match_products
from apps.analyses.domain.result import build_result

pytestmark = pytest.mark.unit

ODA = "oda"
DOOR = {"id": "d1", "kind": "door", "wall": "bottom", "offsetCm": 40, "widthCm": 90}
WINDOW = {"id": "w1", "kind": "window", "wall": "left", "offsetCm": 110, "widthCm": 140}
PRODUCT_KEYS = {
    "id", "name", "category", "imageUrl", "widthCm", "depthCm", "heightCm", "priceIls",
    "oldPriceIls", "colors", "availability",
}  # fmt: skip


def product(sku, ftype, w, d, h, price, **extra):
    fields = {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"test-product/{sku}")),
        "sku": sku, "name": f"منتج {sku}", "category": "فئة", "furniture_type": ftype,
        "width": w, "depth": d, "height": h, "price": Decimal(str(price)), "old_price": None,
        "colors": (), "styles": (), "availability": "in_stock", "seat_count": None,
        "image_url": None, "supplier": ODA,
    }  # fmt: skip
    fields.update(extra)
    if "colors" in extra or "styles" in extra:
        fields["colors"], fields["styles"] = tuple(fields["colors"]), tuple(fields["styles"])
    return CatalogProduct(**fields)


def piece(pid, ptype, w, d, decision="move"):
    return {
        "id": pid, "type": ptype, "label": f"قطعة {pid}", "widthCm": w, "depthCm": d,
        "dimsUnknown": w is None, "decision": decision,
        "widthSource": "unknown" if w is None else "entered",
        "depthSource": "unknown" if d is None else "entered", "currentWall": None,
    }  # fmt: skip


def confirmed(furniture, *, goal="more_seating", budget=1500, length=450, width=380,
              openings=(DOOR, WINDOW), height=260, **prefs):  # fmt: skip
    return {
        "room": {"lengthCm": length, "widthCm": width, "heightCm": height,
                 "openings": [dict(o) for o in openings], "fixedElements": []},
        "furniture": furniture, "goal": goal,
        "usage": {"hasKids": False, "receivesGuests": False, "keepWalkway": True, "notes": ""},
        "preferences": {"budgetMaxIls": budget, "noBudget": budget is None,
                        "odaOnly": prefs.get("oda_only", True), "styles": prefs.get("styles", []),
                        "colors": prefs.get("colors", []), "avoid": prefs.get("avoid", "")},
        "answers": {"windowReported": None, "preferredTvWall": None, "seatsTarget": None,
                    "storageNeeds": None},
    }  # fmt: skip


LIVING = [piece("sofa", "sofa", 220, 90), piece("table", "coffee_table", 100, 50),
          piece("tv", "tv_unit", 150, 40)]  # fmt: skip
CHAIR = product("ARM-1", "armchair", 70, 75, 80, 950, seat_count=1)
POUF = product("POUF-1", "other", 55, 55, 42, 390, seat_count=1)
CHAIR_2 = product("ARM-2", "armchair", 78, 85, 100, 1290, seat_count=1)


def assert_valid_combined(match):
    room = match.layout.room
    solids = [p.rect for p in match.layout.placements if p.piece.solid]
    for p in match.layout.placements:
        assert room.contains(p.rect)
        assert not any(p.rect.overlaps(z) for z in match.layout.door_zones)
    for a, b in combinations(solids, 2):
        assert not a.overlaps(b)
    for s in match.selections:
        placed = match.layout.placement(s.item_id)
        assert placed is not None and placed.piece.product_id == s.product.id
        assert {placed.rect.w, placed.rect.d} == {s.product.width, s.product.depth}
    if match.budget is not None:
        assert match.total == sum(s.product.price for s in match.selections) <= match.budget


# ---------- filtering ----------


def test_out_of_stock_wrong_supplier_too_tall_and_avoided_products_are_ineligible():
    c = confirmed(LIVING, avoid="لا أريد اللون الوردي")
    assert matching.eligible(CHAIR, c, oda_supplier=ODA)
    assert not matching.eligible(
        product("X1", "armchair", 70, 75, 80, 900, availability="out_of_stock"), c, oda_supplier=ODA
    )
    other = product("X2", "armchair", 70, 75, 80, 900, supplier="acme")
    assert not matching.eligible(other, c, oda_supplier=ODA)
    assert matching.eligible(other, confirmed(LIVING, oda_only=False), oda_supplier=ODA)
    assert not matching.eligible(product("X3", "bookshelf", 80, 30, 280, 500), c, oda_supplier=ODA)
    pink = product("X4", "other", 55, 55, 42, 390, colors=["وردي"], seat_count=1)
    assert not matching.eligible(pink, c, oda_supplier=ODA)
    assert not matching.eligible(product("X5", "sofa", 500, 400, 80, 900), c, oda_supplier=ODA)


def test_made_to_order_is_allowed_and_explained():
    slow = product("MTO", "armchair", 70, 75, 80, 600, availability="made_to_order", seat_count=1)
    result = build_result("a", confirmed(LIVING), catalog=[slow], oda_supplier=ODA)
    assert [s["product"]["id"] for s in result["suggestions"]] == [slow.id]
    assert result["suggestions"][0]["product"]["availability"] == "made_to_order"
    assert "يُصنع حسب الطلب" in result["suggestions"][0]["reason"]


def test_style_and_color_scores_are_neutral_without_preferences():
    modern = product("S1", "armchair", 70, 75, 80, 900, styles=["modern"], colors=["رمادي فاتح"])
    assert matching.style_score(modern, []) == matching.color_score(modern, []) == 1.0
    assert matching.style_score(modern, ["modern"]) == 1.0
    assert matching.style_score(modern, ["classic"]) == 0.0
    assert matching.color_score(modern, ["رمادي فاتح"]) == 1.0
    assert matching.color_score(modern, ["رمادي"]) == 0.75  # partial name match
    assert matching.color_score(modern, ["أزرق"]) == 0.0


def test_preferred_style_and_color_win_among_equal_products():
    grey = product("C-GREY", "armchair", 70, 75, 80, 900, colors=["رمادي"], seat_count=1)
    beige = product("C-BEIGE", "armchair", 70, 75, 80, 900, colors=["بيج"], seat_count=1)
    match = match_products(confirmed(LIVING, colors=["بيج"]), [grey, beige], oda_supplier=ODA)
    assert match.selections[0].product.sku == "C-BEIGE"


# ---------- budget ----------


def test_budget_filters_products_and_combined_total_stays_within_it():
    match = match_products(confirmed(LIVING, budget=1500), [CHAIR, POUF, CHAIR_2], oda_supplier=ODA)
    assert_valid_combined(match)
    assert {s.product.sku for s in match.selections} == {"ARM-1", "POUF-1"}  # 950 + 390
    assert match.total == Decimal("1340") and match.remaining == Decimal("160")


def test_combined_budget_blocks_a_second_product_that_fits_alone():
    match = match_products(confirmed(LIVING, budget=1000), [CHAIR, POUF], oda_supplier=ODA)
    assert len(match.selections) == 1  # 950 alone or 390 alone, never both (1340)
    assert match.total <= Decimal("1000")
    assert any(u.reason == "budget" for u in match.unmet)


def test_no_budget_limit():
    match = match_products(confirmed(LIVING, budget=None), [CHAIR, CHAIR_2], oda_supplier=ODA)
    assert match.budget is None and len(match.selections) == 2
    assert_valid_combined(match)


@pytest.mark.parametrize("budget", [0, 50])
def test_zero_or_tiny_budget_buys_nothing_and_says_why(budget):
    result = build_result("a", confirmed(LIVING, budget=budget), catalog=[CHAIR, POUF],
                          oda_supplier=ODA)  # fmt: skip
    assert result["suggestions"] == []
    assert not any(i["kind"] == "new" for i in result["proposedPlan"]["items"])
    text = {w["id"]: w["text"] for w in result["warnings"]}["w-products-unmet"]
    assert "₪390" in text and f"₪{budget}" in text
    assert "ضمن ميزانيتك" in result["problemSummary"]


# ---------- geometry ----------


def test_rotation_is_used_when_only_the_turned_footprint_fits():
    # A 300 cm unit fits the 320 x 280 room only along the 320 cm walls.
    long_unit = product("TV-LONG", "tv_unit", 300, 40, 50, 900)
    sofa_only = [piece("sofa", "sofa", 200, 90)]
    c = confirmed(sofa_only, goal="tv_focus", length=280, width=320, openings=(
        {"id": "d1", "kind": "door", "wall": "left", "offsetCm": 220, "widthCm": 80},))  # fmt: skip
    match = match_products(c, [long_unit], oda_supplier=ODA)
    assert_valid_combined(match)
    placed = match.layout.placement(match.selections[0].item_id)
    assert (placed.rect.w, placed.rect.d) == (40, 300)  # turned 90 degrees


def test_products_that_would_collide_or_block_the_door_are_rejected():
    # 260 x 230 room already holding sofa, table and TV: no seat fits beside them.
    tight = [piece("sofa", "sofa", 220, 90), piece("table", "coffee_table", 100, 50),
             piece("tv", "tv_unit", 150, 40)]  # fmt: skip
    c = confirmed(tight, length=260, width=230,
                  openings=({**DOOR, "offsetCm": 20, "widthCm": 80},))  # fmt: skip
    match = match_products(c, [CHAIR_2], oda_supplier=ODA)
    assert match.selections == [] and match.status == "space"
    result = build_result("a", c, catalog=[CHAIR_2], oda_supplier=ODA)
    assert "لا توجد مساحة كافية" in result["problemSummary"]


def test_products_that_fit_alone_but_not_together_are_not_both_suggested():
    # Room 280 x 240: one large armchair fits next to the sofa, a second one does not.
    c = confirmed([piece("sofa", "sofa", 220, 90)], length=280, width=240, budget=None,
                  openings=({**DOOR, "offsetCm": 20, "widthCm": 80},))  # fmt: skip
    big = [product(f"BIG-{i}", "armchair", 100, 100, 90, 900 + i, seat_count=1) for i in range(3)]
    singles = [match_products(c, [b], oda_supplier=ODA).selections for b in big]
    assert all(len(s) == 1 for s in singles)  # each one fits alone
    together = match_products(c, big, oda_supplier=ODA)
    assert_valid_combined(together)
    assert len(together.selections) == 1


def test_tall_products_never_stand_in_front_of_a_window():
    c = confirmed([piece("sofa", "sofa", 200, 90), piece("chair", "armchair", 80, 80)],
                  goal="reading_storage", budget=None)  # fmt: skip
    shelf = product("SHELF", "bookshelf", 80, 30, 180, 700)
    match = match_products(c, [shelf], oda_supplier=ODA)
    placed = match.layout.placement(match.selections[0].item_id)
    assert not any(placed.rect.overlaps(z) for _, z in match.layout.window_zones)


# ---------- needs and replacements ----------


def test_no_unnecessary_purchases():
    c = confirmed(LIVING, goal="more_space")
    match = match_products(c, [CHAIR, POUF], oda_supplier=ODA)
    assert match.status == "not_needed" and match.selections == []
    full = [*LIVING, piece("a1", "armchair", 75, 75), piece("a2", "armchair", 75, 75)]
    assert matching.identify_needs(confirmed(full, goal="family_guests")) == []
    result = build_result("a", c, catalog=[CHAIR, POUF], oda_supplier=ODA)
    assert result["suggestions"] == []
    assert "w-no-purchase" in {w["id"] for w in result["warnings"]}
    assert "w-no-products" not in {w["id"] for w in result["warnings"]}


def test_replacement_removes_the_old_piece_and_prefers_compact_for_more_space():
    furniture = [piece("sofa", "sofa", 200, 90),
                 piece("big", "coffee_table", 130, 75, "replace")]  # fmt: skip
    small = product("TBL-S", "coffee_table", 90, 50, 40, 600)
    larger = product("TBL-L", "coffee_table", 140, 80, 40, 500)
    c = confirmed(furniture, goal="more_space", budget=2000)
    match = match_products(c, [small, larger], oda_supplier=ODA)
    assert [s.product.sku for s in match.selections] == ["TBL-S"]  # the larger one is excluded
    assert match.layout.placement("big") is None  # the old table left the proposed floor
    result = build_result("a", c, catalog=[small, larger], oda_supplier=ODA)
    reason = result["suggestions"][0]["reason"]
    assert "بديل لـ«قطعة big»" in reason and "أصغر من قطعتك (130×75 سم)" in reason
    assert "big" not in {i["id"] for i in result["proposedPlan"]["items"]}
    assert "r-replace-big" in {r["id"] for r in result["recommendations"]}


def test_failed_replacement_keeps_the_old_piece():
    furniture = [piece("sofa", "sofa", 200, 90),
                 piece("big", "coffee_table", 130, 75, "replace")]  # fmt: skip
    pricey = product("TBL-P", "coffee_table", 90, 50, 40, 5000)
    c = confirmed(furniture, goal="more_space", budget=1000)
    result = build_result("a", c, catalog=[pricey], oda_supplier=ODA)
    assert result["suggestions"] == []
    assert "big" in {i["id"] for i in result["proposedPlan"]["items"]}  # never silently removed
    assert "w-replace-retained" in {w["id"] for w in result["warnings"]}


def test_unknown_dimensions_never_claim_a_guaranteed_fit():
    furniture = [piece("sofa", "sofa", 220, 90), piece("chair", "armchair", None, None)]
    result = build_result("a", confirmed(furniture, goal="family_guests", budget=None),
                          catalog=[product("TBL", "coffee_table", 100, 50, 40, 700)],
                          oda_supplier=ODA)  # fmt: skip
    suggestion = result["suggestions"][0]
    assert suggestion["fits"] is False
    assert "تقديرية" in suggestion["fitNote"]


# ---------- result contract ----------


def test_suggestions_match_the_plan_and_the_frontend_contract():
    catalog = [CHAIR, POUF, product("OLD", "armchair", 70, 70, 80, 800, old_price=Decimal("999.9"),
                                    seat_count=1)]  # fmt: skip
    result = json.loads(json.dumps(
        build_result("a", confirmed(LIVING, budget=None), catalog=catalog, oda_supplier=ODA),
        ensure_ascii=False))  # fmt: skip
    suggestions = result["suggestions"]
    assert 0 < len(suggestions) <= 3
    new_items = [i for i in result["proposedPlan"]["items"] if i["kind"] == "new"]
    assert [i["productId"] for i in new_items] == [s["product"]["id"] for s in suggestions]
    for s in suggestions:
        assert set(s) == {"product", "reason", "fits", "fitNote"}
        assert set(s["product"]) == PRODUCT_KEYS
        assert isinstance(s["product"]["priceIls"], (int, float))
        assert s["reason"] and s["fitNote"] and isinstance(s["fits"], bool)
    by_id = {p.id: p for p in catalog}
    for item in new_items:
        p = by_id[item["productId"]]
        assert {item["widthCm"], item["depthCm"]} == {p.width, p.depth}
        assert item["approximate"] is False and item["label"] == p.name
    old = next((s for s in suggestions if s["product"]["id"] == catalog[2].id), None)
    if old:
        assert old["product"]["oldPriceIls"] == 999.9


def test_matching_is_deterministic_and_bounded():
    catalog = [CHAIR, POUF, CHAIR_2] + [
        product(f"A-{i}", "armchair", 60 + i, 60 + i, 80, 500 + i, seat_count=1) for i in range(10)
    ]
    first = match_products(confirmed(LIVING, budget=None), catalog, oda_supplier=ODA)
    again = match_products(confirmed(LIVING, budget=None), list(reversed(catalog)),
                           oda_supplier=ODA)  # fmt: skip
    assert [s.product.id for s in first.selections] == [s.product.id for s in again.selections]
    assert [(p.piece.id, p.rect) for p in first.layout.placements] == [
        (p.piece.id, p.rect) for p in again.layout.placements
    ]
    assert len(first.selections) <= matching.MatchConfig().max_suggestions
