"""Copies the normalized NBA logos into `storage/pronostico_logos/` (outside Git).

The logos are trademarks, so they are never versioned: the app only reads them from storage.
The source is the normalized output of `nba/normalize_logos.py` (one PNG per team slug); run
that script first if the folder does not exist yet.

Usage (from `backend/`):
    uv run ../scripts/sync_pronostico_logos.py
    uv run ../scripts/sync_pronostico_logos.py --source /ruta/a/nba/assets/logos
"""

import argparse
import shutil
from pathlib import Path

from app.core.config import Settings
from app.services.pronosticos.catalog import Team, all_teams

DEFAULT_SOURCE = Path.home() / "Escritorio" / "nba" / "assets" / "logos"


def main() -> None:
    parser = argparse.ArgumentParser(description="Copia los logos normalizados a storage/")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument(
        "--dest",
        type=Path,
        default=None,
        help="carpeta destino (por defecto, FLUX_STUDIO_PRONOSTICO_LOGOS_DIR)",
    )
    args = parser.parse_args()

    if not args.source.is_dir():
        raise SystemExit(
            f"No existe la carpeta de logos normalizados: {args.source}\n"
            "Genéralos primero con `python nba/normalize_logos.py` o indica --source."
        )

    dest = args.dest or Settings(_env_file=None).pronostico_logos_dir
    dest.mkdir(parents=True, exist_ok=True)

    copied: list[Team] = []
    missing: list[Team] = []
    for team in all_teams():
        source = args.source / team.logo_filename
        if source.is_file():
            shutil.copy2(source, dest / team.logo_filename)
            copied.append(team)
        else:
            missing.append(team)

    print(f"{len(copied)} logos copiados a {dest}")
    for team in missing:
        print(f"aviso: falta el logo de {team.name} ({team.slug}.png)")


if __name__ == "__main__":
    main()
