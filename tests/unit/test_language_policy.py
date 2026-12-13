"""System language is English (LTR); catalog content stays Arabic."""

import re
from decimal import Decimal

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import translation

from apps.catalog.admin import CategoryAdminForm, ProductAdminForm
from apps.catalog.models import (
    ODA_SUPPLIER,
    Availability,
    Category,
    FurnitureType,
    Product,
    Style,
    validate_colors,
    validate_styles,
)
from apps.catalog.seed_data import CATEGORIES, DEMO_SUPPLIER, PRODUCTS
from apps.common.views import NOT_READY_MESSAGE

pytestmark = pytest.mark.unit

ARABIC = re.compile(r"[؀-ۿ]")


def test_system_language_is_english_ltr() -> None:
    assert settings.LANGUAGE_CODE == "en-us"
    with translation.override(settings.LANGUAGE_CODE):
        assert translation.get_language_bidi() is False


@pytest.mark.parametrize("model", [Category, Product])
def test_model_labels_and_help_texts_are_english(model) -> None:
    texts = [str(model._meta.verbose_name), str(model._meta.verbose_name_plural)]
    for field in model._meta.get_fields():
        texts += [str(getattr(field, "verbose_name", "")), str(getattr(field, "help_text", ""))]
    assert not [t for t in texts if ARABIC.search(t)]


@pytest.mark.parametrize("choices", [FurnitureType, Availability, Style])
def test_internal_enum_values_and_labels_are_english(choices) -> None:
    for value, label in choices.choices:
        assert re.fullmatch(r"[a-z_]+", value)
        assert not ARABIC.search(str(label))


@pytest.mark.parametrize(
    ("check", "value"),
    [
        (validate_colors, "not a list"),
        (validate_colors, ["بيج", "بيج"]),
        (validate_colors, ["x" * 41]),
        (validate_styles, ["luxury"]),
    ],
)
def test_validation_messages_are_english(check, value) -> None:
    with pytest.raises(ValidationError) as exc:
        check(value)
    assert not ARABIC.search(" ".join(exc.value.messages))


def test_model_clean_message_is_english() -> None:
    with pytest.raises(ValidationError) as exc:
        Product(price_ils=Decimal("100"), old_price_ils=Decimal("90")).clean()
    assert not ARABIC.search(" ".join(exc.value.messages))


def test_api_error_message_is_english() -> None:
    assert not ARABIC.search(NOT_READY_MESSAGE)


@pytest.mark.parametrize(
    ("form", "fields"),
    [
        (CategoryAdminForm, ["name", "description"]),
        (ProductAdminForm, ["name", "description", "colors"]),
    ],
)
def test_arabic_content_fields_use_automatic_text_direction(form, fields) -> None:
    for name in fields:
        assert form.base_fields[name].widget.attrs.get("dir") == "auto", name


def test_admin_form_labels_are_english() -> None:
    for form in (CategoryAdminForm, ProductAdminForm):
        for name, field in form.base_fields.items():
            assert not ARABIC.search(str(field.label or "")), name
            assert not ARABIC.search(re.sub(r"e\.g\..*$", "", str(field.help_text))), name


def test_catalog_content_stays_arabic_and_identifiers_english() -> None:
    for category in CATEGORIES:
        assert ARABIC.search(category.name) and ARABIC.search(category.description)
        assert re.fullmatch(r"[a-z0-9-]+", category.slug)
    for product in PRODUCTS:
        assert ARABIC.search(product.name) and ARABIC.search(product.description)
        assert all(ARABIC.search(color) for color in product.colors)
        assert re.fullmatch(r"[A-Z0-9-]+", product.sku)


def test_supplier_is_a_stable_english_identifier() -> None:
    field = Product._meta.get_field("supplier")

    assert field.default == ODA_SUPPLIER == DEMO_SUPPLIER == "oda"
    for valid in ("oda", "oda-partner", "home_center2"):
        field.run_validators(valid)
    for invalid in ("أوضة", "Oda", "oda store", ""):
        with pytest.raises(ValidationError):
            field.run_validators(invalid) if invalid else field.clean(invalid, None)


def test_product_str_keeps_sku_first_for_ltr_display() -> None:
    product = Product(sku="DEMO-SOFA-001", name="كنبة مودرن ثلاثية")

    assert str(product) == "DEMO-SOFA-001 · كنبة مودرن ثلاثية"
