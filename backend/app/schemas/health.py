from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Mirror of `HealthResponse` in `frontend/src/types/api.ts`. Keep both in sync."""

    status: Literal["ok"]
    app_name: str
    version: str
    api_version: Literal["v1"]
    environment: str
