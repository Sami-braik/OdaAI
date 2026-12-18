"""Read-only catalog queries. Customers see only active products in active categories."""

import uuid
from decimal import Decimal

from django.db.models import Count, Q, QuerySet

from apps.catalog.models import Category, Product


def active_categories() -> QuerySet[Category]:
    """Active categories ordered by name, each annotated with its active product count."""
    return Category.objects.filter(is_active=True).annotate(
        product_count=Count("products", filter=Q(products__is_active=True))
    )


def visible_products() -> QuerySet[Product]:
    return Product.objects.filter(is_active=True, category__is_active=True).select_related(
        "category"
    )


def list_products(
    *,
    category_id: uuid.UUID | None = None,
    category_slug: str | None = None,
    max_price_ils: Decimal | None = None,
) -> QuerySet[Product]:
    """Visible products ordered by SKU; filters combine with AND."""
    products = visible_products()
    if category_id is not None:
        products = products.filter(category_id=category_id)
    if category_slug is not None:
        products = products.filter(category__slug=category_slug)
    if max_price_ils is not None:
        products = products.filter(price_ils__lte=max_price_ils)
    return products.order_by("sku")


def get_visible_product(product_id: uuid.UUID) -> Product | None:
    return visible_products().filter(pk=product_id).first()
