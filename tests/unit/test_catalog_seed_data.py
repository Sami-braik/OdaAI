import re
from collections import Counter
from decimal import Decimal

import pytest

from apps.catalog.models import Availability, FurnitureType, validate_colors, validate_styles
from apps.catalog.seed_data import CATEGORIES, DEMO_NOTE, DEMO_SKU_PREFIX, PRODUCTS

pytestmark = pytest.mark.unit


def test_five_categories_with_four_products_each() -> None:
    assert len(CATEGORIES) == 5
    counts = Counter(p.category_slug for p in PRODUCTS)
    assert counts == {c.slug: 4 for c in CATEGORIES}
    assert len(PRODUCTS) == 20


def test_stable_identifiers_are_unique_and_well_formed() -> None:
    slugs = [c.slug for c in CATEGORIES]
    skus = [p.sku for p in PRODUCTS]

    assert len({s.casefold() for s in slugs}) == len(slugs)
    assert len({s.casefold() for s in skus}) == len(skus)
    assert all(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", s) for s in slugs)
    assert all(s.startswith(DEMO_SKU_PREFIX) and len(s) <= 40 for s in skus)


def test_every_record_is_labelled_as_demo_data() -> None:
    assert all(DEMO_NOTE in c.description for c in CATEGORIES)
    assert all(DEMO_NOTE in p.description for p in PRODUCTS)


@pytest.mark.parametrize("product", PRODUCTS, ids=lambda p: p.sku)
def test_seed_product_satisfies_catalog_rules(product) -> None:
    assert product.name.strip() and len(product.name) <= 200
    assert product.furniture_type in FurnitureType.values
    assert product.availability in Availability.values
    assert 0 < product.width_cm <= 400
    assert 0 < product.depth_cm <= 300
    assert 0 < product.height_cm <= 250
    assert isinstance(product.price_ils, Decimal) and product.price_ils > 0
    if product.old_price_ils is not None:
        assert product.old_price_ils > product.price_ils
    if product.seat_count is not None:
        assert product.seat_count > 0
    validate_colors(product.colors)
    validate_styles(product.styles)
    assert product.colors, "every demo product has at least one color"


def test_seed_covers_values_needed_by_later_matching() -> None:
    assert {p.availability for p in PRODUCTS} == set(Availability.values)
    assert {s for p in PRODUCTS for s in p.styles} == {"modern", "simple", "classic", "warm"}
    assert any(p.old_price_ils for p in PRODUCTS)
    assert any(p.seat_count for p in PRODUCTS)
    # Numeric fixture from docs/06: 1200 + 950 together exceed a 2000 cap.
    prices = {p.price_ils for p in PRODUCTS}
    assert {Decimal("1200"), Decimal("950")} <= prices


def test_seed_images_are_null_until_real_urls_exist() -> None:
    assert all(p.image_url is None for p in PRODUCTS)
