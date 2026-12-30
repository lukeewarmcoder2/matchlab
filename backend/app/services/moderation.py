"""Image sanitization (EXIF/GPS strip, decompression bomb cap, re-encode, size/type checks) and photo moderation hook."""
from __future__ import annotations

import io
import uuid
from typing import Protocol

from PIL import Image

from app.core.enums import ModerationStatusEnum

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_IMAGE_PIXELS = 25_000_000  # 25 Megapixels hard limit against decompression bombs
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class PhotoModerationProvider(Protocol):
    """Protocol interface for pluggable photo moderation hooks (e.g., AWS Rekognition / Hive)."""

    async def evaluate_photo(self, image_bytes: bytes, storage_key: str) -> ModerationStatusEnum:
        """Inspect sanitized image bytes and return APPROVED, PENDING, or REJECTED."""
        ...


class StubPhotoModerationService:
    """Default production-safe stub implementation of PhotoModerationProvider."""

    async def evaluate_photo(self, image_bytes: bytes, storage_key: str) -> ModerationStatusEnum:
        if len(image_bytes) == 0 or len(image_bytes) > MAX_IMAGE_BYTES:
            return ModerationStatusEnum.REJECTED
        return ModerationStatusEnum.APPROVED


def sanitize_and_reencode_photo(raw_bytes: bytes) -> tuple[bytes, str]:
    """Validate image, block decompression bombs, strip all EXIF/GPS metadata, and re-encode as WebP."""
    if len(raw_bytes) == 0:
        raise ValueError("Uploaded image file is empty.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Uploaded image exceeds 5 MB maximum size.")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.format not in ALLOWED_FORMATS:
                raise ValueError("Unsupported image format. Only JPEG, PNG, and WEBP are allowed.")
            width, height = img.size
            if width <= 0 or height <= 0 or (width * height) > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions exceed maximum allowed pixel count (25 MP).")
            rgb_img = img.convert("RGB")
            rgb_img.thumbnail((1440, 1440))
            clean_buffer = io.BytesIO()
            # Re-encoding onto a fresh RGB canvas strips all EXIF, GPS, and camera serial metadata
            rgb_img.save(clean_buffer, format="WEBP", quality=86, method=4)
            sanitized = clean_buffer.getvalue()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Invalid or corrupted image file: {exc}") from exc

    storage_key = f"photos/{uuid.uuid4().hex}.webp"
    return sanitized, storage_key
