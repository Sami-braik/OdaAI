"""seed_catalog on a real, disposable SQL Server test database."""

from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from apps.catalog.models import Category, Product
from apps.catalog.seed_data import CATEGORIES, PRODUCTS
from tests.integration.catalog_factories import make_category, make_product

pytestmark = [pytest.mark.sqlserver, pytest.mark.django_db]


def seed() -> str:
    out = StringIO()
    call_command("seed_catalog", "--allow-non-debug", stdout=out)
    return out.getvalue()


def snapshot() -> dict[str, tuple]:
    return {
        p.sku: (p.pk, p.name, p.price_ils, p.category_id, p.is_active, p.updated_at)
        for p in Product.objects.all()
    }


def test_first_run_creates_five_categories_and_twenty_products() -> None:
    output = seed()

    assert "Categories: 5 created" in output
    assert "Products: 20 created" in output
    assert Category.objects.count() == 5
    assert Product.objects.count() == 20
    for seed_product in PRODUCTS:
        stored = Product.objects.select_related("category").get(sku=seed_product.sku)
        assert stored.category.slug == seed_product.category_slug
        assert stored.price_ils == seed_product.price_ils
        assert stored.colors == seed_product.colors
        assert stored.image_url is None


def test_second_run_is_a_no_op() -> None:
    seed()
    before = snapshot()
    category_ids = set(Category.objects.values_list("pk", flat=True))

    output = seed()

    assert "Categories: 0 created, 5 already present" in output
    assert "Products: 0 created, 20 already present" in output
    assert snapshot() == before
    assert set(Category.objects.values_list("pk", flat=True)) == category_ids


def test_manual_admin_edits_are_preserved() -> None:
    seed()
    category = Category.objects.get(slug="sofas")
    category.name = "أرائك فاخرة"
    category.is_active = False
    category.save()
    product = Product.objects.get(sku="DEMO-SOFA-001")
    product.name = "اسم معدل يدوياً"
    product.price_ils = Decimal("2999")
    product.colors = ["أحمر"]
    product.is_active = False
    product.save()

    seed()

    category.refresh_from_db()
    product.refresh_from_db()
    assert (category.name, category.is_active) == ("أرائك فاخرة", False)
    assert (product.name, product.price_ils, product.colors, product.is_active) == (
        "اسم معدل يدوياً",
        Decimal("2999"),
        ["أحمر"],
        False,
    )


def test_only_missing_sample_records_are_created() -> None:
    seed()
    Product.objects.filter(sku="DEMO-TBL-002").delete()
    kept_ids = set(Product.objects.values_list("pk", flat=True))

    output = seed()

    assert "Products: 1 created, 19 already present" in output
    assert Product.objects.count() == 20
    assert kept_ids < set(Product.objects.values_list("pk", flat=True))


def test_unrelated_records_are_untouched() -> None:
    own_category = make_category(slug="outdoor", name="أثاث خارجي")
    own_product = make_product(own_category, sku="REAL-001", name="منتج حقيقي")

    seed()

    own_product.refresh_from_db()
    assert own_product.name == "منتج حقيقي"
    assert own_product.category_id == own_category.pk
    assert Category.objects.count() == len(CATEGORIES) + 1
    assert Product.objects.count() == len(PRODUCTS) + 1


def test_existing_category_slug_is_reused_not_duplicated() -> None:
    renamed = make_category(slug="sofas", name="اسم الفئة المعدل")

    seed()

    assert Category.objects.filter(slug="sofas").count() == 1
    renamed.refresh_from_db()
    assert renamed.name == "اسم الفئة المعدل"
    assert Product.objects.filter(category=renamed).count() == 4
