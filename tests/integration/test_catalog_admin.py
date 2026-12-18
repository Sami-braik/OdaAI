"""Django Admin management of the catalog, against SQL Server."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.catalog.models import Category, Product
from tests.integration.catalog_factories import make_category, make_product

pytestmark = [pytest.mark.sqlserver, pytest.mark.django_db]


def product_form_data(category: Category, **overrides: object) -> dict:
    data = {
        "sku": "ADMIN-001",
        "name": "كنبة من لوحة الإدارة",
        "category": str(category.pk),
        "furniture_type": "sofa",
        "supplier": "oda",
        "description": "وصف",
        "image_url": "",
        "width_cm": "210",
        "depth_cm": "90",
        "height_cm": "84",
        "seat_count": "3",
        "price_ils": "2490.00",
        "old_price_ils": "",
        "availability": "made_to_order",
        "is_active": "on",
        "colors": "بيج، رمادي, بيج",
        "styles": ["modern", "warm"],
    }
    data.update(overrides)
    return data


@pytest.mark.parametrize(
    "url_name", ["admin:catalog_category_changelist", "admin:catalog_product_changelist"]
)
def test_changelists_load_with_filters_and_search(admin_client, url_name: str) -> None:
    make_product(make_category())

    assert admin_client.get(reverse(url_name)).status_code == 200
    assert admin_client.get(reverse(url_name), {"q": "اختبار"}).status_code == 200


def test_product_filters_load(admin_client) -> None:
    category = make_category()
    make_product(category)
    url = reverse("admin:catalog_product_changelist")

    for params in [
        {"category__id__exact": str(category.pk)},
        {"availability__exact": "in_stock"},
        {"furniture_type__exact": "sofa"},
        {"is_active__exact": "1"},
    ]:
        assert admin_client.get(url, params).status_code == 200


def test_admin_creates_product_with_list_fields_and_null_image(admin_client) -> None:
    category = make_category()

    response = admin_client.post(reverse("admin:catalog_product_add"), product_form_data(category))

    assert response.status_code == 302, response.content.decode()[:2000]
    product = Product.objects.get(sku="ADMIN-001")
    assert product.colors == ["بيج", "رمادي"]
    assert product.styles == ["modern", "warm"]
    assert product.image_url is None
    assert product.price_ils == Decimal("2490.00")


def test_admin_rejects_old_price_not_above_price(admin_client) -> None:
    category = make_category()

    response = admin_client.post(
        reverse("admin:catalog_product_add"),
        product_form_data(category, price_ils="500", old_price_ils="400"),
    )

    assert response.status_code == 200
    assert not Product.objects.filter(sku="ADMIN-001").exists()


def test_admin_edits_product_name_but_sku_is_read_only(admin_client) -> None:
    category = make_category()
    product = make_product(category, sku="FIXED-001")
    url = reverse("admin:catalog_product_change", args=[product.pk])

    page = admin_client.get(url).content.decode()
    assert 'name="sku"' not in page

    response = admin_client.post(
        url, product_form_data(category, sku="CHANGED-001", name="اسم جديد")
    )

    assert response.status_code == 302
    product.refresh_from_db()
    assert (product.sku, product.name) == ("FIXED-001", "اسم جديد")


def test_admin_renames_category_but_slug_is_read_only(admin_client) -> None:
    category = make_category(slug="stable-slug", name="قديم")
    product = make_product(category)
    url = reverse("admin:catalog_category_change", args=[category.pk])

    response = admin_client.post(
        url, {"slug": "changed", "name": "جديد", "description": "", "is_active": "on"}
    )

    assert response.status_code == 302
    category.refresh_from_db()
    assert (category.slug, category.name) == ("stable-slug", "جديد")
    product.refresh_from_db()
    assert product.category_id == category.pk


def test_admin_is_english_ltr_and_finds_arabic_content(admin_client) -> None:
    category = make_category(name="كنب")
    product = make_product(category, sku="AR-001", name="كنبة مودرن ثلاثية", colors=["بيج"])

    changelist = admin_client.get(
        reverse("admin:catalog_product_changelist"), {"q": "مودرن"}
    ).content.decode()
    change_page = admin_client.get(
        reverse("admin:catalog_product_change", args=[product.pk])
    ).content.decode()

    assert 'dir="ltr"' in changelist and 'lang="en-us"' in changelist
    assert "AR-001" in changelist and "كنبة مودرن ثلاثية" in changelist
    assert 'dir="auto"' in change_page
    assert "كنبة مودرن ثلاثية" in change_page and "بيج" in change_page


def test_admin_cannot_delete_category_with_products(admin_client) -> None:
    category = make_category()
    make_product(category)
    url = reverse("admin:catalog_category_delete", args=[category.pk])

    response = admin_client.post(url, {"post": "yes"})

    assert response.status_code == 200  # protected-objects page, nothing deleted
    assert Category.objects.filter(pk=category.pk).exists()
