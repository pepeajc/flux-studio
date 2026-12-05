from fastapi import APIRouter

from app.api.deps import ProvidersDep
from app.schemas.models import ModelInfo, ModelsResponse
from app.services.models.registry import get_model_runtime, list_model_definitions

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=ModelsResponse)
async def list_models(providers: ProvidersDep) -> ModelsResponse:
    installed = providers.installed_model_ids
    return ModelsResponse(
        models=[
            ModelInfo.from_domain(definition, get_model_runtime(definition.id, installed))
            for definition in list_model_definitions()
        ],
        simulated_engine_available=providers.simulated_available,
    )
