"""Deterministic 768┊16:9-style matchup images: two team colours split diagonally, both logos.

Pillow only: no model, no network. The same teams and aspect always produce the same bytes.
Layout is defined in relative coordinates, so 16:9, 1:1 and 3:5 share one design.
"""

from __future__ import annotations

import hashlib
import io
import math
import random
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Final

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from app.core.errors import AppError, InvalidInputError
from app.domain.jobs import ErrorKind
from app.services.pronosticos.catalog import Team

# Aspect ratio → output size in pixels. Bigger than the original 768x431 reference so the
# images hold up on screens and social formats.
ASPECT_SIZES: Final[dict[str, tuple[int, int]]] = {
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "3:5": (1080, 1800),
}
ASPECT_LABELS: Final[dict[str, str]] = {"16:9": "16:9", "1:1": "1:1", "3:5": "3:5"}

# How the two colour fields meet: straight diagonal, lightning/sawtooth or a round wave.
SPLITS: Final[tuple[str, ...]] = ("diagonal", "zigzag", "wave")
SPLIT_LABELS: Final[dict[str, str]] = {
    "diagonal": "Diagonal",
    "zigzag": "Rayo",
    "wave": "Onda",
}
# Logo boxes are relative to the canvas; landscape and square formats read better with
# slightly smaller logos (measured by eye against the reference images). 16:9 was reduced
# another 15 % after the first pass.
LOGO_SCALE: Final[dict[str, float]] = {"16:9": 0.72, "1:1": 0.85, "3:5": 1.0}

REFERENCE_WIDTH = 768
# Gradient backgrounds fade from a lighter top to a darker bottom around the team colour.
GRADIENT_LIGHT = 0.22
GRADIENT_DARK = 0.40
SPLIT_TOP = 0.435
SPLIT_BOTTOM = 0.577
LEFT_CENTER = (0.355, 0.335)
RIGHT_CENTER = (0.600, 0.665)
LEFT_BOX = (0.390, 0.476)  # relative to width and height
RIGHT_BOX = (0.306, 0.429)


# Centre text (e.g. "VS" and a date). Bold macOS fonts first; Pillow's built-in one as fallback.
FONT_CANDIDATES: Final[tuple[str, ...]] = (
    "/System/Library/Fonts/Supplemental/Impact.ttf",
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
)
TEXT_BASE_HEIGHT = 0.11  # of the shorter side, at size 1.0
TEXT_MAX_LINES = 3
TEXT_MAX_WIDTH = 0.9  # of the canvas width: longer lines shrink to fit
# The split boundary crosses the canvas middle a bit right of centre.
TEXT_CENTER = ((SPLIT_TOP + SPLIT_BOTTOM) / 2, 0.5)


@dataclass(frozen=True, slots=True)
class TextOverlay:
    """Free text centred on the image. `x` and `y` shift it, as a fraction of width/height."""

    text: str
    size: float = 1.0
    x: float = 0.0
    y: float = 0.0
    color: str = "#FFFFFF"


def aspect_info() -> list[tuple[str, str, int, int]]:
    return [
        (aspect, ASPECT_LABELS[aspect], width, height)
        for aspect, (width, height) in ASPECT_SIZES.items()
    ]


def split_info() -> list[tuple[str, str]]:
    return [(split, SPLIT_LABELS[split]) for split in SPLITS]


def matchup_filename(left: Team, right: Team, aspect: str) -> str:
    return f"{left.slug}-vs-{right.slug}-{aspect.replace(':', 'x')}.png"


def render_matchup(
    left: Team,
    right: Team,
    aspect: str,
    logos_dir: Path,
    *,
    split: str = "diagonal",
    left_color: str | None = None,
    right_color: str | None = None,
    gradient: bool = False,
    overlay: TextOverlay | None = None,
) -> bytes:
    """Renders the matchup as PNG bytes. Raises InvalidInputError or a not-installed AppError."""
    if aspect not in ASPECT_SIZES:
        raise InvalidInputError(f"Formato desconocido: {aspect}.")
    if split not in SPLITS:
        raise InvalidInputError(f"Corte desconocido: {split}.")
    if left.slug == right.slug:
        raise InvalidInputError("Elige dos equipos distintos.")

    if overlay is not None and len([ln for ln in overlay.text.split("\n") if ln.strip()]) > (
        TEXT_MAX_LINES
    ):
        raise InvalidInputError(f"El texto admite como máximo {TEXT_MAX_LINES} líneas.")

    left_logo = _require_logo(left, logos_dir)
    right_logo = _require_logo(right, logos_dir)

    size = ASPECT_SIZES[aspect]
    image = _build(
        left,
        right,
        left_logo,
        right_logo,
        size,
        split,
        left_color,
        right_color,
        LOGO_SCALE[aspect],
        gradient,
        overlay,
    )
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _require_logo(team: Team, logos_dir: Path) -> Path:
    path = team.logo_path(logos_dir)
    if not path.is_file():
        raise AppError(
            ErrorKind.NOT_INSTALLED,
            f"Falta el logo normalizado de {team.name}.",
            status_code=409,
        )
    return path


def _seed(left: Team, right: Team, side: str) -> int:
    digest = hashlib.sha1(f"{left.slug}|{right.slug}|{side}".encode()).digest()
    return int.from_bytes(digest[:4], "big")


def _distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return math.dist(a, b)


def _luminance(rgb: tuple[int, int, int]) -> float:
    return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255


def _lighten(rgb: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(round(c + (255 - c) * amount) for c in rgb)  # type: ignore[return-value]


def _darken(rgb: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(round(c * (1 - amount)) for c in rgb)  # type: ignore[return-value]


def _pick_colors(left: Team, right: Team) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Keeps the two sides tellable apart, even when both teams share a colour."""
    left_rgb, right_rgb = left.bg, right.bg
    if _distance(left_rgb, right_rgb) >= 110:
        return left_rgb, right_rgb

    if _distance(left_rgb, right.alt) > _distance(left_rgb, right_rgb) + 40:
        right_rgb = right.alt
    else:
        right_rgb = (
            _darken(right_rgb, 0.35) if _luminance(left_rgb) > 0.5 else _lighten(right_rgb, 0.30)
        )

    if _distance(left_rgb, right_rgb) < 110:
        right_rgb = (
            _lighten(right_rgb, 0.20) if _luminance(left_rgb) < 0.5 else _darken(right_rgb, 0.25)
        )
    return left_rgb, right_rgb


def _parse_hex(value: str) -> tuple[int, int, int]:
    raw = value.lstrip("#")
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def _boundary_points(split: str, width: int, height: int) -> list[tuple[int, int]]:
    """Where the left colour ends, from the top edge to the bottom edge."""
    top = width * SPLIT_TOP
    bottom = width * SPLIT_BOTTOM

    if split == "zigzag":
        # Three long strokes: a lightning bolt, not a fine sawtooth.
        segments = 3
        amplitude = width * 0.06
        return [
            (
                round(top + (bottom - top) * i / segments + (amplitude if i % 2 else -amplitude)),
                round(height * i / segments),
            )
            for i in range(segments + 1)
        ]

    if split == "wave":
        # One smooth S: the boundary bulges right in the upper half and left in the lower one.
        steps = 120
        amplitude = width * 0.06
        return [
            (
                round(
                    top + (bottom - top) * i / steps + amplitude * math.sin(2 * math.pi * i / steps)
                ),
                round(height * i / steps),
            )
            for i in range(steps + 1)
        ]

    return [(round(top), 0), (round(bottom), height)]


def _split_mask(size: tuple[int, int], split: str) -> Image.Image:
    width, height = size
    mask = Image.new("L", size, 0)
    points = [(0, 0), *_boundary_points(split, width, height), (0, height)]
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return mask


def _vertical_gradient(color: tuple[int, int, int], size: tuple[int, int]) -> Image.Image:
    """The colour, lighter at the top and darker at the bottom (the mid-point is the colour)."""
    top = Image.new("RGB", size, _lighten(color, GRADIENT_LIGHT))
    bottom = Image.new("RGB", size, _darken(color, GRADIENT_DARK))
    ramp = Image.linear_gradient("L").resize(size, Image.Resampling.BILINEAR)
    return Image.composite(bottom, top, ramp)


def _textured(
    color: tuple[int, int, int], size: tuple[int, int], seed: int, gradient: bool = False
) -> Image.Image:
    """Flat colour (or a soft vertical gradient of it) plus noise and a radial light."""
    width, height = size
    scale = width / REFERENCE_WIDTH
    base = _vertical_gradient(color, size) if gradient else Image.new("RGB", size, color)

    # Python's RNG with a fixed seed: deterministic noise (Pillow's effect_noise advances a
    # global C state, so two renders of the same matchup would differ).
    noise = Image.frombytes("L", size, random.Random(seed).randbytes(width * height))
    noise = noise.filter(ImageFilter.GaussianBlur(2.2 * scale))
    hi = noise.point(lambda value: max(0, value - 140) // 4)
    lo = noise.point(lambda value: max(0, 116 - value) // 4)
    base = ImageChops.add(base, Image.merge("RGB", (hi, hi, hi)))
    base = ImageChops.subtract(base, Image.merge("RGB", (lo, lo, lo)))

    # The gradient is built small and scaled up: cheap at 1920x1080 and still smooth.
    small = (max(32, width // 10), max(32, height // 10))
    radial = Image.new("L", small, 0)
    ImageDraw.Draw(radial).ellipse(
        (-small[0] * 0.25, -small[1] * 0.45, small[0] * 1.05, small[1] * 1.25), fill=255
    )
    radial = radial.filter(ImageFilter.GaussianBlur(12)).resize(size, Image.Resampling.LANCZOS)
    base = Image.composite(ImageEnhance.Brightness(base).enhance(1.10), base, radial)

    darkness = ImageChops.invert(radial).point(lambda value: value // 3)
    base = Image.composite(ImageEnhance.Brightness(base).enhance(0.84), base, darkness)
    return base


def _sticker(
    logo_path: Path, box: tuple[int, int], outline: int, shadow_offset: int
) -> Image.Image:
    # Crop the transparent padding around the normalized logo first: the box must size the
    # visible logo, not its 1024x1024 canvas. Then dilate on a larger canvas so the white
    # outline and the shadow have room and cannot be clipped.
    source = Image.open(logo_path).convert("RGBA")
    bbox = source.getchannel("A").getbbox()
    if bbox is not None:
        source = source.crop(bbox)
    scale = min(box[0] / source.width, box[1] / source.height)
    logo = source.resize(
        (max(1, round(source.width * scale)), max(1, round(source.height * scale))),
        Image.Resampling.LANCZOS,
    )

    shadow_blur = max(2, round(outline * 0.7))
    pad = outline + 3 * shadow_blur + shadow_offset + 8
    alpha = Image.new("L", (logo.width + 2 * pad, logo.height + 2 * pad), 0)
    alpha.paste(logo.getchannel("A"), (pad, pad))
    dilated = alpha.filter(ImageFilter.MaxFilter(2 * outline + 1))

    canvas = Image.new("RGBA", (alpha.width, alpha.height + shadow_offset), (0, 0, 0, 0))

    shadow = Image.new("RGBA", alpha.size, (0, 0, 0, 255))
    shadow.putalpha(dilated.point(lambda value: int(value * 0.45)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(shadow_blur))
    canvas.alpha_composite(shadow, (0, shadow_offset))

    white = Image.new("RGBA", alpha.size, (255, 255, 255, 255))
    white.putalpha(dilated)
    canvas.alpha_composite(white, (0, 0))
    canvas.alpha_composite(logo, (pad, pad))
    return canvas


def _build(
    left: Team,
    right: Team,
    left_logo: Path,
    right_logo: Path,
    size: tuple[int, int],
    split: str,
    left_color: str | None,
    right_color: str | None,
    logo_scale: float,
    gradient: bool = False,
    overlay: TextOverlay | None = None,
) -> Image.Image:
    width, height = size
    scale = width / REFERENCE_WIDTH
    border = max(2, round(6 * scale))
    inner_line = max(1, round(2 * scale))
    outline = max(2, round(4 * scale))
    shadow_offset = max(1, round(6 * scale))

    if left_color is None and right_color is None:
        left_rgb, right_rgb = _pick_colors(left, right)
    else:
        # Explicit colours are respected as chosen; no automatic contrast tweak.
        left_rgb = _parse_hex(left_color) if left_color is not None else left.bg
        right_rgb = _parse_hex(right_color) if right_color is not None else right.bg

    left_canvas = _textured(left_rgb, size, _seed(left, right, "left"), gradient)
    right_canvas = _textured(right_rgb, size, _seed(left, right, "right"), gradient)

    canvas = Image.composite(left_canvas, right_canvas, _split_mask(size, split))

    for logo_path, box_ratio, center in (
        (left_logo, LEFT_BOX, LEFT_CENTER),
        (right_logo, RIGHT_BOX, RIGHT_CENTER),
    ):
        box = (
            round(width * box_ratio[0] * logo_scale),
            round(height * box_ratio[1] * logo_scale),
        )
        piece = _sticker(logo_path, box, outline, shadow_offset)
        x = round(width * center[0])
        y = round(height * center[1])
        canvas.paste(piece, (x - piece.width // 2, y - piece.height // 2), piece)

    if overlay is not None:
        _draw_text(canvas, overlay, scale)

    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, width - 1, height - 1], outline=(12, 12, 12), width=border)
    draw.rectangle(
        [border, border, width - 1 - border, height - 1 - border],
        outline=(255, 255, 255),
        width=inner_line,
    )
    return canvas


@lru_cache(maxsize=32)
def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size)


def _draw_text(canvas: Image.Image, overlay: TextOverlay, scale: float) -> None:
    """Centred text with a contrasting outline and a soft shadow, so it reads on any colour."""
    lines = [line.strip() for line in overlay.text.split("\n") if line.strip()]
    if not lines:
        return
    width, height = canvas.size
    fill = _parse_hex(overlay.color)
    outline = (12, 12, 12) if _luminance(fill) > 0.5 else (245, 245, 245)

    font_size = max(8, round(min(width, height) * TEXT_BASE_HEIGHT * overlay.size))
    font = _font(font_size)
    stroke = max(2, round(font_size * 0.06))
    text = "\n".join(lines)
    spacing = round(font_size * 0.15)

    # Shrink until the widest line fits, so long text never runs off the image.
    probe = ImageDraw.Draw(canvas)
    box = probe.multiline_textbbox((0, 0), text, font=font, stroke_width=stroke, spacing=spacing)
    limit = width * TEXT_MAX_WIDTH
    if box[2] - box[0] > limit:
        font_size = max(8, round(font_size * limit / (box[2] - box[0])))
        font = _font(font_size)
        stroke = max(2, round(font_size * 0.06))
        spacing = round(font_size * 0.15)

    center = (
        round(width * (TEXT_CENTER[0] + overlay.x)),
        round(height * (TEXT_CENTER[1] + overlay.y)),
    )
    options = {"font": font, "anchor": "mm", "align": "center", "spacing": spacing}

    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    offset = max(2, round(6 * scale))
    ImageDraw.Draw(shadow).multiline_text(
        (center[0], center[1] + offset),
        text,
        fill=(0, 0, 0, 150),
        stroke_width=stroke,
        stroke_fill=(0, 0, 0, 150),
        **options,  # type: ignore[arg-type]
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(max(2, offset * 0.8)))
    canvas.paste(shadow, (0, 0), shadow)

    ImageDraw.Draw(canvas).multiline_text(
        center,
        text,
        fill=fill,
        stroke_width=stroke,
        stroke_fill=outline,
        **options,  # type: ignore[arg-type]
    )
