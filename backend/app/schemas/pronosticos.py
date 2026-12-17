"""Contracts for the NBA matchup image generator (pronósticos)."""

from typing import Literal

from pydantic import BaseModel, Field

# Output formats the renderer knows (keys of renderer.ASPECT_SIZES).
PronosticoAspect = Literal["16:9", "1:1", "3:5"]
# How the two colour fields meet (keys of renderer.SPLITS).
PronosticoSplit = Literal["diagonal", "zigzag", "wave"]


class PronosticoAspectInfo(BaseModel):
    """One output format with the pixel size it produces."""

    id: PronosticoAspect
    label: str
    width: int
    height: int


class PronosticoSplitInfo(BaseModel):
    """One way of meeting the two colour fields (diagonal, zigzag, wave)."""

    id: PronosticoSplit
    label: str


class PronosticoTeam(BaseModel):
    slug: str
    name: str
    abbr: str
    # Default background colour of the team's side, served as a hex string for the colour pickers.
    bg: str
    alt: str
    # False when the normalized logo is missing from storage/pronostico_logos.
    has_logo: bool


class PronosticoTeamsResponse(BaseModel):
    aspects: list[PronosticoAspectInfo]
    splits: list[PronosticoSplitInfo]
    teams: list[PronosticoTeam]


class PronosticoRenderRequest(BaseModel):
    left: str = Field(min_length=1, max_length=64)
    right: str = Field(min_length=1, max_length=64)
    aspect: PronosticoAspect = "16:9"
    split: PronosticoSplit = "diagonal"
    # `#RRGGBB` overrides; omitted means the team colour (with automatic contrast adjustment).
    left_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    right_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    # Each side fades from a lighter top to a darker bottom around its colour.
    gradient: bool = False
    # Optional free text centred on the image (e.g. «VS» and a date); empty means none.
    # `text_size` multiplies the base size; offsets are fractions of the width/height.
    text: str | None = Field(default=None, max_length=80)
    text_size: float = Field(default=1.0, ge=0.3, le=3.0)
    text_x: float = Field(default=0.0, ge=-0.5, le=0.5)
    text_y: float = Field(default=0.0, ge=-0.5, le=0.5)
    text_color: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")


class PronosticoBatchRequest(BaseModel):
    """Every pair of the chosen teams, in one format and one cut (team colours as they come)."""

    teams: list[str] = Field(min_length=2, max_length=30)
    aspect: PronosticoAspect = "16:9"
    split: PronosticoSplit = "diagonal"
    gradient: bool = False
    # Also render each pair the other way round (home/away): n·(n-1) images instead of n·(n-1)/2.
    both_orders: bool = False
    # Optional free text centred on the image (e.g. «VS» and a date); empty means none.
    # `text_size` multiplies the base size; offsets are fractions of the width/height.
    text: str | None = Field(default=None, max_length=80)
    text_size: float = Field(default=1.0, ge=0.3, le=3.0)
    text_x: float = Field(default=0.0, ge=-0.5, le=0.5)
    text_y: float = Field(default=0.0, ge=-0.5, le=0.5)
    text_color: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")


class PronosticoBatchResponse(BaseModel):
    """Progress of the batch; the ZIP can be downloaded once `status` is `completed`."""

    id: str
    status: Literal["running", "completed", "cancelled", "failed"]
    total: int
    done: int
    error: str | None = None
