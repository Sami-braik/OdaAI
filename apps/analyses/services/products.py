"""Catalog snapshot for product matching: ORM rows -> plain domain records.

Retrieval stays in ``apps.catalog.selectors``; matching stays in the pure
``apps.analyses.domain.matching`` module. This adapter only converts.
"""

from apps.analyses.domain.matching import CatalogProduct
from apps.catalog.models import ODA_SUPPLIER, Product
from apps.catalog.selectors import matchable_products


def catalog_for(confirmed: dict) -> list[CatalogProduct]:
    supplier = ODA_SUPPLIER if confirmed["preferences"]["odaOnly"] else None
    return [to_catalog_product(p) for p in matchable_products(supplier=supplier)]


def to_catalog_product(product: Product) -> CatalogProduct:
    return CatalogProduct(
        id=str(product.id),
        sku=product.sku,
        name=product.name,
        category=product.category.name,
        furniture_type=product.furniture_type,
        width=product.width_cm,
        depth=product.depth_cm,
        height=product.height_cm,
        price=product.price_ils,
        old_price=product.old_price_ils,
        colors=tuple(product.colors),
        styles=tuple(product.styles),
        availability=product.availability,
        seat_count=product.seat_count,
        image_url=product.image_url,
        supplier=product.supplier,
    )
