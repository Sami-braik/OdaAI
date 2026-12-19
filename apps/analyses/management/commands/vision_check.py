"""Manual check of the configured vision provider with ONE explicitly chosen image.

    python manage.py vision_check --image path/to/demo-room.jpg            # dry run
    python manage.py vision_check --image path/to/demo-room.jpg --send     # one real request

Use only a non-sensitive demonstration photo (no people, documents or
addresses). The image is validated like an upload, re-encoded without metadata
and sent with a synthetic room description. Nothing is written to the
database. The API key is never printed. Each --send counts against the free tier.
"""

import json
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.analyses.domain import vision
from apps.analyses.domain.understanding import build_understanding
from apps.analyses.services import vision as service
from apps.uploads.images import ImageRejected, sanitize_image

DEMO_REQUEST = {
    "photoIds": [],
    "room": {
        "shape": "rectangle", "lengthCm": 450, "widthCm": 380, "heightCm": None,
        "openings": [
            {"id": "o1", "kind": "door", "wall": "bottom", "offsetCm": 40, "widthCm": 90},
            {"id": "o2", "kind": "window", "wall": "left", "offsetCm": 110, "widthCm": 140},
        ],
        "fixedElements": [],
    },
    "furniture": [
        {"id": "f1", "type": "sofa", "label": "كنبة", "widthCm": 220, "depthCm": 90,
         "dimsUnknown": False, "decision": "move"},
        {"id": "f2", "type": "coffee_table", "label": "طاولة وسط", "widthCm": 100, "depthCm": 50,
         "dimsUnknown": False, "decision": "move"},
    ],
    "goal": "more_space",
    "usage": {"hasKids": False, "receivesGuests": True, "keepWalkway": True, "notes": ""},
    "preferences": {"budgetMaxIls": 2000, "noBudget": False, "odaOnly": True, "styles": [],
                    "colors": [], "avoid": ""},
    "aiConsent": True,
}  # fmt: skip


class Command(BaseCommand):
    help = "Send one explicitly chosen demo image to the configured vision provider (manual check)."

    def add_arguments(self, parser):
        parser.add_argument("--image", required=True, help="Path to a non-sensitive demo photo.")
        parser.add_argument(
            "--send", action="store_true", help="Actually send one request (otherwise dry run)."
        )

    def handle(self, *args, image: str, send: bool, **options):
        provider = service.configured_provider()
        if provider is None:
            missing = [
                name
                for name, ok in (
                    ("AI_ENABLED=true", settings.AI_ENABLED),
                    ("AI_PROVIDER=gemini", settings.AI_PROVIDER == "gemini"),
                    ("AI_MODEL", bool(settings.AI_MODEL)),
                    ("GEMINI_API_KEY", bool(settings.GEMINI_API_KEY)),
                )
                if not ok
            ]
            raise CommandError(f"Vision provider is not configured. Missing: {', '.join(missing)}.")

        path = Path(image)
        if not path.is_file():
            raise CommandError("Image file not found.")
        try:
            with path.open("rb") as handle:
                clean = sanitize_image(
                    handle,
                    max_bytes=settings.PHOTO_MAX_FILE_BYTES,
                    max_pixels=settings.PHOTO_MAX_PIXELS,
                )
        except ImageRejected as exc:
            raise CommandError(f"Image rejected: {exc}") from None
        prepared = service.prepare_image(clean.content, max_side=settings.AI_IMAGE_MAX_SIDE)
        prompt = vision.build_prompt(DEMO_REQUEST, image_count=1)

        self.stdout.write(
            f"Provider: {provider.name}, model: {provider.model}, timeout: "
            f"{settings.AI_TIMEOUT_SECONDS} s, max output tokens: {settings.AI_MAX_OUTPUT_TOKENS}."
        )
        self.stdout.write(
            f"Image to send: {len(prepared.data)} bytes JPEG (metadata removed); "
            f"prompt: {len(prompt.text)} characters of synthetic room facts."
        )
        if not send:
            self.stdout.write("Dry run: nothing was sent. Add --send to make one real request.")
            return

        started = time.perf_counter()
        try:
            raw = provider.analyse(prompt=prompt, images=[prepared], schema=vision.PROVIDER_SCHEMA)
        except service.VisionError as exc:
            seconds = time.perf_counter() - started
            details = json.dumps(exc.diagnostics, ensure_ascii=False)
            raise CommandError(
                f"Provider request failed after {seconds:.2f} s: {exc.code}. Details: {details}"
            ) from None
        seconds = time.perf_counter() - started
        self.stdout.write(
            f"Response in {seconds:.2f} s; facts: "
            f"{json.dumps(getattr(provider, 'last_call', {}), ensure_ascii=False)}"
        )
        try:
            report = vision.validate_report(raw, DEMO_REQUEST, photo_count=1)
        except vision.InvalidVisionOutput as exc:
            raise CommandError(f"Provider output failed validation: {exc}") from None

        draft = build_understanding(
            DEMO_REQUEST, photo_count=1, vision_report=report, vision_status=vision.OK
        )
        self.stdout.write(self.style.SUCCESS("Validated vision report:"))
        self.stdout.write(
            f"  items {len(report['items'])}, problems {len(report['problems'])}, "
            f"conflicts {len(report['conflicts'])}, AI questions {len(report['questions'])}, "
            f"dropped entries {report['dropped']}"
        )
        self.stdout.write(f"  summary: {draft.summary}")
        for item in draft.detected_items:
            self.stdout.write(f"  - [{item['confidence']}] {item['label']}: {item['note']}")
        for question in draft.questions:
            self.stdout.write(f"  ? {question['id']}: {question['text']}")
        self.stdout.write("Validated report (JSON):")
        self.stdout.write(json.dumps(report, ensure_ascii=False, indent=1))
