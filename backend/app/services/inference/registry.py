from app.core.config import Settings
from app.core.errors import AppError
from app.domain.jobs import ErrorKind
from app.services.inference.base import EditProvider
from app.services.inference.mock import MockProvider


class ProviderRegistry:
    """Picks the provider for an edit. Real providers are added in phases 4-5."""

    def __init__(self, settings: Settings) -> None:
        self.mock: MockProvider | None = (
            MockProvider(settings.mock_delay_scale) if settings.mock_provider_enabled else None
        )

    @property
    def simulated_available(self) -> bool:
        return self.mock is not None

    def resolve(self, model_preference: str) -> EditProvider:
        # No real providers yet: every preference resolves to the mock in development. The
        # requested preference is still stored with the generation.
        if self.mock is not None:
            return self.mock
        raise AppError(
            ErrorKind.NOT_INSTALLED, "Ningún motor está instalado todavía.", status_code=409
        )
