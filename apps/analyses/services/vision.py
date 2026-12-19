"""Optional external vision analysis of the room photos (S13).

Order of checks for one new analysis (at most one provider request):

1. A provider is configured (AI_ENABLED, AI_PROVIDER=gemini, AI_MODEL, key).
2. The guest consented in this request (``aiConsent: true``).
3. The photos (already owned, unexpired and validated at upload) are re-encoded
   into small JPEG copies without metadata; the stored files are not changed.
4. The same guest sent the identical input recently: reuse the stored report.
5. Per-guest hourly and global daily limits.
6. One provider request, no retries; the output is validated before use.

Any failure returns a status and no report: the rule-based workflow continues.
Logs carry status codes only, never images, prompts, payloads or keys.
"""

import hashlib
import io
import json
import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

from django.conf import settings
from django.utils import timezone
from PIL import Image, ImageOps

from apps.analyses import selectors
from apps.analyses.domain import vision
from apps.uploads import storage as photo_storage
from apps.uploads.models import RoomPhoto

logger = logging.getLogger(__name__)

JPEG_QUALITY = 80


class VisionError(Exception):
    """A provider failure with a stable status code (see ``vision.CALLED``).

    ``diagnostics`` holds sanitized facts only (HTTP status, Google status,
    exception type, API version, phase, short message without secrets); never
    the key, the prompt or image data.
    """

    def __init__(self, code: str, diagnostics: dict | None = None):
        super().__init__(code)
        self.code = code
        self.diagnostics = diagnostics or {}


@dataclass(frozen=True)
class PreparedImage:
    data: bytes
    mime_type: str
    digest: str


class VisionProvider(Protocol):
    name: str
    model: str

    def analyse(
        self, *, prompt: vision.Prompt, images: Sequence[PreparedImage], schema: dict
    ) -> object:
        """The parsed JSON document, or raises VisionError."""


@dataclass(frozen=True)
class VisionOutcome:
    status: str
    report: dict | None = None
    key: str = ""


# ---------- Gemini ----------

_BLOCKED_REASONS = {
    "SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION", "IMAGE_SAFETY",
    "IMAGE_PROHIBITED_CONTENT", "LANGUAGE",
}  # fmt: skip


class GeminiVisionProvider:
    """Google Gemini through the official google-genai SDK. One request, no retries."""

    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: int,
        max_output_tokens: int,
        client_factory: Callable[..., object] | None = None,
    ):
        self.model = model
        self._api_key = api_key
        self._timeout_ms = max(1, timeout_seconds) * 1000
        self._max_output_tokens = max_output_tokens
        self._client_factory = client_factory
        self.last_call: dict = {}  # sanitized facts about the last request (no content)

    def __repr__(self) -> str:  # never show the key
        return f"GeminiVisionProvider(model={self.model!r})"

    def _client(self):
        from google import genai
        from google.genai import types

        options = types.HttpOptions(
            timeout=self._timeout_ms, retry_options=types.HttpRetryOptions(attempts=1)
        )
        factory = self._client_factory or genai.Client
        return factory(api_key=self._api_key, http_options=options)

    def analyse(
        self, *, prompt: vision.Prompt, images: Sequence[PreparedImage], schema: dict
    ) -> object:
        from google.genai import errors, types

        contents = [types.Part.from_bytes(data=i.data, mime_type=i.mime_type) for i in images]
        contents.append(prompt.text)
        config = types.GenerateContentConfig(
            system_instruction=prompt.system,
            response_mime_type="application/json",
            response_json_schema=schema,
            max_output_tokens=self._max_output_tokens,
            temperature=0.2,
        )
        api_version = "unknown"
        self.last_call = {}
        try:
            client = self._client()
            api_version = _api_version(client)
            response = client.models.generate_content(
                model=self.model, contents=contents, config=config
            )
        except errors.ClientError as exc:
            raise VisionError(_client_error_code(exc), self._diagnose(exc, api_version)) from None
        except errors.ServerError as exc:
            code = "unavailable" if exc.code in (500, 502, 503, 504) else "provider_error"
            raise VisionError(code, self._diagnose(exc, api_version)) from None
        except errors.APIError as exc:
            raise VisionError("provider_error", self._diagnose(exc, api_version)) from None
        except Exception as exc:  # transport errors come from httpx/httpx2/requests
            raise VisionError(_transport_code(exc), self._diagnose(exc, api_version)) from None
        self.last_call = {"apiVersion": api_version, **_response_facts(response)}
        return _parse_response(response)

    def _diagnose(self, exc: Exception, api_version: str) -> dict:
        from google.genai import errors

        names = {cls.__name__ for cls in type(exc).__mro__}
        if isinstance(exc, errors.APIError):
            phase = "after_send"  # an HTTP response was received
        elif names & {"TransportError", "TimeoutException", "NetworkError"} or isinstance(
            exc, OSError
        ):
            phase = "during_send"
        else:
            phase = "before_send"
        return {
            "httpStatus": getattr(exc, "code", None) if isinstance(exc, errors.APIError) else None,
            "googleStatus": getattr(exc, "status", None),
            "sdkException": f"{type(exc).__module__}.{type(exc).__name__}",
            "apiVersion": api_version,
            "phase": phase,
            "message": sanitize_message(getattr(exc, "message", None) or str(exc), self._api_key),
        }


_LONG_TOKEN = re.compile(r"[A-Za-z0-9+/=_-]{40,}")


def sanitize_message(text: object, secret: str = "") -> str:
    """A short, single-line error message without the key or long opaque tokens."""
    message = str(text or "")
    if secret:
        message = message.replace(secret, "[redacted]")
    message = _LONG_TOKEN.sub("[redacted]", message)
    return " ".join(message.split())[:300]


def _api_version(client) -> str:
    options = getattr(getattr(client, "_api_client", None), "_http_options", None)
    return str(getattr(options, "api_version", None) or "unknown")


def _response_facts(response) -> dict:
    usage = getattr(response, "usage_metadata", None)
    tokens = {
        key: getattr(usage, key, None)
        for key in ("prompt_token_count", "candidates_token_count", "thoughts_token_count",
                    "total_token_count")
    } if usage is not None else {}  # fmt: skip
    return {"modelVersion": getattr(response, "model_version", None), "usage": tokens}


def _client_error_code(exc) -> str:
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "").upper()
    message = str(getattr(exc, "message", "") or "").lower()
    if code == 429 or status == "RESOURCE_EXHAUSTED":
        return "quota"
    if (
        code in (401, 403)
        or "api key" in message
        or status in ("UNAUTHENTICATED", "PERMISSION_DENIED")
    ):
        return "auth"
    if code == 408 or status == "DEADLINE_EXCEEDED":
        return "timeout"
    return "provider_error"


def _transport_code(exc: Exception) -> str:
    names = {cls.__name__ for cls in type(exc).__mro__}
    if isinstance(exc, TimeoutError) or any("Timeout" in name for name in names):
        return "timeout"
    if isinstance(exc, OSError) or names & {"TransportError", "NetworkError", "ConnectionError"}:
        return "network"
    return "provider_error"


def _parse_response(response) -> object:
    feedback = getattr(response, "prompt_feedback", None)
    if feedback is not None and getattr(feedback, "block_reason", None):
        raise VisionError("blocked")
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        raise VisionError("blocked")
    reason = getattr(candidates[0], "finish_reason", None)
    reason = str(getattr(reason, "name", reason) or "").upper()
    if reason in _BLOCKED_REASONS:
        raise VisionError("blocked")
    if reason == "MAX_TOKENS":
        raise VisionError(vision.INVALID_OUTPUT)
    try:
        text = response.text
    except Exception:
        raise VisionError(vision.INVALID_OUTPUT) from None
    if not text:
        raise VisionError(vision.INVALID_OUTPUT)
    try:
        return json.loads(text)
    except ValueError:
        raise VisionError(vision.INVALID_OUTPUT) from None


def configured_provider() -> VisionProvider | None:
    """The provider from settings, or None when anything is missing. No paid fallback."""
    if not (settings.AI_ENABLED and settings.AI_PROVIDER == "gemini"):
        return None
    if not (settings.AI_MODEL and settings.GEMINI_API_KEY):
        return None
    return GeminiVisionProvider(
        api_key=settings.GEMINI_API_KEY,
        model=settings.AI_MODEL,
        timeout_seconds=settings.AI_TIMEOUT_SECONDS,
        max_output_tokens=settings.AI_MAX_OUTPUT_TOKENS,
    )


# ---------- images ----------


def prepare_image(raw: bytes, *, max_side: int) -> PreparedImage:
    """A small JPEG copy: orientation applied, no EXIF or other metadata."""
    with Image.open(io.BytesIO(raw)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    data = out.getvalue()
    return PreparedImage(data, "image/jpeg", hashlib.sha256(data).hexdigest())


def load_images(
    photos: Sequence[RoomPhoto], *, max_images: int, max_side: int
) -> list[PreparedImage]:
    storage = photo_storage.private_storage()
    prepared = []
    for photo in list(photos)[:max_images]:
        with storage.open(photo.storage_key, "rb") as handle:
            prepared.append(prepare_image(handle.read(), max_side=max_side))
    return prepared


def request_key(
    provider: VisionProvider, prompt: vision.Prompt, images: Sequence[PreparedImage]
) -> str:
    digest = hashlib.sha256()
    for part in (provider.name, provider.model, vision.PROMPT_VERSION, prompt.system, prompt.text,
                 *(i.digest for i in images)):  # fmt: skip
        digest.update(part.encode("utf-8"))
        digest.update(b"\x00")
    return digest.hexdigest()


# ---------- orchestration ----------


def analyse_photos(
    owner_digest: str,
    request: dict,
    photos: Sequence[RoomPhoto],
    *,
    provider: VisionProvider | None,
    image_loader: Callable[..., list[PreparedImage]] = load_images,
) -> VisionOutcome:
    if provider is None:
        return VisionOutcome(vision.DISABLED)
    if request.get("aiConsent") is not True:
        return VisionOutcome(vision.NO_CONSENT)
    try:
        images = image_loader(
            photos, max_images=settings.AI_MAX_IMAGES, max_side=settings.AI_IMAGE_MAX_SIDE
        )
    except (OSError, ValueError):
        logger.warning("Vision skipped: photos could not be prepared.")
        return VisionOutcome(vision.NO_IMAGES)
    if not images:
        return VisionOutcome(vision.NO_IMAGES)

    prompt = vision.build_prompt(request, image_count=len(images))
    key = request_key(provider, prompt, images)
    now = timezone.now()
    reusable = selectors.reusable_vision_report(
        owner_digest, key, since=now - timedelta(hours=settings.ANALYSIS_TTL_HOURS)
    )
    if reusable is not None:
        logger.info("Vision report reused for an identical request.")
        return VisionOutcome(vision.REUSED, reusable, key)

    hourly = selectors.count_vision_calls(owner_digest=owner_digest, since=now - timedelta(hours=1))
    daily = selectors.count_vision_calls(since=now - timedelta(days=1))
    if hourly >= settings.AI_GUEST_HOURLY_LIMIT or daily >= settings.AI_DAILY_LIMIT:
        logger.info("Vision skipped: request limit reached.")
        return VisionOutcome(vision.THROTTLED)

    try:
        raw = provider.analyse(prompt=prompt, images=images, schema=vision.PROVIDER_SCHEMA)
        report = vision.validate_report(raw, request, photo_count=len(images))
    except VisionError as exc:
        facts = exc.diagnostics
        logger.warning(
            "Vision provider %s failed: %s (HTTP %s, %s, %s, API %s, %s).",
            provider.name, exc.code, facts.get("httpStatus"), facts.get("googleStatus"),
            facts.get("sdkException"), facts.get("apiVersion"), facts.get("phase"),
        )  # fmt: skip
        return VisionOutcome(exc.code, None, key)
    except vision.InvalidVisionOutput:
        logger.warning("Vision provider %s returned an invalid document.", provider.name)
        return VisionOutcome(vision.INVALID_OUTPUT, None, key)
    except Exception:  # never let the optional step break the rule-based workflow
        logger.warning("Vision provider %s failed unexpectedly.", provider.name)
        return VisionOutcome("provider_error", None, key)
    logger.info(
        "Vision report validated: %d item(s), %d problem(s), %d dropped entr(ies).",
        len(report["items"]), len(report["problems"]), report["dropped"],
    )  # fmt: skip
    return VisionOutcome(vision.OK, report, key)
