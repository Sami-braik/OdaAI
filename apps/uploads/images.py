"""Pure image validation and sanitising. No storage, no database.

The real content decides the format: file names and declared content types are
ignored. Every accepted image is fully decoded, re-oriented from EXIF and
re-encoded without metadata (EXIF, GPS, ICC text chunks are dropped).
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

# Pillow format name -> (media type, file extension)
SUPPORTED_FORMATS = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}


class ImageRejected(ValueError):
    """The upload is not an acceptable image. The message is English and user-safe."""


@dataclass(frozen=True)
class SanitizedImage:
    content: bytes
    media_type: str
    extension: str
    width: int
    height: int


def sanitize_image(stream: io.IOBase, *, max_bytes: int, max_pixels: int) -> SanitizedImage:
    data = stream.read(max_bytes + 1)
    if not data:
        raise ImageRejected("The file is empty.")
    if len(data) > max_bytes:
        raise ImageRejected(f"The file exceeds the {_mib(max_bytes)} limit.")

    try:
        with Image.open(io.BytesIO(data)) as image:
            fmt = image.format
            if fmt not in SUPPORTED_FORMATS:
                raise ImageRejected("Unsupported image format. Use JPEG, PNG or WebP.")
            width, height = image.size
            # Checked from the header, before any pixel data is decoded.
            if width <= 0 or height <= 0 or width * height > max_pixels:
                raise ImageRejected(
                    f"The image resolution exceeds {max_pixels // 1_000_000} megapixels."
                )
            if getattr(image, "is_animated", False) or getattr(image, "n_frames", 1) > 1:
                raise ImageRejected("Animated images are not supported.")
            image.load()  # full decode: truncated or corrupted data fails here
            upright = ImageOps.exif_transpose(image)
            content = _encode(upright, fmt)
            width, height = upright.size
    except ImageRejected:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError):
        raise ImageRejected("The file is not a valid image.") from None
    except (OSError, SyntaxError, ValueError, EOFError):
        raise ImageRejected("The image is corrupted or incomplete.") from None

    media_type, extension = SUPPORTED_FORMATS[fmt]
    return SanitizedImage(content, media_type, extension, width, height)


def _encode(image: Image.Image, fmt: str) -> bytes:
    out = io.BytesIO()
    if fmt == "JPEG":
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        image.save(out, format="JPEG", quality=90)
    elif fmt == "PNG":
        if image.mode not in ("1", "L", "LA", "P", "RGB", "RGBA"):
            image = image.convert("RGBA")
        image.save(out, format="PNG", optimize=True)
    else:
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        image.save(out, format="WEBP", quality=90)
    return out.getvalue()


def _mib(value: int) -> str:
    return f"{value / (1024 * 1024):g} MiB"
