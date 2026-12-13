from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repository root: backend/app/core/config.py → parents[3]
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables and `backend/.env`.

    Every variable uses the `FLUX_STUDIO_` prefix, e.g. `FLUX_STUDIO_PORT=8000`.
    """

    model_config = SettingsConfigDict(
        env_prefix="FLUX_STUDIO_",
        env_file=("../local.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "Flux Studio"
    environment: Literal["development", "production", "test"] = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    # Only applied in development; the API listens on localhost and is not exposed to the LAN.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    log_level: Literal["debug", "info", "warning", "error"] = "info"

    # Runtime data (images, thumbnails, SQLite). Ignored by Git.
    storage_dir: Path = REPO_ROOT / "storage"

    # Upload limits (mirror frontend/src/modules/editor/imageInput.ts). A photo larger than the
    # engine's working size is accepted and downscaled into a working copy (never upscaled).
    max_upload_bytes: int = 50 * 1024**2
    max_image_side: int = 8192
    min_image_side: int = 64
    # Hard cap for the working copy an engine receives. The editor picks a lower size by default
    # (ADR 0014); this only rejects absurd values and protects time and memory.
    max_working_side: int = 4096

    # Development-only simulated engine. None = enabled only when environment == "development".
    enable_mock_provider: bool | None = None
    # Multiplies the mock engine's delays; 0 makes it instant (tests).
    mock_delay_scale: float = 1.0

    # FLUX.2 Klein 4B (FAST engine, phase 4). Weights live outside Git in `models/`; the values
    # are the benchmark-recommended config (docs/research/benchmarks/2026-12-04-klein4b.md).
    klein_provider_enabled: bool = True
    klein_model_dir: Path = REPO_ROOT / "models" / "FLUX.2-klein-4B"
    klein_quantize: int | None = 4
    klein_small_text_encoder: bool = True
    klein_mlx_cache_limit_gb: float = 2.0

    # FLUX 3 Image Klein (QUALITY engine, phase 5): mflux-community's pre-quantized q4 weights,
    # outside Git (docs/research/benchmarks/2026-12-05-quality.md).
    flux3_provider_enabled: bool = True
    flux3_model_dir: Path = REPO_ROOT / "models" / "flux-3-image-klein-mflux-q4"
    flux3_mlx_cache_limit_gb: float = 2.0

    # FLUX.2 Klein Base 4B (training base for edit LoRAs, phase 6). The distilled klein-4B
    # reuses `klein_model_dir`; revision recorded in app/domain/training.py (verified on HF).
    training_base_model_dir: Path = REPO_ROOT / "models" / "FLUX.2-klein-base-4B"
    # The same base also runs edits that apply an adapter trained on it (ADR 0011); it is only
    # ever used with a LoRA, never by Auto. q4 with the FULL text encoder: the small one breaks
    # the base's edits (measured on the M4, 2026-12-07; see klein_base.py).
    klein_base_provider_enabled: bool = True
    klein_base_quantize: int | None = 4
    klein_base_small_text_encoder: bool = False
    klein_base_mlx_cache_limit_gb: float = 2.0

    # Camera-angle engine (B-23, ADR 0013): Qwen-Image-Edit-2511 + Lightning 8 steps + the fal
    # Multiple-Angles LoRA, the recipe measured on the M4 (docs/research/benchmarks/
    # 2026-12-08-b23-angulos-luz.md): q4, low RAM, angle LoRA at 0.9. Only chosen explicitly.
    qwen_angles_provider_enabled: bool = True
    qwen_angles_model_dir: Path = REPO_ROOT / "models" / "Qwen-Image-Edit-2511"
    qwen_angles_lightning_path: Path = (
        REPO_ROOT
        / "models"
        / "Qwen-Image-Edit-2511-Lightning"
        / "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors"
    )
    # The fal LoRA with its keys renamed `transformer.` → `diffusion_model.` (mflux 0.24 does
    # not map the diffusers PEFT prefix; see docs/development.md).
    qwen_angles_lora_path: Path = (
        REPO_ROOT
        / "models"
        / "Qwen-Image-Edit-2511-Multiple-Angles-LoRA"
        / "mflux-keys.safetensors"
    )
    qwen_angles_quantize: int | None = 4
    qwen_angles_lora_scale: float = 0.9
    qwen_angles_mlx_cache_limit_gb: float = 2.0

    # Cloud editing (B-32, ADR 0015): FLUX.2 Klein 4B on Cloudflare Workers AI. It is only used
    # with the explicit `cloud` preference (Auto never leaves the machine); with credentials it
    # is offered in the catalog, and `FLUX_STUDIO_CLOUDFLARE_PROVIDER_ENABLED=false` hides it.
    cloudflare_provider_enabled: bool = True
    cloudflare_account_id: str = Field(
        default="",
        validation_alias=AliasChoices("FLUX_STUDIO_CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_ACCOUNT_ID"),
    )
    cloudflare_api_token: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("FLUX_STUDIO_CLOUDFLARE_API_TOKEN", "CLOUDFLARE_API_TOKEN"),
    )
    cloudflare_model: str = "@cf/black-forest-labs/flux-2-klein-4b"
    cloudflare_timeout_seconds: float = 120.0
    # Cloudflare rejects references of 512x512 or more; the provider reuses the working-copy
    # helper (ADR 0014) to shrink the reference, while the output keeps the chosen size.
    cloudflare_max_reference_side: int = 511
    cloudflare_max_output_side: int = 1920

    # NBA matchup images (pronósticos). The normalized logos are trademarks and live outside
    # Git; `scripts/sync_pronostico_logos.py` copies them here. Teams without a logo are listed
    # but cannot be rendered.
    pronostico_logos_dir: Path = REPO_ROOT / "storage" / "pronostico_logos"

    # Keep macOS awake (caffeinate -i) while jobs are queued or running (B-22).
    prevent_sleep: bool = True

    # Everyday local use (`make start`, ADR 0012): the API process also serves the built
    # frontend, so the app is one origin on 127.0.0.1:8000. Development uses Vite instead.
    serve_frontend: bool = False
    frontend_dist_dir: Path = REPO_ROOT / "frontend" / "dist"

    @property
    def mock_provider_enabled(self) -> bool:
        if self.enable_mock_provider is None:
            return self.environment == "development"
        return self.enable_mock_provider

    @property
    def cloudflare_configured(self) -> bool:
        """Opt-in cloud editing is usable: enabled and with both credentials."""
        return (
            self.cloudflare_provider_enabled
            and bool(self.cloudflare_account_id.strip())
            and bool(self.cloudflare_api_token.get_secret_value().strip())
        )

    @property
    def database_path(self) -> Path:
        return self.storage_dir / "flux_studio.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
