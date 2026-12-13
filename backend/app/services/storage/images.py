"""Image validation and thumbnails with Pillow.

The real format comes from decoding the bytes, never from the client's filename or MIME type.
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import InvalidInputError

# Pillow format name → MIME type and file extension we store.
ACCEPTED_FORMATS: dict[str, tuple[str, str]] = {
    "PNG": ("image/png", "png"),
    "JPEG": ("image/jpeg", "jpg"),
    "WEBP": ("image/webp", "webp"),
    "AVIF": ("image/avif", "avif"),
}

THUMBNAIL_MAX_SIDE = 384


@dataclass(frozen=True, slots=True)
class ImageInfo:
    mime_type: str
    extension: str
    width: int
    height: int


def inspect_image(data: bytes, *, min_side: int, max_side: int) -> ImageInfo:
    """Validates format, integrity and dimensions. Raises InvalidInputError with a clear reason.

    `Image.open` only reads the header, so oversized images are rejected before any pixel data
    is decoded; Pillow's own decompression-bomb guard stays at its default as a second line.
    """
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            width, height = probe.size
            probe.verify()  # integrity check; the image cannot be used after this
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise InvalidInputError("No se pudo leer la imagen. Puede estar dañada.") from error

    if fmt not in ACCEPTED_FORMATS:
        raise InvalidInputError("Formato no admitido. Usa una imagen PNG, JPEG, WebP o AVIF.")
    if max(width, height) > max_side:
        raise InvalidInputError(
            f"La imagen mide {width} × {height} px; el lado mayor no puede pasar de {max_side} px."
        )
    if min(width, height) < min_side:
        raise InvalidInputError(
            f"La imagen mide {width} × {height} px; el lado menor debe tener al menos "
            f"{min_side} px."
        )

    mime_type, extension = ACCEPTED_FORMATS[fmt]
    return ImageInfo(mime_type=mime_type, extension=extension, width=width, height=height)


def make_thumbnail(data: bytes) -> tuple[bytes, int, int]:
    """WebP thumbnail, longest side THUMBNAIL_MAX_SIDE, honoring EXIF orientation."""
    with Image.open(io.BytesIO(data)) as image:
        thumb = ImageOps.exif_transpose(image).convert("RGB")
    thumb.thumbnail((THUMBNAIL_MAX_SIDE, THUMBNAIL_MAX_SIDE))
    buffer = io.BytesIO()
    thumb.save(buffer, format="WEBP", quality=82)
    return buffer.getvalue(), thumb.width, thumb.height


def resize_for_work(data: bytes, max_side: int) -> tuple[bytes, int, int]:
    """Downscaled, orientation-correct copy for an engine; never upscales (ADR 0014).

    The stored input is left untouched: the provider works from this smaller PNG. It also
    normalizes EXIF orientation (mflux saves the reference without transposing it) and drops
    alpha, so every engine receives the same shape. When the image already fits, it is still
    re-encoded to PNG, which is cheap next to inference and keeps the contract simple.
    """
    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        if max(image.size) > max_side:
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue(), image.width, image.height
