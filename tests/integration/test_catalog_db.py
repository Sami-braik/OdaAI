"""Catalog schema behavior on a real, disposable SQL Server test database."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.catalog.models import Category, Product
from tests.integration.catalog_factories import make_category, make_product

pytestmark = [pytest.mark.sqlserver, pytest.mark.django_db]


def test_arabic_text_json_lists_and_decimals_round_trip() -> None:
    category = make_category(name="كنب وأرائك", description="وصف عربي")
    product = make_product(
        category,
        name="كنبة «لينا» الثلاثية",
        colors=["بيج", "رمادي فاتح"],
        styles=["modern", "warm"],
        price_ils=Decimal("3490.50"),
        old_price_ils=Decimal("3990.00"),
        image_url=None,
        seat_count=3,
    )

    stored = Product.objects.select_related("category").get(pk=product.pk)

    assert stored.name == "كنبة «لينا» الثلاثية"
    assert stored.category.name == "كنب وأرائك"
    assert stored.colors == ["بيج", "رمادي فاتح"]
    assert stored.styles == ["modern", "warm"]
    assert stored.price_ils == Decimal("3490.50")
    assert stored.old_price_ils == Decimal("3990.00")
    assert stored.image_url is None
    assert (stored.width_cm, stored.depth_cm, stored.height_cm, stored.seat_count) == (
        200,
        90,
        85,
        3,
    )


def test_empty_json_lists_round_trip() -> None:
    product = make_product(make_category(), colors=[], styles=[])

    product.refresh_from_db()

    assert (product.colors, product.styles) == ([], [])


@pytest.mark.parametrize(
    "overrides",
    [
        {"width_cm": 0},
        {"depth_cm": 0},
        {"height_cm": 0},
        {"price_ils": Decimal("-1")},
        {"price_ils": Decimal("100"), "old_price_ils": Decimal("100")},
        {"price_ils": Decimal("100"), "old_price_ils": Decimal("50")},
        {"availability": "sold"},
        {"furniture_type": "bed"},
        {"seat_count": 0},
        {"name": ""},
        {"sku": ""},
    ],
    ids=lambda o: ",".join(o),
)
def test_database_constraints_reject_invalid_products(overrides: dict) -> None:
    category = make_category()

    with pytest.raises(IntegrityError), transaction.atomic():
        make_product(category, **overrides)


def test_free_price_is_allowed() -> None:
    assert make_product(make_category(), price_ils=Decimal("0")).pk


@pytest.mark.parametrize("overrides", [{"slug": ""}, {"name": ""}], ids=lambda o: ",".join(o))
def test_database_constraints_reject_invalid_categories(overrides: dict) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make_category(**overrides)


def test_sku_and_slug_are_unique_case_insensitively() -> None:
    # The database collation is case-insensitive (CI_AS), so identifiers that
    # differ only in case are duplicates.
    category = make_category(slug="sofas-x")
    make_product(category, sku="TEST-ABC")

    with pytest.raises(IntegrityError), transaction.atomic():
        make_product(category, sku="test-abc")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_category(slug="SOFAS-X")


def test_category_with_products_is_protected_from_deletion() -> None:
    category = make_category()
    make_product(category)

    with pytest.raises(ProtectedError):
        category.delete()

    assert Category.objects.filter(pk=category.pk).exists()


def test_empty_category_can_be_deleted() -> None:
    category = make_category()

    category.delete()

    assert not Category.objects.filter(pk=category.pk).exists()


def test_renaming_keeps_identifiers_and_relationships() -> None:
    category = make_category(slug="sofas-r", name="كنب")
    product = make_product(category, sku="TEST-R1", name="كنبة قديمة")

    category.name = "أرائك"
    category.save()
    product.name = "كنبة جديدة"
    product.save()

    stored = Product.objects.select_related("category").get(pk=product.pk)
    assert (stored.sku, stored.name) == ("TEST-R1", "كنبة جديدة")
    assert (stored.category_id, stored.category.slug, stored.category.name) == (
        category.pk,
        "sofas-r",
        "أرائك",
    )


def test_products_order_by_sku_and_category_reverse_relation() -> None:
    category = make_category()
    make_product(category, sku="TEST-B")
    make_product(category, sku="TEST-A")

    assert list(category.products.values_list("sku", flat=True)) == ["TEST-A", "TEST-B"]
