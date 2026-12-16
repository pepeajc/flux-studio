"""Saved colour palettes of the effects (B-39)."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class SavedPalette:
    """Three colours picked by hand, kept with a name and the intensity they looked good at."""

    id: str
    name: str
    shadows: str
    midtones: str
    highlights: str
    intensity: float
    created_at: datetime
