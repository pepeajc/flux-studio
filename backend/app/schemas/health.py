from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """`HealthResponse` contract (ADR 0008: types generated from the OpenAPI schema)."""

    status: Literal["ok"]
    app_name: str
    version: str
    api_version: Literal["v1"]
    environment: str
