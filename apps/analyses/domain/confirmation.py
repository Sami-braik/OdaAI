"""Pure validation of a ConfirmRequest against the issued understanding, and
application of the answers to a copy of the request (the original is preserved).
"""

import copy
import hashlib
import json
from decimal import Decimal, InvalidOperation

# Arabic-Indic and Extended (Persian) digits, Arabic decimal and thousands separators.
_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬",
    "01234567890123456789.,",
)


class ConfirmationError(ValueError):
    """Invalid confirmation. ``field`` is a dotted path for the error envelope."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def normalize_confirmation(
    command: dict, *, detected_items: list[dict], bindings: dict[str, dict]
) -> dict:
    """Checks IDs, low-confidence decisions and answer values.

    Returns ``{"confirmations": {itemId: status}, "answers": {questionId: value}}``
    with canonical values (numbers as int/float, choices as their internal value).
    """
    known_items = {item["id"]: item for item in detected_items}
    confirmations: dict[str, str] = {}
    for index, item in enumerate(command["confirmations"]):
        if item["itemId"] not in known_items:
            raise ConfirmationError(f"confirmations.{index}.itemId", "Unknown detected item.")
        confirmations[item["itemId"]] = item["status"]
    for item in detected_items:
        if item["confidence"] == "low" and item["id"] not in confirmations:
            raise ConfirmationError(
                "confirmations", f"Confirm or reject the low-confidence item {item['id']}."
            )

    answers: dict[str, object] = {}
    for index, answer in enumerate(command["answers"]):
        binding = bindings.get(answer["questionId"])
        if binding is None:
            raise ConfirmationError(f"answers.{index}.questionId", "Unknown question.")
        try:
            answers[answer["questionId"]] = _answer_value(answer["value"], binding)
        except ValueError as exc:
            raise ConfirmationError(f"answers.{index}.value", str(exc)) from None
    return {
        "confirmations": dict(sorted(confirmations.items())),
        "answers": dict(sorted(answers.items())),
    }


def confirmation_hash(normalized: dict) -> str:
    canonical = json.dumps(normalized, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _answer_value(raw: str, binding: dict) -> object:
    value = raw.strip()
    if binding["type"] == "choice":
        if value not in binding["options"]:
            raise ValueError("Choose one of the offered options.")
        return binding["options"][value]
    if binding["type"] == "text":
        return value
    return _number(value, binding)


def _number(raw: str, binding: dict) -> int | float:
    text = raw.translate(_DIGITS).replace(",", "").strip()
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ValueError("Enter a number.") from None
    if not number.is_finite():
        raise ValueError("Enter a number.")
    low, high = Decimal(binding["min"]), Decimal(binding["max"])
    if binding.get("exclusive_min") and number <= low:
        raise ValueError(f"Must be greater than {low}.")
    if number < low:
        raise ValueError(f"Must be at least {low}.")
    if number > high:
        raise ValueError(f"Must be at most {high}.")
    if binding.get("integer") and number != number.to_integral_value():
        raise ValueError("Enter a whole number.")
    return int(number) if number == number.to_integral_value() else float(number)


def apply_answers(request: dict, normalized: dict, bindings: dict[str, dict]) -> dict:
    """The confirmed information: a deep copy of the request plus the answers.

    Each furniture item gains ``widthSource``/``depthSource`` ("entered",
    "answered" or "unknown") and ``currentWall`` (wall, "center" or None).
    """
    confirmed = copy.deepcopy(request)
    room = confirmed["room"]
    furniture = {item["id"]: item for item in confirmed["furniture"]}
    fixed = {element["id"]: element for element in room["fixedElements"]}
    for item in furniture.values():
        for side in ("width", "depth"):
            known = item[f"{side}Cm"] is not None
            item[f"{side}Source"] = "entered" if known else "unknown"
        item["currentWall"] = None
    extra = {
        "windowReported": None,
        "preferredTvWall": None,
        "seatsTarget": None,
        "storageNeeds": None,
        # Objects seen in the photos that the user says are present but never
        # measured: reported as unverified, never placed or assumed.
        "unlisted": [],
    }
    room["heightSource"] = "entered" if room["heightCm"] is not None else "unknown"

    for question_id, value in normalized["answers"].items():
        binding = bindings[question_id]
        kind, target = binding["kind"], binding.get("target")
        if kind in ("furniture_width", "furniture_depth") and target in furniture:
            side = "width" if kind == "furniture_width" else "depth"
            furniture[target][f"{side}Cm"] = value
            furniture[target][f"{side}Source"] = "answered"
        elif kind == "furniture_wall" and target in furniture:
            furniture[target]["currentWall"] = value
        elif kind == "fixed_wall" and target in fixed:
            fixed[target]["wall"] = None if value == "center" else value
            fixed[target]["inCenter"] = value == "center"
        elif kind == "room_height":
            room["heightCm"] = value
            room["heightSource"] = "answered"
        elif kind == "window_presence":
            extra["windowReported"] = value == "present"
        elif kind == "tv_wall":
            extra["preferredTvWall"] = None if value == "undecided" else value
        elif kind == "seating_target":
            extra["seatsTarget"] = value
        elif kind == "storage_needs":
            extra["storageNeeds"] = value
        elif kind in ("unlisted_furniture", "unlisted_obstacle") and value in ("stays", "present"):
            extra["unlisted"].append(
                {"label": binding["label"], "fixed": kind == "unlisted_obstacle"}
            )

    for item in furniture.values():
        item["dimsUnknown"] = item["widthCm"] is None or item["depthCm"] is None
    confirmed["answers"] = extra
    confirmed["confirmations"] = normalized["confirmations"]
    return confirmed
