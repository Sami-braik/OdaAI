from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command

from apps.catalog.admin import CommaSeparatedListField
from apps.catalog.models import Product, validate_colors, validate_styles

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("value", [[], ["بيج"], ["بيج", "رمادي فاتح"]])
def test_valid_colors(value) -> None:
    validate_colors(value)


@pytest.mark.parametrize(
    "value",
    [
        "بيج",  # not a list
        None,
        [1],
        [""],
        ["  "],
        [" بيج"],  # untrimmed
        ["بيج", "بيج"],
        ["Beige", "beige"],
        ["x" * 41],
        [f"c{i}" for i in range(13)],
    ],
)
def test_invalid_colors(value) -> None:
    with pytest.raises(ValidationError):
        validate_colors(value)


@pytest.mark.parametrize("value", [[], ["modern"], ["modern", "warm", "simple", "classic"]])
def test_valid_styles(value) -> None:
    validate_styles(value)


@pytest.mark.parametrize("value", ["modern", ["luxury"], ["modern", "modern"], [None]])
def test_invalid_styles(value) -> None:
    with pytest.raises(ValidationError):
        validate_styles(value)


@pytest.mark.parametrize(
    ("old_price", "valid"),
    [(None, True), (Decimal("120"), True), (Decimal("100"), False), (Decimal("90"), False)],
)
def test_old_price_must_exceed_price(old_price, valid: bool) -> None:
    product = Product(price_ils=Decimal("100"), old_price_ils=old_price)

    if valid:
        product.clean()
    else:
        with pytest.raises(ValidationError) as exc:
            product.clean()
        assert "old_price_ils" in exc.value.message_dict


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", []),
        ("بيج", ["بيج"]),
        ("بيج، رمادي", ["بيج", "رمادي"]),
        ("بيج, رمادي ,  , أسود", ["بيج", "رمادي", "أسود"]),
        ("بيج\nرمادي", ["بيج", "رمادي"]),
        ("Beige, beige, رمادي", ["Beige", "رمادي"]),
    ],
)
def test_admin_comma_list_field_parses_to_clean_list(text: str, expected: list[str]) -> None:
    assert CommaSeparatedListField(required=False).clean(text) == expected


def test_admin_comma_list_field_renders_list_as_text() -> None:
    assert CommaSeparatedListField().prepare_value(["بيج", "رمادي"]) == "بيج، رمادي"


def test_seed_command_refuses_without_debug_before_touching_the_database() -> None:
    # Test settings run with DEBUG=False; database access is blocked in unit
    # tests, so reaching the database would raise a different error.
    with pytest.raises(CommandError, match="DEBUG=False"):
        call_command("seed_catalog")
