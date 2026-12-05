from app.core.config import Settings
from app.core.errors import AppError
from app.domain.jobs import ErrorKind
from app.services.inference.base import EditProvider
from app.services.inference.klein import KleinProvider
from app.services.inference.mock import MockProvider


class ProviderRegistry:
    """Picks the provider for an edit.

    Preferences (plan §8): `fast` uses the FAST engine when installed; `auto` falls back to
    whatever exists; `quality` has no engine yet (phase 5). In development the simulated engine
    keeps every preference working, marked as simulated in the generation.
    """

    def __init__(self, settings: Settings) -> None:
        self.mock: MockProvider | None = (
            MockProvider(settings.mock_delay_scale) if settings.mock_provider_enabled else None
        )
        self.klein = KleinProvider(settings)

    @property
    def simulated_available(self) -> bool:
        return self.mock is not None

    @property
    def installed_model_ids(self) -> frozenset[str]:
        """Model ids this registry could run right now (for GET /models runtime status)."""
        if self.klein.is_installed:
            return frozenset({self.klein.id})
        return frozenset()

    def resolve(self, model_preference: str) -> EditProvider:
        if self.klein.is_installed and model_preference in ("auto", "fast"):
            return self.klein
        if self.mock is not None and model_preference in ("auto", "fast"):
            return self.mock
        if model_preference == "quality":
            raise AppError(
                ErrorKind.NOT_INSTALLED,
                "El perfil QUALITY todavía no tiene motor instalado.",  # phase 5
                status_code=409,
            )
        raise AppError(
            ErrorKind.NOT_INSTALLED, "Ningún motor está instalado todavía.", status_code=409
        )

    async def release_all(self) -> None:
        """Frees provider state on shutdown (the mock's release is a no-op)."""
        if self.mock is not None:
            await self.mock.release()
        await self.klein.release()
