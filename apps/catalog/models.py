"""Catalog data: the only source of product names, prices, dimensions and stock.

Language policy: labels, help texts and validation messages are English (system
language). Catalog content (category and product names, descriptions, colors)
is Arabic business data entered in Django Admin.

Code refers to records only through stable identifiers: UUID primary keys,
Category.slug and Product.sku. Display names are never used in business logic.
"""

import uuid

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q

# Stable internal supplier identifier for Oda's own products.
ODA_SUPPLIER = "oda"
MAX_COLORS = 12
MAX_COLOR_LENGTH = 40


class FurnitureType(models.TextChoices):
    """Same values as the frontend FurnitureType union."""

    SOFA = "sofa", "Sofa"
    ARMCHAIR = "armchair", "Armchair"
    COFFEE_TABLE = "coffee_table", "Coffee table"
    SIDE_TABLE = "side_table", "Side table"
    TV_UNIT = "tv_unit", "TV unit"
    CABINET = "cabinet", "Cabinet"
    BOOKSHELF = "bookshelf", "Bookshelf"
    DINING_TABLE = "dining_table", "Dining table"
    RUG = "rug", "Rug"
    OTHER = "other", "Other"


class Availability(models.TextChoices):
    """Same values as the frontend Availability union."""

    IN_STOCK = "in_stock", "In stock"
    MADE_TO_ORDER = "made_to_order", "Made to order"
    OUT_OF_STOCK = "out_of_stock", "Out of stock"


class Style(models.TextChoices):
    """Same values as the frontend Style union."""

    MODERN = "modern", "Modern"
    SIMPLE = "simple", "Simple"
    CLASSIC = "classic", "Classic"
    WARM = "warm", "Warm"


def validate_colors(value: object) -> None:
    """A JSON list of unique, trimmed, non-empty color labels."""
    if not isinstance(value, list):
        raise ValidationError("Colors must be a list.", code="invalid_colors")
    if len(value) > MAX_COLORS:
        raise ValidationError(f"At most {MAX_COLORS} colors are allowed.", code="invalid_colors")
    for item in value:
        if not isinstance(item, str) or not item.strip() or item != item.strip():
            raise ValidationError("Each color must be non-empty text.", code="invalid_colors")
        if len(item) > MAX_COLOR_LENGTH:
            raise ValidationError(
                f"Each color must be at most {MAX_COLOR_LENGTH} characters.",
                code="invalid_colors",
            )
    if len({item.casefold() for item in value}) != len(value):
        raise ValidationError("Colors must not repeat.", code="invalid_colors")


def validate_styles(value: object) -> None:
    """A JSON list of unique Style values."""
    if not isinstance(value, list):
        raise ValidationError("Styles must be a list.", code="invalid_styles")
    if any(item not in Style.values for item in value):
        raise ValidationError("Unknown style.", code="invalid_styles")
    if len(set(value)) != len(value):
        raise ValidationError("Styles must not repeat.", code="invalid_styles")


class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(
        "slug",
        max_length=60,
        unique=True,
        help_text="Stable English identifier used in URLs and filters. "
        "Read-only after creation; renaming the category does not change it.",
    )
    name = models.CharField("name", max_length=120, help_text="Display name (Arabic).")
    description = models.TextField("description", blank=True, help_text="Arabic description.")
    is_active = models.BooleanField(
        "active", default=True, help_text="Inactive categories are hidden from customers."
    )
    created_at = models.DateTimeField("created at", auto_now_add=True)
    updated_at = models.DateTimeField("updated at", auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "category"
        verbose_name_plural = "categories"
        constraints = [
            models.CheckConstraint(condition=~Q(slug=""), name="catalog_category_slug_not_blank"),
            models.CheckConstraint(condition=~Q(name=""), name="catalog_category_name_not_blank"),
        ]

    def __str__(self) -> str:
        return self.name


class Product(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.ForeignKey(
        Category,
        verbose_name="category",
        on_delete=models.PROTECT,
        related_name="products",
    )
    sku = models.CharField(
        "SKU",
        max_length=40,
        unique=True,
        help_text="Stable English product identifier. "
        "Read-only after creation; renaming the product does not change it.",
    )
    name = models.CharField("name", max_length=200, help_text="Display name (Arabic).")
    description = models.TextField(
        "description", blank=True, help_text="Customer-facing description (Arabic)."
    )
    furniture_type = models.CharField(
        "furniture type", max_length=20, choices=FurnitureType.choices
    )
    supplier = models.CharField(
        "supplier",
        max_length=100,
        default=ODA_SUPPLIER,
        validators=[
            RegexValidator(
                r"^[a-z0-9]+(?:[_-][a-z0-9]+)*$",
                "Use a lowercase English supplier identifier, e.g. oda.",
            )
        ],
        help_text='Stable English supplier identifier. Oda products use "oda".',
    )
    # NULL is the single "no image" value (the API contract uses imageUrl: null);
    # the admin form stores empty input as NULL, never "".
    image_url = models.URLField("image URL", max_length=500, null=True, blank=True)  # noqa: DJ001
    width_cm = models.PositiveIntegerField("width (cm)")
    depth_cm = models.PositiveIntegerField("depth (cm)")
    height_cm = models.PositiveIntegerField("height (cm)")
    price_ils = models.DecimalField("price (ILS)", max_digits=12, decimal_places=2)
    old_price_ils = models.DecimalField(
        "old price (ILS)",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Price before discount. Leave empty when there is no discount.",
    )
    availability = models.CharField(
        "availability",
        max_length=20,
        choices=Availability.choices,
        default=Availability.IN_STOCK,
    )
    colors = models.JSONField("colors", default=list, blank=True, validators=[validate_colors])
    styles = models.JSONField("styles", default=list, blank=True, validators=[validate_styles])
    seat_count = models.PositiveSmallIntegerField(
        "seat count", null=True, blank=True, help_text="Leave empty for non-seating items."
    )
    is_active = models.BooleanField(
        "active", default=True, help_text="Inactive products are hidden from customers."
    )
    created_at = models.DateTimeField("created at", auto_now_add=True)
    updated_at = models.DateTimeField("updated at", auto_now=True)

    class Meta:
        ordering = ["sku"]
        verbose_name = "product"
        verbose_name_plural = "products"
        indexes = [
            models.Index(fields=["category", "is_active"], name="catalog_prod_cat_active_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=~Q(sku=""), name="catalog_product_sku_not_blank"),
            models.CheckConstraint(condition=~Q(name=""), name="catalog_product_name_not_blank"),
            models.CheckConstraint(
                condition=Q(width_cm__gt=0) & Q(depth_cm__gt=0) & Q(height_cm__gt=0),
                name="catalog_product_dimensions_positive",
            ),
            models.CheckConstraint(
                condition=Q(price_ils__gte=0), name="catalog_product_price_non_negative"
            ),
            models.CheckConstraint(
                condition=Q(old_price_ils__isnull=True) | Q(old_price_ils__gt=F("price_ils")),
                name="catalog_product_old_price_above_price",
            ),
            models.CheckConstraint(
                condition=Q(availability__in=Availability.values),
                name="catalog_product_availability_valid",
            ),
            models.CheckConstraint(
                condition=Q(furniture_type__in=FurnitureType.values),
                name="catalog_product_furniture_type_valid",
            ),
            models.CheckConstraint(
                condition=Q(seat_count__isnull=True) | Q(seat_count__gt=0),
                name="catalog_product_seat_count_positive",
            ),
        ]

    def __str__(self) -> str:
        # SKU first: an LTR prefix keeps the Arabic name in correct visual order
        # inside the English (LTR) admin, e.g. in dropdowns and breadcrumbs.
        return f"{self.sku} · {self.name}"

    def clean(self) -> None:
        super().clean()
        if (
            self.old_price_ils is not None
            and self.price_ils is not None
            and self.old_price_ils <= self.price_ils
        ):
            raise ValidationError(
                {"old_price_ils": "Old price must be higher than the current price."}
            )
