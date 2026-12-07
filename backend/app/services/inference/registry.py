from collections.abc import Callable

import psutil

from app.core.config import Settings
from app.core.errors import AppError
from app.domain.jobs import ErrorKind
from app.services.inference.base import EditProvider
from app.services.inference.flux3 import Flux3KleinProvider
from app.services.inference.klein import KleinProvider
from app.services.inference.mflux_engine import MfluxEditProvider, ResidentSlot
from app.services.inference.mock import MockProvider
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

    Real engines share a `ResidentSlot`: loading one releases the other first.
    """

    def __init__(self, settings: Settings, memory_probe: MemoryProbe = _available_memory) -> None:
        self.mock: MockProvider | None = (
            MockProvider(settings.mock_delay_scale) if settings.mock_provider_enabled else None
        )
        self._slot = ResidentSlot()
        self.klein = KleinProvider(settings, self._slot)
        self.flux3 = Flux3KleinProvider(settings, self._slot)
        self._memory_probe = memory_probe

    @property
    def simulated_available(self) -> bool:
        return self.mock is not None

    @property
    def installed_model_ids(self) -> frozenset[str]:
        """Model ids this registry could run right now (for GET /models runtime status)."""
        return frozenset(p.id for p in (self.flux3, self.klein) if p.is_installed)

    def resolve(self, model_preference: str) -> EditProvider:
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

    def quality_fits(self) -> bool:
        """Whether Auto may pick QUALITY: installed and with room to load it."""
        if not self.flux3.is_installed:
            return False
        if self.flux3.is_loaded:
            return True
        needed = _estimated_bytes(self.flux3)
        reclaimable = _estimated_bytes(self.klein) if self.klein.is_loaded else 0
        return self._memory_probe() + reclaimable >= needed

    async def release_all(self) -> None:
        """Frees provider state on shutdown (the mock's release is a no-op)."""
        if self.mock is not None:
            await self.mock.release()
        await self.klein.release()
        await self.flux3.release()
        self._slot.shutdown()

    async def release_resident(self) -> None:
        """Frees the resident engine before another heavy job (training) needs the memory.

        Unlike `release_all`, the MLX thread keeps working for later edits.
        """
        if self.mock is not None:
            await self.mock.release()
        await self.klein.release()
        await self.flux3.release()


def _estimated_bytes(provider: MfluxEditProvider) -> int:
    definition = get_model_definition(provider.id)
    if definition is None or definition.estimated_memory_bytes is None:
        return 0
    return definition.estimated_memory_bytes
