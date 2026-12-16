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


class PronosticoBatchRequest(BaseModel):
    """Every pair of the chosen teams, in one format and one cut (team colours as they come)."""

    teams: list[str] = Field(min_length=2, max_length=30)
    aspect: PronosticoAspect = "16:9"
    split: PronosticoSplit = "diagonal"
    gradient: bool = False


class PronosticoBatchResponse(BaseModel):
    """Progress of the batch; the ZIP can be downloaded once `status` is `completed`."""

    id: str
    status: Literal["running", "completed", "cancelled", "failed"]
    total: int
    done: int
    error: str | None = None
