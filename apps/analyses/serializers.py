"""Write serializers for the Room Assistant: the frontend RoomRequest and ConfirmRequest.

Keys are the frontend's camelCase names. Undeclared keys, string booleans and
non-finite numbers are rejected. Messages are English (system language).
"""

import math
import re
from typing import Any

from rest_framework import serializers

CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
WALLS = ["top", "bottom", "left", "right"]
FURNITURE_TYPES = [
    "sofa", "armchair", "coffee_table", "side_table", "tv_unit",
    "cabinet", "bookshelf", "dining_table", "rug", "other",
]  # fmt: skip
DECISIONS = ["keep", "move", "replace"]
GOALS = ["more_space", "more_seating", "family_guests", "tv_focus", "reading_storage"]
STYLES = ["modern", "simple", "classic", "warm"]

ROOM_SIDE_MIN, ROOM_SIDE_MAX = 150, 2000
ROOM_HEIGHT_MIN, ROOM_HEIGHT_MAX = 200, 600
FURNITURE_SIDE_MAX = 1000
BUDGET_MAX_ILS = 1_000_000
MAX_PHOTOS, MAX_OPENINGS, MAX_FIXED, MAX_FURNITURE = 8, 20, 20, 40
MAX_COLORS, MAX_COLOR_LENGTH = 12, 40
LABEL_MAX, NOTES_MAX, AVOID_MAX, ANSWER_TEXT_MAX = 80, 1000, 200, 500


class StrictSerializer(serializers.Serializer):
    """Rejects keys the contract does not declare."""

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict):
            unknown = sorted(set(data) - set(self.fields))
            if unknown:
                raise serializers.ValidationError({key: ["Unknown field."] for key in unknown})
        return super().to_internal_value(data)


class StrictBooleanField(serializers.Field):
    default_error_messages = {"invalid": "Must be true or false."}

    def to_internal_value(self, data: Any) -> bool:
        if not isinstance(data, bool):
            self.fail("invalid")
        return data

    def to_representation(self, value: bool) -> bool:
        return value


class NumberField(serializers.Field):
    """A finite JSON number (not a string, not a boolean). Integral values become int."""

    default_error_messages = {
        "invalid": "Must be a number.",
        "min": "Must be at least {limit}.",
        "positive": "Must be greater than 0.",
        "max": "Must be at most {limit}.",
    }

    def __init__(self, *, min_value=None, positive=False, max_value=None, **kwargs):
        self.min_value, self.positive, self.max_value = min_value, positive, max_value
        super().__init__(**kwargs)

    def to_internal_value(self, data: Any) -> int | float:
        if isinstance(data, bool) or not isinstance(data, int | float) or not math.isfinite(data):
            self.fail("invalid")
        if self.positive and data <= 0:
            self.fail("positive")
        if self.min_value is not None and data < self.min_value:
            self.fail("min", limit=self.min_value)
        if self.max_value is not None and data > self.max_value:
            self.fail("max", limit=self.max_value)
        return int(data) if float(data).is_integer() else float(data)

    def to_representation(self, value: int | float) -> int | float:
        return value


class ClientIdField(serializers.CharField):
    """Opaque, case-sensitive client ID such as "f1" (scoped to one analysis)."""

    def __init__(self, **kwargs):
        super().__init__(max_length=64, trim_whitespace=False, **kwargs)

    def to_internal_value(self, data: Any) -> str:
        value = super().to_internal_value(data)
        if not CLIENT_ID.fullmatch(value):
            raise serializers.ValidationError("Use 1-64 letters, digits, '-' or '_'.")
        return value


class LabelField(serializers.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault("max_length", LABEL_MAX)
        super().__init__(trim_whitespace=True, **kwargs)


def _unique_ids(items: list[dict], what: str) -> None:
    ids = [item["id"] for item in items]
    if len(ids) != len(set(ids)):
        raise serializers.ValidationError(f"{what} IDs must be unique.")


# ---------- RoomRequest ----------


class OpeningSerializer(StrictSerializer):
    id = ClientIdField()
    kind = serializers.ChoiceField(choices=["door", "window"])
    wall = serializers.ChoiceField(choices=WALLS)
    offsetCm = NumberField(min_value=0, max_value=ROOM_SIDE_MAX)
    widthCm = NumberField(positive=True, max_value=ROOM_SIDE_MAX)


class FixedElementSerializer(StrictSerializer):
    id = ClientIdField()
    label = LabelField()
    wall = serializers.ChoiceField(choices=WALLS, allow_null=True)


class RoomSerializer(StrictSerializer):
    shape = serializers.ChoiceField(choices=["rectangle"])
    lengthCm = NumberField(min_value=ROOM_SIDE_MIN, max_value=ROOM_SIDE_MAX)
    widthCm = NumberField(min_value=ROOM_SIDE_MIN, max_value=ROOM_SIDE_MAX)
    heightCm = NumberField(min_value=ROOM_HEIGHT_MIN, max_value=ROOM_HEIGHT_MAX, allow_null=True)
    openings = OpeningSerializer(many=True, max_length=MAX_OPENINGS)
    fixedElements = FixedElementSerializer(many=True, max_length=MAX_FIXED)

    def validate_openings(self, openings: list[dict]) -> list[dict]:
        _unique_ids(openings, "Opening")
        if not any(o["kind"] == "door" for o in openings):
            raise serializers.ValidationError("Add at least one door.")
        return openings

    def validate_fixedElements(self, elements: list[dict]) -> list[dict]:
        _unique_ids(elements, "Fixed element")
        return elements

    def validate(self, attrs: dict) -> dict:
        errors = {}
        spans: dict[str, list[tuple[float, float, int]]] = {wall: [] for wall in WALLS}
        for index, opening in enumerate(attrs["openings"]):
            wall_length = (
                attrs["lengthCm"] if opening["wall"] in ("top", "bottom") else attrs["widthCm"]
            )
            end = opening["offsetCm"] + opening["widthCm"]
            if end > wall_length:
                errors[f"openings.{index}"] = [
                    f"The opening extends past the end of the {opening['wall']} wall "
                    f"({end:g} cm > {wall_length:g} cm)."
                ]
                continue
            for start, stop, other in spans[opening["wall"]]:
                # Touching edges are allowed; a positive-length overlap is not.
                if opening["offsetCm"] < stop and start < end:
                    errors[f"openings.{index}"] = [f"The opening overlaps opening {other + 1}."]
                    break
            spans[opening["wall"]].append((opening["offsetCm"], end, index))
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class FurnitureSerializer(StrictSerializer):
    id = ClientIdField()
    type = serializers.ChoiceField(choices=FURNITURE_TYPES)
    label = LabelField()
    widthCm = NumberField(positive=True, max_value=FURNITURE_SIDE_MAX, allow_null=True)
    depthCm = NumberField(positive=True, max_value=FURNITURE_SIDE_MAX, allow_null=True)
    dimsUnknown = StrictBooleanField()
    decision = serializers.ChoiceField(choices=DECISIONS)

    def validate(self, attrs: dict) -> dict:
        width, depth = attrs["widthCm"], attrs["depthCm"]
        if attrs["dimsUnknown"]:
            if width is not None or depth is not None:
                raise serializers.ValidationError(
                    "When dimsUnknown is true, widthCm and depthCm must be null."
                )
        elif width is None or depth is None:
            raise serializers.ValidationError(
                "Enter both widthCm and depthCm, or set dimsUnknown to true."
            )
        return attrs


class UsageSerializer(StrictSerializer):
    hasKids = StrictBooleanField()
    receivesGuests = StrictBooleanField()
    keepWalkway = StrictBooleanField()
    notes = serializers.CharField(allow_blank=True, max_length=NOTES_MAX, trim_whitespace=True)


class PreferencesSerializer(StrictSerializer):
    budgetMaxIls = NumberField(positive=True, max_value=BUDGET_MAX_ILS, allow_null=True)
    noBudget = StrictBooleanField()
    odaOnly = StrictBooleanField()
    styles = serializers.ListField(
        child=serializers.ChoiceField(choices=STYLES), max_length=len(STYLES)
    )
    colors = serializers.ListField(
        child=serializers.CharField(max_length=MAX_COLOR_LENGTH, trim_whitespace=True),
        max_length=MAX_COLORS,
    )
    avoid = serializers.CharField(allow_blank=True, max_length=AVOID_MAX, trim_whitespace=True)

    def validate_styles(self, styles: list[str]) -> list[str]:
        if len(set(styles)) != len(styles):
            raise serializers.ValidationError("Styles must not repeat.")
        return styles

    def validate_colors(self, colors: list[str]) -> list[str]:
        if len({c.casefold() for c in colors}) != len(colors):
            raise serializers.ValidationError("Colors must not repeat.")
        return colors

    def validate(self, attrs: dict) -> dict:
        if attrs["noBudget"] and attrs["budgetMaxIls"] is not None:
            raise serializers.ValidationError(
                {"budgetMaxIls": ["Must be null when noBudget is true."]}
            )
        if not attrs["noBudget"] and attrs["budgetMaxIls"] is None:
            raise serializers.ValidationError(
                {"budgetMaxIls": ["Enter a budget, or set noBudget to true."]}
            )
        return attrs


class RoomRequestSerializer(StrictSerializer):
    photoIds = serializers.ListField(
        child=serializers.UUIDField(format="hex_verbose"), min_length=1, max_length=MAX_PHOTOS
    )
    room = RoomSerializer()
    furniture = FurnitureSerializer(many=True, max_length=MAX_FURNITURE)
    goal = serializers.ChoiceField(choices=GOALS)
    usage = UsageSerializer()
    preferences = PreferencesSerializer()
    # Explicit per-request consent to send the photos to the external vision
    # provider. Optional for older clients; absent means no consent.
    aiConsent = StrictBooleanField(required=False, default=False)

    def validate_photoIds(self, ids: list) -> list:
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Photo IDs must be unique.")
        return ids

    def validate_furniture(self, items: list[dict]) -> list[dict]:
        _unique_ids(items, "Furniture")
        return items

    def snapshot(self) -> dict:
        """The validated request as plain JSON-ready data (UUIDs as strings)."""
        data = dict(self.validated_data)
        data["photoIds"] = [str(photo_id) for photo_id in data["photoIds"]]
        return _plain(data)


# ---------- ConfirmRequest ----------


class ConfirmationSerializer(StrictSerializer):
    itemId = serializers.CharField(max_length=64, trim_whitespace=False)
    status = serializers.ChoiceField(choices=["confirmed", "rejected"])


class AnswerSerializer(StrictSerializer):
    questionId = serializers.CharField(max_length=100, trim_whitespace=False)
    # Unanswered questions are omitted by the client, so a blank value is an error.
    value = serializers.CharField(max_length=ANSWER_TEXT_MAX, trim_whitespace=True)


class ConfirmRequestSerializer(StrictSerializer):
    confirmations = ConfirmationSerializer(many=True, max_length=100)
    answers = AnswerSerializer(many=True, max_length=100)

    def validate_confirmations(self, items: list[dict]) -> list[dict]:
        ids = [item["itemId"] for item in items]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Each detected item can be confirmed only once.")
        return items

    def validate_answers(self, items: list[dict]) -> list[dict]:
        ids = [item["questionId"] for item in items]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Each question can be answered only once.")
        return items


def _plain(value: Any) -> Any:
    """OrderedDict/ReturnDict -> dict, recursively, for JSON snapshots."""
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value
