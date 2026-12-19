"""Read-only catalog queries. Customers see only active products in active categories."""

import uuid
from decimal import Decimal

from django.db.models import Count, Q, QuerySet

from apps.catalog.models import Availability, Category, Product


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


def matchable_products(*, supplier: str | None = None) -> QuerySet[Product]:
    """Products the room assistant may propose: visible, purchasable, with real data.

    Out-of-stock products are excluded; made-to-order products stay (the assistant
    explains the wait). Dimensions are positive and prices non-negative by database
    constraints; the filters repeat them so a bad row can never reach the matcher.
    ``supplier`` limits results to one stable supplier identifier (e.g. Oda's).
    """
    products = (
        visible_products()
        .exclude(availability=Availability.OUT_OF_STOCK)
        .filter(width_cm__gt=0, depth_cm__gt=0, height_cm__gt=0, price_ils__gte=0)
    )
    if supplier is not None:
        products = products.filter(supplier=supplier)
    return products.order_by("sku")
