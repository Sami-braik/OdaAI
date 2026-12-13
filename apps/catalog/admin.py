"""Django Admin for the catalog.

The Admin interface is English and LTR (system language). Catalog content is
Arabic, so the fields that hold it use dir="auto": the browser lays out each
value according to its first strong character (Arabic right to left, Latin
left to right) without switching the whole interface to RTL.
"""

import re

from django import forms
from django.contrib import admin
from django.db.models import Count, QuerySet
from django.http import HttpRequest

from apps.catalog.models import Category, Product, Style

# Latin comma, Arabic comma and newlines all separate entries.
_LIST_SEPARATORS = re.compile(r"[,،\n]")
# Arabic comma joins Arabic content naturally, e.g. "بيج، رمادي فاتح".
_LIST_JOINER = "، "

AUTO_DIR_TEXT = forms.TextInput(attrs={"dir": "auto", "class": "vTextField"})
AUTO_DIR_TEXTAREA = forms.Textarea(attrs={"dir": "auto", "class": "vLargeTextField"})


class CommaSeparatedListField(forms.CharField):
    """Edit a JSON list of strings as comma-separated text."""

    def prepare_value(self, value: object) -> object:
        if isinstance(value, list):
            return _LIST_JOINER.join(str(item) for item in value)
        return value

    def to_python(self, value: object) -> list[str]:
        text = super().to_python(value) or ""
        items: list[str] = []
        seen: set[str] = set()
        for raw in _LIST_SEPARATORS.split(text):
            item = raw.strip()
            if item and item.casefold() not in seen:
                seen.add(item.casefold())
                items.append(item)
        return items


class CategoryAdminForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["slug", "name", "description", "is_active"]
        widgets = {"name": AUTO_DIR_TEXT, "description": AUTO_DIR_TEXTAREA}


class ProductAdminForm(forms.ModelForm):
    image_url = forms.URLField(
        label="Image URL",
        required=False,
        max_length=500,
        assume_scheme="https",
        empty_value=None,  # store NULL, so the API can return imageUrl: null
        help_text="Full public image URL. Leave empty if there is no image.",
    )
    colors = CommaSeparatedListField(
        label="Colors",
        required=False,
        widget=AUTO_DIR_TEXT,
        help_text="Arabic color names separated by commas, e.g. بيج، رمادي فاتح",
    )
    styles = forms.MultipleChoiceField(
        label="Styles",
        required=False,
        choices=Style.choices,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Product
        fields = [
            "sku",
            "name",
            "category",
            "furniture_type",
            "supplier",
            "description",
            "image_url",
            "width_cm",
            "depth_cm",
            "height_cm",
            "seat_count",
            "price_ils",
            "old_price_ils",
            "availability",
            "is_active",
            "colors",
            "styles",
        ]
        widgets = {"name": AUTO_DIR_TEXT, "description": AUTO_DIR_TEXTAREA}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    form = CategoryAdminForm
    list_display = ["name", "slug", "is_active", "product_count", "updated_at"]
    list_editable = ["is_active"]
    list_filter = ["is_active"]
    search_fields = ["name", "slug"]
    readonly_fields = ["id", "created_at", "updated_at"]

    def get_queryset(self, request: HttpRequest) -> QuerySet[Category]:
        return super().get_queryset(request).annotate(_product_count=Count("products"))

    @admin.display(description="products", ordering="_product_count")
    def product_count(self, obj: Category) -> int:
        return obj._product_count

    def get_readonly_fields(self, request: HttpRequest, obj: Category | None = None) -> list[str]:
        # The slug is a stable identifier used by the API: fixed after creation.
        fields = list(super().get_readonly_fields(request, obj))
        return [*fields, "slug"] if obj else fields


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductAdminForm
    list_display = [
        "sku",
        "name",
        "category",
        "furniture_type",
        "price_ils",
        "old_price_ils",
        "availability",
        "is_active",
    ]
    list_editable = ["price_ils", "availability", "is_active"]
    list_filter = ["category", "availability", "furniture_type", "is_active", "supplier"]
    list_select_related = ["category"]
    search_fields = ["sku", "name", "description"]
    readonly_fields = ["id", "created_at", "updated_at"]
    fieldsets = [
        (None, {"fields": ["id", "sku", "name", "category", "furniture_type", "supplier"]}),
        ("Description and image", {"fields": ["description", "image_url"]}),
        ("Dimensions (cm)", {"fields": ["width_cm", "depth_cm", "height_cm", "seat_count"]}),
        (
            "Price and availability",
            {"fields": ["price_ils", "old_price_ils", "availability", "is_active"]},
        ),
        ("Colors and styles", {"fields": ["colors", "styles"]}),
        ("History", {"fields": ["created_at", "updated_at"]}),
    ]

    def get_readonly_fields(self, request: HttpRequest, obj: Product | None = None) -> list[str]:
        # The SKU is a stable identifier: fixed after creation.
        fields = list(super().get_readonly_fields(request, obj))
        return [*fields, "sku"] if obj else fields
