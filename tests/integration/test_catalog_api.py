"""Catalog read API on SQL Server: visibility rules, counts, filters and query bounds."""

from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from tests.integration.catalog_factories import make_category, make_product

pytestmark = [pytest.mark.sqlserver, pytest.mark.django_db]


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture
def catalog():
    sofas = make_category(slug="sofas", name="كنب")
    hidden = make_category(slug="hidden", name="مخفي", is_active=False)
    make_product(sofas, sku="A-001", price_ils=Decimal("1500.00"))
    make_product(sofas, sku="A-002", price_ils=Decimal("2500.50"), old_price_ils=Decimal("3000"))
    inactive = make_product(sofas, sku="A-003", is_active=False)
    under_hidden = make_product(hidden, sku="B-001")
    return {"sofas": sofas, "hidden": hidden, "inactive": inactive, "under_hidden": under_hidden}


def test_categories_list_active_only_with_active_product_count(client, catalog) -> None:
    body = client.get("/api/v1/categories").json()

    assert body == [
        {"id": str(catalog["sofas"].id), "name": "كنب", "slug": "sofas", "productCount": 2}
    ]


def test_products_exclude_inactive_and_hidden_categories_ordered_by_sku(client, catalog) -> None:
    body = client.get("/api/v1/products").json()

    assert body["count"] == 2
    assert [p["priceIls"] for p in body["results"]] == [1500, 2500.5]
    assert body["results"][1]["oldPriceIls"] == 3000
    assert body["results"][0]["name"] == "كنبة اختبار"


def test_filters_by_slug_uuid_price_and_combined(client, catalog) -> None:
    sofas_id = str(catalog["sofas"].id)

    assert client.get("/api/v1/products", {"category": "sofas"}).json()["count"] == 2
    assert client.get("/api/v1/products", {"category": sofas_id}).json()["count"] == 2
    assert client.get("/api/v1/products", {"maxPriceIls": "2000"}).json()["count"] == 1
    combined = client.get("/api/v1/products", {"category": "sofas", "maxPriceIls": "1500"})
    assert combined.json()["count"] == 1
    assert client.get("/api/v1/products", {"category": "hidden"}).json()["results"] == []
    assert client.get("/api/v1/products", {"category": "unknown"}).json()["count"] == 0


@pytest.mark.parametrize("key", ["inactive", "under_hidden"])
def test_hidden_products_return_404(client, catalog, key) -> None:
    response = client.get(f"/api/v1/products/{catalog[key].id}")

    assert response.status_code == 404
    assert response.json()["message"] == "Product not found."


def test_query_counts_are_bounded(client, catalog, django_assert_num_queries) -> None:
    with django_assert_num_queries(1):
        client.get("/api/v1/categories")
    with django_assert_num_queries(2):
        client.get("/api/v1/products")
