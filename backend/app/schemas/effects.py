"""Contracts for the colour effects screen (gradient map)."""

from typing import Literal

from pydantic import BaseModel


class EffectStop(BaseModel):
    position: float
    color: str


class EffectPalette(BaseModel):
    """A ready-made palette: gradient stops from shadows to highlights and its usual intensity."""

    id: str
    name: str
    stops: list[EffectStop]
    intensity: float


class EffectPalettesResponse(BaseModel):
    palettes: list[EffectPalette]
    # Position of the midtone stop when the three colours are picked by hand.
    custom_midpoint: float
    default_intensity: float
    # Spotlight defaults (share of the photo's longest side, and 0..1 strength).
    default_focus_size: float
    default_focus_strength: float


class EffectFocusSuggestion(BaseModel):
    """Where the spotlight should go by default, as 0..1 of the photo's width and height."""

    x: float
    y: float
    # `face`: the main character's face; `saliency`: centre of the region that draws the eye;
    # `center`: nothing detected (or no Vision on this platform).
    source: Literal["face", "saliency", "center"]
    faces: int
