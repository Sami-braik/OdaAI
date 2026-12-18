"""Synthetic catalog records for integration tests."""

from decimal import Decimal
from typing import Any

from apps.catalog.models import Category, Product


def make_category(**overrides: Any) -> Category:
    values: dict[str, Any] = {"slug": "test-sofas", "name": "كنب اختبار"}
    values.update(overrides)
    return Category.objects.create(**values)


def make_product(category: Category, **overrides: Any) -> Product:
    values: dict[str, Any] = {
        "category": category,
        "sku": "TEST-001",
        "name": "كنبة اختبار",
        "furniture_type": "sofa",
        "width_cm": 200,
        "depth_cm": 90,
        "height_cm": 85,
        "price_ils": Decimal("1999.90"),
        "availability": "in_stock",
        "colors": ["بيج"],
        "styles": ["modern"],
    }
    values.update(overrides)
    return Product.objects.create(**values)
