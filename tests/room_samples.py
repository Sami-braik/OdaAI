"""Synthetic Room Assistant inputs and images for tests. No real user data."""

import copy
import io
import os
import uuid

from PIL import Image

PHOTO_IDS = ["7f1c1c52-8a4e-4a0c-9d0e-2b1f4f5a6b01", "7f1c1c52-8a4e-4a0c-9d0e-2b1f4f5a6b02"]

_REQUEST = {
    "photoIds": PHOTO_IDS,
    "room": {
        "shape": "rectangle",
        "lengthCm": 450,
        "widthCm": 380,
        "heightCm": None,
        "openings": [
            {"id": "o1", "kind": "door", "wall": "bottom", "offsetCm": 40, "widthCm": 90},
            {"id": "o2", "kind": "window", "wall": "left", "offsetCm": 110, "widthCm": 140},
        ],
        "fixedElements": [{"id": "x1", "label": "عمود في الزاوية", "wall": "top"}],
    },
    "furniture": [
        {"id": "f1", "type": "sofa", "label": "كنبة", "widthCm": 230, "depthCm": 95,
         "dimsUnknown": False, "decision": "move"},
        {"id": "f2", "type": "armchair", "label": "كرسي منفرد", "widthCm": None, "depthCm": None,
         "dimsUnknown": True, "decision": "move"},
        {"id": "f3", "type": "tv_unit", "label": "وحدة تلفاز", "widthCm": 180, "depthCm": 45,
         "dimsUnknown": False, "decision": "keep"},
        {"id": "f4", "type": "coffee_table", "label": "طاولة وسط", "widthCm": 120, "depthCm": 65,
         "dimsUnknown": False, "decision": "replace"},
    ],
    "goal": "family_guests",
    "usage": {"hasKids": True, "receivesGuests": True, "keepWalkway": True, "notes": "غرفتي ضيقة"},
    "preferences": {
        "budgetMaxIls": 2000,
        "noBudget": False,
        "odaOnly": True,
        "styles": ["modern"],
        "colors": ["بيج"],
        "avoid": "",
    },
}  # fmt: skip


def room_request(**overrides) -> dict:
    """A valid RoomRequest (as the frontend sends it); top-level keys can be overridden."""
    data = copy.deepcopy(_REQUEST)
    data.update(copy.deepcopy(overrides))
    return data


def image_bytes(fmt: str = "JPEG", size=(64, 48), color=(200, 180, 150), **save_kwargs) -> bytes:
    mode = "RGBA" if fmt == "PNG" else "RGB"
    out = io.BytesIO()
    Image.new(mode, size, color).save(out, format=fmt, **save_kwargs)
    return out.getvalue()


def noisy_png(size=(300, 300)) -> bytes:
    """Incompressible pixels, so the encoded file is large."""
    out = io.BytesIO()
    Image.frombytes("RGB", size, os.urandom(size[0] * size[1] * 3)).save(out, format="PNG")
    return out.getvalue()


def new_uuid() -> str:
    return str(uuid.uuid4())
