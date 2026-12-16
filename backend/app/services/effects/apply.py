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

    focus: Focus | None = None
    if effect.focus is not None:
        x, y = effect.focus.x, effect.focus.y
        if x is None or y is None:
            point = detect_focus(png)
            x, y = point.x, point.y
        focus = Focus(x=x, y=y, size=effect.focus.size, strength=effect.focus.strength)
    return apply_gradient_map(png, stops, effect.intensity, focus)
