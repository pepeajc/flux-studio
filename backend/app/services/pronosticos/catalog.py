"""NBA teams for the matchup image generator (pronósticos).

The catalog is bundled (names, abbreviations and an editable background palette); the logos
themselves are trademarks and live outside Git, under `storage/pronostico_logos/`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

TEAMS_FILE = Path(__file__).with_name("teams.json")


@dataclass(frozen=True, slots=True)
class Team:
    slug: str
    name: str
    abbr: str
    # Background colour of the team's side of the split, and a fallback for low-contrast pairs.
    bg: tuple[int, int, int]
    alt: tuple[int, int, int]

    @property
    def logo_filename(self) -> str:
        return f"{self.slug}.png"

    @property
    def bg_hex(self) -> str:
        return _hex(self.bg)

    @property
    def alt_hex(self) -> str:
        return _hex(self.alt)

    def logo_path(self, logos_dir: Path) -> Path:
        return logos_dir / self.logo_filename

    def has_logo(self, logos_dir: Path) -> bool:
        return self.logo_path(logos_dir).is_file()


def _rgb(value: str) -> tuple[int, int, int]:
    raw = value.lstrip("#")
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


@lru_cache(maxsize=1)
def all_teams() -> tuple[Team, ...]:
    data = json.loads(TEAMS_FILE.read_text(encoding="utf-8"))
    return tuple(
        Team(
            slug=str(item["slug"]),
            name=str(item["name"]),
            abbr=str(item["abbr"]),
            bg=_rgb(str(item["bg"])),
            alt=_rgb(str(item["alt"])),
        )
        for item in data["teams"]
    )


def find_team(slug: str) -> Team | None:
    return next((team for team in all_teams() if team.slug == slug), None)


def teams_with_logos(logos_dir: Path) -> tuple[Team, ...]:
    return tuple(team for team in all_teams() if team.has_logo(logos_dir))
