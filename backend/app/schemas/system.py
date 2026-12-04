from pydantic import BaseModel, Field


class PlatformInfo(BaseModel):
    """Mirror of `PlatformInfo` in `frontend/src/types/api.ts`."""

    os: str = Field(description="Operating system name, e.g. 'macOS'.")
    os_version: str
    architecture: str = Field(description="Machine architecture, e.g. 'arm64'.")
    chip: str | None = Field(description="CPU/SoC name when it can be detected, e.g. 'Apple M4'.")
    apple_silicon: bool
    python_version: str


class MemoryInfo(BaseModel):
    """Mirror of `MemoryInfo` in `frontend/src/types/api.ts`.

    Unified memory on Apple Silicon is shared by macOS, apps and models. `available_bytes` is
    psutil's estimate of memory that can be used without swapping (on macOS: inactive + free).
    """

    total_bytes: int
    available_bytes: int
    used_percent: float


class SystemResourcesResponse(BaseModel):
    """Mirror of `SystemResourcesResponse` in `frontend/src/types/api.ts`."""

    platform: PlatformInfo
    memory: MemoryInfo
