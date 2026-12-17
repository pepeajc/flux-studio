"""Contracts for the colour effects screen (gradient map)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.domain.effects import SavedPalette
from app.domain.jobs import EffectFocus, GenerationEffect
from app.services.effects.gradient_map import (
    DEFAULT_FOCUS_SIZE,
    DEFAULT_FOCUS_STRENGTH,
    DEFAULT_INTENSITY,
)

HEX_COLOR = r"^#[0-9A-Fa-f]{6}$"
MIN_FOCUS_RATIO = 0.25
MAX_FOCUS_RATIO = 4.0
MAX_FOCI = 5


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


class EffectFocusCandidate(BaseModel):
    """A detected face: centre and height as 0..1 of the photo."""

    x: float
    y: float
    size: float


class EffectFocusSuggestion(BaseModel):
    """Where the spotlight should go by default, as 0..1 of the photo's width and height."""

    x: float
    y: float
    # `face`: the main character's face; `saliency`: centre of the region that draws the eye;
    # `center`: nothing detected (or no Vision on this platform).
    source: Literal["face", "saliency", "center"]
    faces: int
    # Detected faces, most likely main character first (empty without faces), so the person can
    # pick another one.
    candidates: list[EffectFocusCandidate] = []


class EffectColors(BaseModel):
    """Three colours picked by hand, as #RRGGBB."""

    shadows: str = Field(pattern=HEX_COLOR)
    midtones: str = Field(pattern=HEX_COLOR)
    highlights: str = Field(pattern=HEX_COLOR)


class EffectFocusSettings(BaseModel):
    """Spotlight of an effect. Without `x` and `y` it goes on the result's main face."""

    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    size: float = Field(default=DEFAULT_FOCUS_SIZE, gt=0, le=1)
    strength: float = Field(default=DEFAULT_FOCUS_STRENGTH, ge=0, le=1)
    # Glow width over height: 1 is a circle, above 1 an ellipse stretched sideways.
    ratio: float = Field(default=1.0, ge=MIN_FOCUS_RATIO, le=MAX_FOCUS_RATIO)
    # Colour of the glow, `#RRGGBB`; white is the classic soft light.
    color: str = Field(default="#FFFFFF", pattern=HEX_COLOR)

    @model_validator(mode="after")
    def _both_coordinates(self) -> "EffectFocusSettings":
        if (self.x is None) != (self.y is None):
            raise ValueError("Indica las dos coordenadas del foco: horizontal y vertical.")
        return self


class GenerationEffectSchema(BaseModel):
    """Colour effect applied to an edit's result, with any engine: a palette id or three colours."""

    palette: str | None = Field(default=None, min_length=1, max_length=64)
    colors: EffectColors | None = None
    intensity: float = Field(default=DEFAULT_INTENSITY, ge=0, le=1)
    # Up to five spotlights; one without `x`/`y` goes on the result's main face.
    foci: list[EffectFocusSettings] = Field(default_factory=list, max_length=MAX_FOCI)
    # How much of its original colours the main subject (the player) keeps; 0 = no protection.
    protect_subject: float = Field(default=0.0, ge=0, le=1)

    @model_validator(mode="after")
    def _palette_or_colors(self) -> "GenerationEffectSchema":
        if (self.palette is None) == (self.colors is None):
            raise ValueError("Elige una paleta o indica los tres colores, pero no ambos.")
        return self

    def to_domain(self) -> GenerationEffect:
        colors = self.colors
        return GenerationEffect(
            intensity=self.intensity,
            palette=self.palette,
            colors=(colors.shadows, colors.midtones, colors.highlights) if colors else None,
            protect_subject=self.protect_subject,
            foci=tuple(
                EffectFocus(
                    x=f.x, y=f.y, size=f.size, strength=f.strength, ratio=f.ratio, color=f.color
                )
                for f in self.foci
            ),
        )

    @classmethod
    def from_domain(cls, effect: GenerationEffect) -> "GenerationEffectSchema":
        colors = effect.colors
        return cls(
            palette=effect.palette,
            colors=EffectColors(shadows=colors[0], midtones=colors[1], highlights=colors[2])
            if colors
            else None,
            intensity=effect.intensity,
            protect_subject=effect.protect_subject,
            foci=[
                EffectFocusSettings(
                    x=f.x, y=f.y, size=f.size, strength=f.strength, ratio=f.ratio, color=f.color
                )
                for f in effect.foci
            ],
        )


class SavedPaletteCreate(BaseModel):
    """`POST /effects/saved-palettes`: a name and the three colours, with their intensity."""

    name: str = Field(min_length=1, max_length=40)
    colors: EffectColors
    intensity: float = Field(default=DEFAULT_INTENSITY, ge=0, le=1)


class SavedPaletteResponse(BaseModel):
    id: str
    name: str
    colors: EffectColors
    intensity: float
    created_at: datetime

    @classmethod
    def from_domain(cls, palette: SavedPalette) -> "SavedPaletteResponse":
        return cls(
            id=palette.id,
            name=palette.name,
            colors=EffectColors(
                shadows=palette.shadows, midtones=palette.midtones, highlights=palette.highlights
            ),
            intensity=palette.intensity,
            created_at=palette.created_at,
        )
