"""Applies a stored `GenerationEffect` to an engine's output (any engine, B-39)."""

from app.core.errors import InvalidInputError
from app.domain.jobs import GenerationEffect
from app.services.effects.focus import detect_focus
from app.services.effects.gradient_map import (
    Focus,
    apply_gradient_map,
    custom_stops,
    find_palette,
)


def apply_effect(png: bytes, effect: GenerationEffect) -> bytes:
    """PNG with the effect over `png`. Sync (Pillow, Apple Vision): run it in a thread.

    A spotlight without a position goes on the result's main face, found in the result itself
    because the engine may have moved things.
    """
    if effect.colors is not None:
        stops = custom_stops(*effect.colors)
    else:
        palette = find_palette(effect.palette or "")
        if palette is None:
            raise InvalidInputError(
                f"No existe ninguna paleta con el identificador «{effect.palette}»."
            )
        stops = palette.stops

    foci: list[Focus] = []
    main_face: tuple[float, float] | None = None
    for spot in effect.foci:
        x, y = spot.x, spot.y
        if x is None or y is None:
            if main_face is None:  # detected once, however many spotlights ask for it
                point = detect_focus(png)
                main_face = (point.x, point.y)
            x, y = main_face
        foci.append(
            Focus(
                x=x,
                y=y,
                size=spot.size,
                strength=spot.strength,
                ratio=spot.ratio,
                color=spot.color,
            )
        )
    return apply_gradient_map(png, stops, effect.intensity, foci, effect.protect_subject)
