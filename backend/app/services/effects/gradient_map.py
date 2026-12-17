"""Gradient-map colour effect: the photo's brightness is re-coloured with a palette.

Pillow only, deterministic and instant: the same photo, palette and intensity always give the
same bytes. It is the Photoshop "gradient map" adjustment blended over the original (B-29).
The effect depends on the palette, not on the scene, so no model is involved.
"""

from __future__ import annotations

import io
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from PIL import Image, ImageChops, ImageOps, UnidentifiedImageError

from app.core.errors import InvalidInputError
from app.services.effects.subject import main_subject_mask

# Stops are `(position 0..1, "#RRGGBB")`, ordered by position, from shadows to highlights.
Stop = tuple[float, str]


@dataclass(frozen=True, slots=True)
class Palette:
    id: str
    name: str
    stops: tuple[Stop, ...]
    # How much of the gradient is blended over the original photo (0 = untouched, 1 = pure).
    intensity: float


# `ambar` comes from the stops of the original Photoshop file (efectos.psd, 168/255 opacity);
# the others were fitted by least squares against the user's hand-retouched pairs (B-29), so
# they approximate those looks and are not exact copies.
PALETTES: Final[tuple[Palette, ...]] = (
    Palette("ambar", "Ámbar", ((0.0, "#123303"), (0.62, "#da6e04"), (1.0, "#fffdfc")), 0.66),
    Palette("indigo", "Índigo", ((0.0, "#24175c"), (0.35, "#865764"), (1.0, "#e6c6a1")), 0.5),
    Palette(
        "magenta",
        "Magenta",
        ((0.0, "#141e30"), (0.25, "#482c3e"), (0.6, "#a1546b"), (1.0, "#e16681")),
        0.8,
    ),
    Palette(
        "violeta-oro",
        "Violeta y oro",
        ((0.0, "#540447"), (0.25, "#5c233f"), (0.6, "#955856"), (1.0, "#d2a92c")),
        0.8,
    ),
    Palette(
        "naranja-azul",
        "Naranja y azul",
        ((0.0, "#1d1f41"), (0.25, "#151a3e"), (0.6, "#7e5153"), (1.0, "#fc7f25")),
        0.8,
    ),
    Palette(
        "azul-oro",
        "Azul y oro",
        ((0.0, "#0b2654"), (0.25, "#1a335c"), (0.6, "#48524b"), (1.0, "#6f6723")),
        0.8,
    ),
)
# Position of the middle stop when the colours are picked by hand (shadows, midtones, lights).
CUSTOM_MIDPOINT: Final = 0.6
DEFAULT_INTENSITY: Final = 0.7

# Spotlight ("foco"): the soft white glow of the original Photoshop file, blended in Overlay.
# Measured on its layer (1018 by 895 px on a 1240 px photo): plateau at 171/255, about 500 px
# wide at half height, fading out around 450 px from the centre. `DEFAULT_FOCUS_SIZE` is the
# falloff scale as a share of the photo's longest side; the exponent makes the edge fall off a
# bit faster than a Gaussian, as that layer does.
DEFAULT_FOCUS_SIZE: Final = 0.236
DEFAULT_FOCUS_STRENGTH: Final = 0.67
FOCUS_EXPONENT: Final = 2.4
# Beyond this many falloff scales the glow is below 2 % and is cut, to keep the mask small.
FOCUS_CUTOFF: Final = 1.8


@dataclass(frozen=True, slots=True)
class Focus:
    """Spotlight position (0..1 of width and height), size, strength and shape.

    `ratio` is the glow's width over its height: 1 is a circle, above 1 an ellipse stretched
    sideways and below 1 one stretched upwards (the area stays about the same).
    """

    x: float
    y: float
    size: float = DEFAULT_FOCUS_SIZE
    strength: float = DEFAULT_FOCUS_STRENGTH
    ratio: float = 1.0
    # Colour of the glow, `#RRGGBB`. White is the original soft light; any other colour tints it.
    color: str = "#FFFFFF"


def find_palette(palette_id: str) -> Palette | None:
    return next((palette for palette in PALETTES if palette.id == palette_id), None)


def custom_stops(shadows: str, midtones: str, highlights: str) -> tuple[Stop, ...]:
    return ((0.0, shadows), (CUSTOM_MIDPOINT, midtones), (1.0, highlights))


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _channel_luts(stops: tuple[Stop, ...]) -> list[list[int]]:
    """Three 256-entry tables: brightness level → R, G and B of the gradient."""
    colors = [(position, _rgb(color)) for position, color in stops]
    luts: list[list[int]] = [[], [], []]
    for level in range(256):
        x = level / 255
        if x <= colors[0][0]:
            rgb = colors[0][1]
        elif x >= colors[-1][0]:
            rgb = colors[-1][1]
        else:
            index = next(i for i in range(1, len(colors)) if x <= colors[i][0])
            (p0, c0), (p1, c1) = colors[index - 1], colors[index]
            t = (x - p0) / (p1 - p0)
            rgb = (
                round(c0[0] + (c1[0] - c0[0]) * t),
                round(c0[1] + (c1[1] - c0[1]) * t),
                round(c0[2] + (c1[2] - c0[2]) * t),
            )
        for channel in range(3):
            luts[channel].append(rgb[channel])
    return luts


def _overlay_luts(color: str) -> list[int]:
    """Three tables (R, G, B) for Overlay with a flat `color` as the source layer.

    Overlay is `2 * base * source` on the dark half and `1 - 2 * (1 - base) * (1 - source)` on
    the light half. With white it gives `min(255, 2 * base)`, the soft light of the original file.
    """
    luts: list[int] = []
    for channel in _rgb(color):
        source = channel / 255
        for level in range(256):
            dark = 2 * level * source
            light = 255 - 2 * (255 - level) * (1 - source)
            luts.append(round(dark if level <= 127 else light))
    return luts


def _focus_mask(size: tuple[int, int], focus: Focus) -> Image.Image:
    """8-bit mask of the glow: 255 * strength at the centre, falling off with the distance."""
    width, height = size
    scale = focus.size * max(width, height)
    reach = max(2, round(scale * FOCUS_CUTOFF))
    # An ellipse keeps its area: the sides stretch by the square root of the ratio.
    stretch = math.sqrt(focus.ratio)
    reach_x = max(2, round(reach * stretch))
    reach_y = max(2, round(reach / stretch))
    # `radial_gradient` is 0 at the centre and 255 at the edge: stretch it over the glow's reach
    # and turn that distance into the falloff with a lookup table.
    profile = [
        round(255 * focus.strength * math.exp(-(((level / 255) * FOCUS_CUTOFF) ** FOCUS_EXPONENT)))
        for level in range(256)
    ]
    glow = (
        Image.radial_gradient("L")
        .resize((2 * reach_x, 2 * reach_y), Image.Resampling.BICUBIC)
        .point(profile)
    )
    mask = Image.new("L", size, 0)
    mask.paste(glow, (round(focus.x * width) - reach_x, round(focus.y * height) - reach_y))
    return mask


def apply_gradient_map(
    data: bytes,
    stops: tuple[Stop, ...],
    intensity: float,
    foci: Sequence[Focus] = (),
    protect_subject: float = 0.0,
) -> bytes:
    """PNG with the gradient map blended over the photo, full size and EXIF-oriented.

    With `foci`, an Overlay glow per spotlight goes on top, white as in the original Photoshop
    file or tinted with the spotlight's colour. Spotlights of one colour overlap by keeping the
    stronger one instead of adding up; with different colours each one is blended over the last.

    `protect_subject` (0..1) gives the main subject (the player) that share of its original
    colours back; 0 leaves the effect on the whole photo. The spotlights go on top of that, so
    they still light the player. Where nobody is found there is nothing to protect.
    """
    try:
        with Image.open(io.BytesIO(data)) as source:
            photo = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise InvalidInputError("No se pudo leer la imagen. Puede estar dañada.") from error

    # Pillow's "L" uses the Rec. 601 weights, the same as Photoshop's gradient map.
    brightness = photo.convert("L")
    red, green, blue = _channel_luts(stops)
    gradient = Image.merge(
        "RGB", (brightness.point(red), brightness.point(green), brightness.point(blue))
    )
    result = Image.blend(photo, gradient, intensity)
    if protect_subject > 0:
        subject = main_subject_mask(data)
        if subject is not None:
            keep = subject.point([round(level * min(1.0, protect_subject)) for level in range(256)])
            result = Image.composite(photo, result, keep)
    if foci and len({focus.color.upper() for focus in foci}) == 1:
        # One colour: the glows merge into one mask (the stronger wins) and light the photo once.
        lit = result.point(_overlay_luts(foci[0].color))
        mask = _focus_mask(result.size, foci[0])
        for focus in foci[1:]:
            mask = ImageChops.lighter(mask, _focus_mask(result.size, focus))
        result = Image.composite(lit, result, mask)
    elif foci:
        # Different colours: each spotlight is an Overlay of its own colour over what is below.
        for focus in foci:
            lit = result.point(_overlay_luts(focus.color))
            result = Image.composite(lit, result, _focus_mask(result.size, focus))
    buffer = io.BytesIO()
    result.save(buffer, format="PNG")
    return buffer.getvalue()
