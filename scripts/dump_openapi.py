"""Dumps the backend OpenAPI schema to `frontend/src/types/openapi.json`.

`make api-types` runs it (with the backend environment) and then generates the TypeScript
types with `openapi-typescript` (ADR 0008). Needs no running server and no I/O.

Usage (from `backend/`): `uv run ../scripts/dump_openapi.py`
"""

import json
from pathlib import Path

from app.core.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "frontend" / "src" / "types" / "openapi.json"


def main() -> None:
    app = create_app(Settings(_env_file=None))
    schema = app.openapi()
    OUTPUT.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n")
    print(f"OpenAPI schema written to {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
