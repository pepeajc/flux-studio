from pydantic import BaseModel, Field


class PlatformInfo(BaseModel):
    """`PlatformInfo` contract (ADR 0008: types generated from the OpenAPI schema)."""

    os: str = Field(description="Operating system name, e.g. 'macOS'.")
    os_version: str
    architecture: str = Field(description="Machine architecture, e.g. 'arm64'.")
    chip: str | None = Field(description="CPU/SoC name when it can be detected, e.g. 'Apple M4'.")
    apple_silicon: bool
    python_version: str


class MemoryInfo(BaseModel):
    """`MemoryInfo` contract (ADR 0008: types generated from the OpenAPI schema).

    Unified memory on Apple Silicon is shared by macOS, apps and models. `available_bytes` is
    psutil's estimate of memory that can be used without swapping (on macOS: inactive + free).
    """

    total_bytes: int
    available_bytes: int
    used_percent: float


class SystemResourcesResponse(BaseModel):
    """`SystemResourcesResponse` contract (ADR 0008: types generated from the OpenAPI schema)."""

    platform: PlatformInfo
    memory: MemoryInfo
