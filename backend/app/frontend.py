"""Serves the built frontend from the API process for everyday local use (B-06, ADR 0012).

`make start` builds `frontend/dist` with a relative API base (`/api/v1`) and starts the backend
with `FLUX_STUDIO_SERVE_FRONTEND=true`: one process, one origin (`http://127.0.0.1:8000`), no
CORS. Development keeps Vite (`make dev`).

Routing: every GET that is not under `/api` returns the file from `dist` when it exists, and
`index.html` otherwise, so Vue Router's history URLs (`/history`, `/lora/datasets/…`) survive a
reload. Unknown `/api/...` paths stay JSON 404s.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.core.errors import NotFoundError

API_PREFIX = "api/"
# Vite fingerprints everything under dist/assets/, so those files never change in place.
HASHED_DIR = "assets/"
IMMUTABLE = "public, max-age=31536000, immutable"
NO_CACHE = "no-cache"


def mount_frontend(app: FastAPI, dist_dir: Path) -> None:
    """Registers the catch-all route. Call after the API routers so they match first."""
    root = dist_dir.resolve()
    index = root / "index.html"
    if not index.is_file():
        raise RuntimeError(
            f"No se encontró el frontend compilado en {root}. Ejecuta `make start`, que lo "
            "compila antes de arrancar."
        )

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path == "api" or path.startswith(API_PREFIX):
            raise NotFoundError("Ese recurso de la API no existe.")
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            cache = IMMUTABLE if path.startswith(HASHED_DIR) else NO_CACHE
            return FileResponse(candidate, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": NO_CACHE})
