"""Image validation and sanitising (pure Pillow, no storage, no database)."""

import io

import pytest
from PIL import Image

from apps.uploads.images import ImageRejected, sanitize_image
from tests.room_samples import image_bytes

pytestmark = pytest.mark.unit

LIMITS = {"max_bytes": 8 * 1024 * 1024, "max_pixels": 24_000_000}


def sanitize(data: bytes, **limits):
    return sanitize_image(io.BytesIO(data), **{**LIMITS, **limits})


@pytest.mark.parametrize(
    ("fmt", "media_type", "extension"),
    [("JPEG", "image/jpeg", "jpg"), ("PNG", "image/png", "png"), ("WEBP", "image/webp", "webp")],
)
def test_supported_formats_are_accepted_and_reencoded(fmt, media_type, extension):
    result = sanitize(image_bytes(fmt))
    assert (result.media_type, result.extension) == (media_type, extension)
    assert (result.width, result.height) == (64, 48)
    with Image.open(io.BytesIO(result.content)) as reopened:
        assert reopened.format == fmt


def test_declared_name_and_type_are_ignored_content_decides():
    # A PNG body is a PNG whatever the client called it.
    assert sanitize(image_bytes("PNG")).media_type == "image/png"


def test_exif_metadata_is_removed_and_orientation_applied():
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: rotate 90 degrees clockwise
    exif[0x010F] = "SyntheticCam"  # camera make
    data = image_bytes("JPEG", size=(80, 40), exif=exif.tobytes())
    result = sanitize(data)
    assert (result.width, result.height) == (40, 80)  # upright
    with Image.open(io.BytesIO(result.content)) as reopened:
        assert not reopened.getexif()
        assert "exif" not in reopened.info


def test_empty_file_is_rejected():
    with pytest.raises(ImageRejected, match="empty"):
        sanitize(b"")


def test_oversized_file_is_rejected():
    with pytest.raises(ImageRejected, match="exceeds"):
        sanitize(image_bytes("PNG"), max_bytes=100)


def test_resolution_limit_is_checked_from_the_header():
    with pytest.raises(ImageRejected, match="megapixels"):
        sanitize(image_bytes("PNG", size=(2000, 1000)), max_pixels=1_000_000)


@pytest.mark.parametrize("data", [b"not an image at all", b"%PDF-1.7\n", b"\x00" * 64])
def test_non_images_are_rejected(data):
    with pytest.raises(ImageRejected, match="not a valid image"):
        sanitize(data)


def test_truncated_image_is_rejected():
    data = image_bytes("JPEG", size=(400, 300))
    with pytest.raises(ImageRejected):
        sanitize(data[: len(data) // 2])


@pytest.mark.parametrize("fmt", ["GIF", "BMP", "TIFF"])
def test_unsupported_formats_are_rejected(fmt):
    out = io.BytesIO()
    Image.new("RGB", (10, 10)).save(out, format=fmt)
    with pytest.raises(ImageRejected, match="Unsupported"):
        sanitize(out.getvalue())


def test_animated_webp_is_rejected():
    frames = [Image.new("RGB", (16, 16), c) for c in ((255, 0, 0), (0, 255, 0))]
    out = io.BytesIO()
    frames[0].save(out, format="WEBP", save_all=True, append_images=frames[1:])
    with pytest.raises(ImageRejected, match="Animated"):
        sanitize(out.getvalue())
