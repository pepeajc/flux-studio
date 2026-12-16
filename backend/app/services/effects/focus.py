"""Where the spotlight goes by default: the face of the main character, else the action.

On macOS the Vision framework finds the faces and the region that draws the eye (attention
saliency); both run on the device, with no model of ours and no network. The main character is
the biggest face that is in focus, near the middle of the photo and inside the salient region:
the crowd is usually blurred, so sharpness tells the players from the stands. A photo
without a detectable face (wide shots) falls back to the centre of the salient region, and
without Vision (other platforms) to a point slightly above the centre.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from typing import Final, Literal

from PIL import Image, ImageFilter, ImageOps, ImageStat

logger = logging.getLogger(__name__)

FocusSource = Literal["face", "saliency", "center"]

# Longest side sent to Vision: plenty to find faces and cheaper than the original.
DETECTION_SIDE: Final = 1280
# Fallback when nothing can be detected: a bit above the middle, where subjects usually are.
FALLBACK_POINT: Final = (0.5, 0.42)


@dataclass(frozen=True, slots=True)
class Box:
    """Normalized box: origin top-left, all values 0..1 of the image's width/height."""

    x: float
    y: float
    width: float
    height: float

    @property
    def center(self) -> tuple[float, float]:
        return self.x + self.width / 2, self.y + self.height / 2

    def contains(self, point: tuple[float, float]) -> bool:
        px, py = point
        return self.x <= px <= self.x + self.width and self.y <= py <= self.y + self.height


@dataclass(frozen=True, slots=True)
class Face:
    box: Box
    # Edge energy of the face crop: higher means better focused. 0 when unknown.
    sharpness: float = 0.0


@dataclass(frozen=True, slots=True)
class FocusCandidate:
    """A detected face the spotlight could go on: centre and height, 0..1 of the image."""

    x: float
    y: float
    size: float


@dataclass(frozen=True, slots=True)
class FocusPoint:
    x: float
    y: float
    source: FocusSource
    faces: int
    # Every detected face, most likely main character first (the first one is `x`, `y`).
    candidates: tuple[FocusCandidate, ...] = ()


# More faces than this are a crowd; the picker only needs the few that matter.
MAX_CANDIDATES: Final = 8


def choose_focus(faces: list[Face], salient: Box | None) -> FocusPoint:
    """Picks the main character's face, or the best substitute. Pure, no detection involved."""
    if faces:
        sharpest = max(face.sharpness for face in faces)

        def score(face: Face) -> float:
            cx, cy = face.box.center
            size = max(face.box.width, face.box.height)
            centrality = 1 - min(1.0, ((cx - 0.5) ** 2 + (cy - 0.5) ** 2) ** 0.5)
            inside = 1.5 if salient is not None and salient.contains(face.box.center) else 1.0
            focus = (face.sharpness / sharpest) ** 2 if sharpest > 0 else 1.0
            return float(size * focus * (0.5 + 0.5 * centrality) * inside)

        ranked = sorted(faces, key=score, reverse=True)
        x, y = ranked[0].box.center
        candidates = tuple(
            FocusCandidate(x=face.box.center[0], y=face.box.center[1], size=face.box.height)
            for face in ranked[:MAX_CANDIDATES]
        )
        return FocusPoint(x=x, y=y, source="face", faces=len(faces), candidates=candidates)
    if salient is not None:
        x, y = salient.center
        return FocusPoint(x=x, y=y, source="saliency", faces=0)
    return FocusPoint(x=FALLBACK_POINT[0], y=FALLBACK_POINT[1], source="center", faces=0)


def _vision_scan(jpeg: bytes) -> tuple[list[Box], Box | None] | None:
    """Faces and the attention region from Apple Vision, or None if it is unavailable."""
    try:
        import Vision
    except ImportError:
        return None

    def to_box(bounding: object) -> Box:
        # Vision's origin is the bottom-left corner; ours is the top-left.
        rect = bounding  # CGRect: origin.x/.y and size.width/.height, normalized.
        x, y = rect.origin.x, rect.origin.y  # type: ignore[attr-defined]
        w, h = rect.size.width, rect.size.height  # type: ignore[attr-defined]
        return Box(x=x, y=1 - y - h, width=w, height=h)

    faces_request = Vision.VNDetectFaceRectanglesRequest.alloc().init()
    saliency_request = Vision.VNGenerateAttentionBasedSaliencyImageRequest.alloc().init()
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(jpeg, None)
    ok, error = handler.performRequests_error_([faces_request, saliency_request], None)
    if not ok:
        logger.warning("Vision no pudo analizar la imagen: %s", error)
        return None

    faces = [to_box(face.boundingBox()) for face in faces_request.results() or []]
    salient: Box | None = None
    for result in saliency_request.results() or []:
        objects = result.salientObjects() or []
        if objects:
            salient = to_box(objects[0].boundingBox())
    return faces, salient


def _sharpness(gray: Image.Image, box: Box) -> float:
    """Edge energy of the face crop at a fixed size, so faces of any size compare fairly."""
    width, height = gray.size
    crop = gray.crop(
        (
            round(box.x * width),
            round(box.y * height),
            round((box.x + box.width) * width),
            round((box.y + box.height) * height),
        )
    )
    if crop.width < 2 or crop.height < 2:
        return 0.0
    edges = crop.resize((64, 64)).filter(ImageFilter.FIND_EDGES)
    return float(ImageStat.Stat(edges).stddev[0])


def detect_focus(data: bytes) -> FocusPoint:
    """Suggested spotlight position for a photo (never raises for a readable image)."""
    with Image.open(io.BytesIO(data)) as source:
        photo = ImageOps.exif_transpose(source).convert("RGB")
    photo.thumbnail((DETECTION_SIDE, DETECTION_SIDE))
    buffer = io.BytesIO()
    photo.save(buffer, format="JPEG", quality=92)

    try:
        scan = _vision_scan(buffer.getvalue())
    except Exception:  # Vision is best effort: a failure must not break the effect.
        logger.exception("Falló la detección de la cara principal")
        scan = None
    boxes, salient = scan if scan is not None else ([], None)
    gray = photo.convert("L")
    return choose_focus([Face(box, _sharpness(gray, box)) for box in boxes], salient)
