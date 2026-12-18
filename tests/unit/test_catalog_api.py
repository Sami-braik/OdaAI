"""Catalog read API without a database: selectors are stubbed, DB access is blocked."""

import uuid
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.catalog import views
from apps.catalog.models import Category, Product
from apps.catalog.serializers import (
    PriceField,
    ProductDetailSerializer,
    ProductQuerySerializer,
    ProductSerializer,
)

pytestmark = pytest.mark.unit

PRODUCT_KEYS = {
    "id", "name", "category", "description", "imageUrl", "widthCm", "depthCm", "heightCm",
    "priceIls", "oldPriceIls", "colors", "availability",
}  # fmt: skip


def make_product(sku: str = "DEMO-SOFA-001", **overrides) -> Product:
    category = Category(id=uuid.uuid4(), slug="sofas", name="كنب")
    values = {
        "id": uuid.uuid4(),
        "category": category,
        "sku": sku,
        "name": "كنبة مودرن ثلاثية",
        "description": "كنبة مريحة بتصميم عصري",
        "furniture_type": "sofa",
        "image_url": None,
        "width_cm": 220,
        "depth_cm": 90,
        "height_cm": 85,
        "price_ils": Decimal("1850.00"),
        "old_price_ils": Decimal("2100.00"),
        "availability": "in_stock",
        "colors": ["بيج", "رمادي فاتح"],
        "styles": ["modern"],
    }
    values.update(overrides)
    return Product(**values)


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture
def stub_selectors(monkeypatch):
    """Replace DB selectors; records the keyword arguments list_products receives."""
    calls: dict = {}
    products = [make_product(f"DEMO-{i:03d}") for i in range(25)]

    def list_products(**kwargs):
        calls.update(kwargs)
        return products

    monkeypatch.setattr(views.selectors, "list_products", list_products)
    return calls, products


# --- routes -----------------------------------------------------------------


def test_catalog_routes_are_slashless_under_api_v1() -> None:
    product_id = str(uuid.uuid4())
    assert reverse("catalog:category-list") == "/api/v1/categories"
    assert reverse("catalog:product-list") == "/api/v1/products"
    assert reverse("catalog:product-detail", args=[product_id]) == f"/api/v1/products/{product_id}"


def test_trailing_slash_is_not_redirected(client: APIClient) -> None:
    assert client.get("/api/v1/products/").status_code == 404


# --- serializers --------------------------------------------------------------


def test_product_projection_matches_frontend_contract() -> None:
    product = make_product()
    data = ProductSerializer(product).data

    assert set(data) == PRODUCT_KEYS
    assert data == {
        "id": str(product.id),
        "name": "كنبة مودرن ثلاثية",
        "category": "كنب",
        "description": "كنبة مريحة بتصميم عصري",
        "imageUrl": None,
        "widthCm": 220,
        "depthCm": 90,
        "heightCm": 85,
        "priceIls": 1850,
        "oldPriceIls": 2100,
        "colors": ["بيج", "رمادي فاتح"],
        "availability": "in_stock",
    }
    assert type(data["priceIls"]) is int and type(data["widthCm"]) is int


def test_product_projection_keeps_null_old_price_and_image_url() -> None:
    data = ProductSerializer(
        make_product(old_price_ils=None, image_url="https://example.com/a.jpg", colors=[])
    ).data

    assert data["oldPriceIls"] is None
    assert data["imageUrl"] == "https://example.com/a.jpg"
    assert data["colors"] == []


def test_detail_adds_category_id_and_styles() -> None:
    product = make_product()
    data = ProductDetailSerializer(product).data

    assert set(data) == PRODUCT_KEYS | {"categoryId", "styles"}
    assert data["categoryId"] == str(product.category.id)
    assert data["styles"] == ["modern"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [(Decimal("1850.00"), 1850), (Decimal("1999.90"), 1999.9), (Decimal("0.00"), 0)],
)
def test_price_field_returns_json_numbers(value, expected) -> None:
    result = PriceField().to_representation(value)

    assert result == expected and type(result) is type(expected)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, {}),
        ({"category": "sofas"}, {"category_slug": "sofas"}),
        ({"category": " tv-units "}, {"category_slug": "tv-units"}),
        (
            {"category": "6858f1b7-cb91-4bda-a25d-ad9f09420259"},
            {"category_id": uuid.UUID("6858f1b7-cb91-4bda-a25d-ad9f09420259")},
        ),
    ],
)
def test_category_query_accepts_slug_or_uuid(params, expected) -> None:
    query = ProductQuerySerializer(data=params)

    assert query.is_valid(), query.errors
    assert query.category_filter() == expected


@pytest.mark.parametrize(
    "params",
    [
        {"category": "كنب"},
        {"category": "sofas;drop"},
        {"category": "x" * 61},
        {"maxPriceIls": "abc"},
        {"maxPriceIls": "-1"},
        {"maxPriceIls": "NaN"},
        {"maxPriceIls": "Infinity"},
        {"maxPriceIls": "1.234"},
        {"page": "0"},
        {"page": "two"},
        {"pageSize": "0"},
        {"pageSize": "51"},
    ],
)
def test_invalid_query_parameters_are_rejected(params) -> None:
    assert not ProductQuerySerializer(data=params).is_valid()


def test_valid_price_filter_is_decimal() -> None:
    query = ProductQuerySerializer(data={"maxPriceIls": "2000"})

    assert query.is_valid()
    assert query.validated_data["maxPriceIls"] == Decimal("2000")


# --- views (selectors stubbed) ------------------------------------------------


def test_product_list_is_paginated_with_default_page_size(client, stub_selectors) -> None:
    body = client.get("/api/v1/products").json()

    assert set(body) == {"count", "next", "previous", "results"}
    assert body["count"] == 25 and len(body["results"]) == 20
    assert body["previous"] is None
    assert body["next"].endswith("/api/v1/products?page=2")
    assert set(body["results"][0]) == PRODUCT_KEYS


def test_product_list_page_and_page_size(client, stub_selectors) -> None:
    body = client.get("/api/v1/products", {"page": 2, "pageSize": 10}).json()

    assert len(body["results"]) == 10
    assert body["next"] is not None and body["previous"] is not None


def test_filters_combine_and_reach_the_selector(client, stub_selectors) -> None:
    calls, _ = stub_selectors
    response = client.get("/api/v1/products", {"category": "sofas", "maxPriceIls": "2000"})

    assert response.status_code == 200
    assert calls == {"category_slug": "sofas", "max_price_ils": Decimal("2000")}


def test_empty_result_is_200_with_empty_list(client, monkeypatch) -> None:
    monkeypatch.setattr(views.selectors, "list_products", lambda **kwargs: [])
    response = client.get("/api/v1/products", {"category": "no-such-category"})

    assert response.status_code == 200
    assert response.json() == {"count": 0, "next": None, "previous": None, "results": []}


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ({"maxPriceIls": "abc"}, "maxPriceIls"),
        ({"maxPriceIls": "-5"}, "maxPriceIls"),
        ({"category": "كنب"}, "category"),
        ({"pageSize": "500"}, "pageSize"),
    ],
)
def test_invalid_filters_return_400_with_english_message(client, stub_selectors, query, field):
    response = client.get("/api/v1/products", query)
    body = response.json()

    assert response.status_code == 400
    assert body["code"] == "invalid"
    assert body["message"].startswith(f"Invalid {field}: ") and body["message"].isascii()
    assert list(body["fields"]) == [field]


def test_page_out_of_range_returns_json_404(client, stub_selectors) -> None:
    response = client.get("/api/v1/products", {"page": 99})

    assert response.status_code == 404
    assert response.json() == {"message": "Invalid page.", "code": "not_found"}


@pytest.mark.parametrize("product_id", ["not-a-uuid", "123", "%20"])
def test_malformed_product_id_returns_json_404_without_query(client, product_id) -> None:
    # Database access is blocked in unit tests, so any query would raise here.
    response = client.get(f"/api/v1/products/{product_id}")

    assert response.status_code == 404
    assert response.json() == {"message": "Product not found.", "code": "not_found"}


def test_missing_product_returns_json_404(client, monkeypatch) -> None:
    monkeypatch.setattr(views.selectors, "get_visible_product", lambda product_id: None)
    response = client.get(f"/api/v1/products/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["message"] == "Product not found."


def test_product_detail_returns_projection(client, monkeypatch) -> None:
    product = make_product()
    monkeypatch.setattr(views.selectors, "get_visible_product", lambda product_id: product)
    response = client.get(f"/api/v1/products/{product.id}")

    assert response.status_code == 200
    assert response.json()["name"] == "كنبة مودرن ثلاثية"
    assert response.json()["categoryId"] == str(product.category.id)


def test_category_list_projection(client, monkeypatch) -> None:
    category = Category(id=uuid.uuid4(), slug="sofas", name="كنب")
    category.product_count = 4
    monkeypatch.setattr(views.selectors, "active_categories", lambda: [category])
    response = client.get("/api/v1/categories")

    assert response.status_code == 200
    assert response.json() == [
        {"id": str(category.id), "name": "كنب", "slug": "sofas", "productCount": 4}
    ]


@pytest.mark.parametrize("path", ["/api/v1/categories", "/api/v1/products"])
def test_write_methods_are_rejected_with_json_message(client, path) -> None:
    response = client.post(path, {}, format="json")

    assert response.status_code == 405
    assert response.json()["message"] == 'Method "POST" not allowed.'


def test_catalog_is_public_without_credentials(client, stub_selectors) -> None:
    assert client.get("/api/v1/products").status_code == 200
