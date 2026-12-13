"""Explicit camelCase projections of catalog records and query validation.

Output matches the frontend ``Product`` interface (docs/reference/TYPES.md):
string IDs, JSON numbers for prices and dimensions, null for missing image and
old price, Arabic content returned exactly as stored.
"""

import re
import uuid
from decimal import Decimal

from rest_framework import serializers

PRICE_MAX_DIGITS = 12
PRICE_DECIMAL_PLACES = 2
MAX_PAGE_SIZE = 50
_SLUG = re.compile(r"^[-a-zA-Z0-9_]{1,60}$")


class PriceField(serializers.Field):
    """Decimal ILS price as a JSON number: 1850.00 -> 1850, 1999.90 -> 1999.9."""

    def to_representation(self, value: Decimal) -> int | float:
        if value == value.to_integral_value():
            return int(value)
        return float(value)


class CategorySerializer(serializers.Serializer):
    id = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    slug = serializers.CharField(read_only=True)
    productCount = serializers.IntegerField(source="product_count", read_only=True)


class ProductSerializer(serializers.Serializer):
    """Frontend Product, plus description (owner decision)."""

    id = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    category = serializers.CharField(source="category.name", read_only=True)
    description = serializers.CharField(read_only=True)
    imageUrl = serializers.CharField(source="image_url", read_only=True, allow_null=True)
    widthCm = serializers.IntegerField(source="width_cm", read_only=True)
    depthCm = serializers.IntegerField(source="depth_cm", read_only=True)
    heightCm = serializers.IntegerField(source="height_cm", read_only=True)
    priceIls = PriceField(source="price_ils", read_only=True)
    oldPriceIls = PriceField(source="old_price_ils", read_only=True, allow_null=True)
    colors = serializers.ListField(child=serializers.CharField(), read_only=True)
    availability = serializers.CharField(read_only=True)


class ProductDetailSerializer(ProductSerializer):
    """Detail adds the category ID and styles (docs/05-HTTP.md)."""

    categoryId = serializers.CharField(source="category_id", read_only=True)
    styles = serializers.ListField(child=serializers.CharField(), read_only=True)


class ProductQuerySerializer(serializers.Serializer):
    """Query string for GET /products. Unknown parameters are ignored."""

    category = serializers.CharField(required=False, trim_whitespace=True, max_length=60)
    maxPriceIls = serializers.DecimalField(
        required=False,
        max_digits=PRICE_MAX_DIGITS,
        decimal_places=PRICE_DECIMAL_PLACES,
        min_value=Decimal("0"),
    )
    page = serializers.IntegerField(required=False, min_value=1)
    pageSize = serializers.IntegerField(required=False, min_value=1, max_value=MAX_PAGE_SIZE)

    def validate_category(self, value: str) -> str:
        if _parse_uuid(value) is None and not _SLUG.fullmatch(value):
            raise serializers.ValidationError("Use a category slug or UUID.")
        return value

    def category_filter(self) -> dict[str, object]:
        """Selector keyword for the validated category: a UUID or a slug."""
        value = self.validated_data.get("category")
        if value is None:
            return {}
        parsed = _parse_uuid(value)
        return {"category_id": parsed} if parsed else {"category_slug": value}


def _parse_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None
