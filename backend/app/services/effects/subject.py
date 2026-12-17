"""Mask of the main subject of a photo, so the colour effect can leave the player untouched.

On macOS the Vision framework separates the people from the background on the device (no model
of ours, no network). Of all the subjects it finds, the one that holds the main face (the same
point that `detect_focus` picks for the spotlight) is the main one; if the point falls on the
background, the biggest subject is. Without Vision, or when nobody is found, there is no mask
and the effect covers the whole photo.
"""

from __future__ import annotations

import hashlib
import io
import logging
import threading
from collections import OrderedDict
from typing import Final

from PIL import Image, ImageOps

from app.services.effects.focus import DETECTION_SIDE, detect_focus

logger = logging.getLogger(__name__)

# Masks of the last photos: moving a slider re-renders the same photo again and again, and the
# segmentation is by far the slowest step.
CACHE_SIZE: Final = 8
_cache: OrderedDict[str, Image.Image | None] = OrderedDict()
_lock = threading.Lock()


def main_subject_mask(data: bytes) -> Image.Image | None:
    """8-bit mask (255 = main subject) at the size of the EXIF-oriented photo, or None."""
    key = hashlib.sha1(data).hexdigest()
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    try:
        mask = _segment(data)
    except Exception:  # Vision is best effort: a failure must not break the effect.
        logger.exception("Falló la segmentación del sujeto principal")
        mask = None
    with _lock:
        _cache[key] = mask
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return mask


def _plane(pixels: object, mode: str) -> Image.Image:
    """A one-channel CVPixelBuffer as an image ('L' bytes or 'F' 32-bit floats)."""
    import Quartz

    Quartz.CVPixelBufferLockBaseAddress(pixels, 1)
    try:
        width = Quartz.CVPixelBufferGetWidth(pixels)
        height = Quartz.CVPixelBufferGetHeight(pixels)
        stride = Quartz.CVPixelBufferGetBytesPerRow(pixels)
        base = Quartz.CVPixelBufferGetBaseAddress(pixels)
        raw = bytes(base.as_buffer(stride * height))
    finally:
        Quartz.CVPixelBufferUnlockBaseAddress(pixels, 1)
    return Image.frombuffer(mode, (width, height), raw, "raw", mode, stride, 1)


def _segment(data: bytes) -> Image.Image | None:
    try:
        import Foundation
        import Vision
    except ImportError:
        return None

    with Image.open(io.BytesIO(data)) as source:
        photo = ImageOps.exif_transpose(source).convert("RGB")
    full_size = photo.size
    photo.thumbnail((DETECTION_SIDE, DETECTION_SIDE))
    jpeg = io.BytesIO()
    photo.save(jpeg, format="JPEG", quality=92)

    request = Vision.VNGenerateForegroundInstanceMaskRequest.alloc().init()
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(jpeg.getvalue(), None)
    ok, error = handler.performRequests_error_([request], None)
    results = request.results() if ok else None
    if not results:
        if not ok:
            logger.warning("Vision no pudo segmentar la imagen: %s", error)
        return None
    observation = results[0]
    if not list(observation.allInstances()):
        return None

    # Which subject is the main one: the one under the main face, else the biggest.
    indexes = _plane(observation.instanceMask(), "L")
    point = detect_focus(data)
    px = min(indexes.width - 1, max(0, round(point.x * indexes.width)))
    py = min(indexes.height - 1, max(0, round(point.y * indexes.height)))
    chosen = indexes.getpixel((px, py))
    if not isinstance(chosen, int) or chosen == 0:
        counts = indexes.histogram()
        chosen = max(range(1, 256), key=lambda i: counts[i])
        if counts[chosen] == 0:
            return None

    wanted = Foundation.NSMutableIndexSet.indexSet()
    wanted.addIndex_(chosen)
    scaled, error = observation.generateScaledMaskForImageForInstances_fromRequestHandler_error_(
        wanted, handler, None
    )
    if scaled is None:
        logger.warning("Vision no pudo generar la máscara del sujeto: %s", error)
        return None
    soft = _plane(scaled, "F").point(lambda value: value * 255).convert("L")
    return soft.resize(full_size, Image.Resampling.BICUBIC)
