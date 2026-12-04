from fastapi import APIRouter

from app.schemas.models import ModelInfo, ModelsResponse
from app.services.models.registry import get_model_runtime, list_model_definitions

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=ModelsResponse)
async def list_models() -> ModelsResponse:
    return ModelsResponse(
        models=[
            ModelInfo.from_domain(definition, get_model_runtime(definition.id))
            for definition in list_model_definitions()
        ]
    )
