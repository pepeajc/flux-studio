from collections.abc import Callable

import psutil

from app.core.config import Settings
from app.core.errors import AppError
from app.domain.jobs import ErrorKind
from app.services.inference.base import EditProvider
from app.services.inference.cloudflare import CloudflareProvider
from app.services.inference.flux3 import Flux3KleinProvider
from app.services.inference.klein import KleinProvider
from app.services.inference.klein_base import KleinBaseProvider
from app.services.inference.mflux_engine import MfluxEditProvider, ResidentSlot
from app.services.inference.mock import MockProvider
from app.services.inference.qwen_angles import QwenAnglesProvider
from app.services.models.registry import get_model_definition

MemoryProbe = Callable[[], int]


def _available_memory() -> int:
    return int(psutil.virtual_memory().available)


class ProviderRegistry:
    """Picks the provider for an edit (plan §2, «Política del selector Auto»).

    - `quality` → FLUX 3 Image Klein; `fast` → FLUX.2 Klein 4B. An explicit choice is never
      swapped for another engine: if it is missing, the request is refused (409).
    - `auto` → QUALITY when it is installed and can load safely, otherwise FAST. «Safely» means
      the free memory, plus what releasing the other resident engine would give back, covers
      QUALITY's measured peak footprint.
    - In development the simulated engine keeps `auto`/`fast` working, marked as simulated.
    - An edit with a LoRA adapter runs on the engine of the adapter's exact base
      (`resolve_for_lora`, ADR 0011): FAST for adapters of the distilled klein-4B, Klein Base
      for those of klein-base-4B. Auto never picks Klein Base on its own.
    - The camera-angle engine (Qwen, ADR 0013) only runs when asked for (`resolve_angles`);
      Auto never picks it.

    Real engines share a `ResidentSlot`: loading one releases the other first.
    """

    def __init__(self, settings: Settings, memory_probe: MemoryProbe = _available_memory) -> None:
        self.mock: MockProvider | None = (
            MockProvider(settings.mock_delay_scale) if settings.mock_provider_enabled else None
        )
        self._slot = ResidentSlot()
        self.klein = KleinProvider(settings, self._slot)
        self.flux3 = Flux3KleinProvider(settings, self._slot)
        self.klein_base = KleinBaseProvider(settings, self._slot)
        self.qwen_angles = QwenAnglesProvider(settings, self._slot)
        self.cloudflare = CloudflareProvider(settings)
        self._memory_probe = memory_probe

    @property
    def simulated_available(self) -> bool:
        return self.mock is not None

    @property
    def installed_model_ids(self) -> frozenset[str]:
        """Model ids this registry could run right now (for GET /models runtime status)."""
        return frozenset(p.id for p in self._all if p.is_installed)

    @property
    def _real(self) -> tuple[MfluxEditProvider, ...]:
        return (self.flux3, self.klein, self.klein_base, self.qwen_angles)

    @property
    def _all(self) -> tuple[MfluxEditProvider | CloudflareProvider, ...]:
        return (*self._real, self.cloudflare)

    def resolve(self, model_preference: str) -> EditProvider:
        if model_preference == "cloud":
            if self.cloudflare.is_installed:
                return self.cloudflare
            raise AppError(
                ErrorKind.NOT_INSTALLED,
                "El motor en la nube no está configurado: faltan las credenciales de Cloudflare.",
                status_code=409,
            )
        if model_preference == "quality":
            if self.flux3.is_installed:
                return self.flux3
            raise AppError(
                ErrorKind.NOT_INSTALLED, "El motor QUALITY no está instalado.", status_code=409
            )
        if model_preference == "auto" and self.quality_fits():
            return self.flux3
        if self.klein.is_installed:
            return self.klein
        if self.mock is not None:
            return self.mock
        raise AppError(
            ErrorKind.NOT_INSTALLED, "Ningún motor está instalado todavía.", status_code=409
        )

    def resolve_for_lora(self, base_model: str) -> EditProvider:
        """The engine for an adapter trained on `base_model` (its revision is checked by the
        caller). In development the simulated engine stands in when that engine is missing."""
        providers: dict[str, MfluxEditProvider] = {
            self.klein.id: self.klein,
            self.klein_base.id: self.klein_base,
        }
        provider = providers.get(base_model)
        if provider is None:
            raise AppError(
                ErrorKind.CONFLICT,
                "Ningún motor puede aplicar adaptadores de esa base.",
                status_code=409,
            )
        if provider.is_installed:
            return provider
        if self.mock is not None:
            return self.mock
        raise AppError(
            ErrorKind.NOT_INSTALLED,
            f"El motor {provider.name}, el único compatible con este adaptador, no está instalado.",
            status_code=409,
        )

    def resolve_angles(self) -> EditProvider:
        """The camera-angle engine, chosen explicitly. Never swapped for another one: without
        it the request is refused (409). The simulator stands in during development."""
        if self.qwen_angles.is_installed:
            return self.qwen_angles
        if self.mock is not None:
            return self.mock
        raise AppError(
            ErrorKind.NOT_INSTALLED, "El motor de ángulos no está instalado.", status_code=409
        )

    def quality_fits(self) -> bool:
        """Whether Auto may pick QUALITY: installed and with room to load it."""
        if not self.flux3.is_installed:
            return False
        if self.flux3.is_loaded:
            return True
        needed = _estimated_bytes(self.flux3)
        others = (self.klein, self.klein_base, self.qwen_angles)
        reclaimable = sum(_estimated_bytes(p) for p in others if p.is_loaded)
        return self._memory_probe() + reclaimable >= needed

    async def release_all(self) -> None:
        """Frees provider state on shutdown (the mock's release is a no-op)."""
        if self.mock is not None:
            await self.mock.release()
        for provider in self._all:
            await provider.release()
        self._slot.shutdown()

    async def release_resident(self) -> None:
        """Frees the resident engine before another heavy job (training) needs the memory.

        Unlike `release_all`, the MLX thread keeps working for later edits.
        """
        if self.mock is not None:
            await self.mock.release()
        for provider in self._all:
            await provider.release()


def _estimated_bytes(provider: MfluxEditProvider) -> int:
    definition = get_model_definition(provider.id)
    if definition is None or definition.estimated_memory_bytes is None:
        return 0
    return definition.estimated_memory_bytes
