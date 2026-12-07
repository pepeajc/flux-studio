from fastapi import APIRouter

from app.api.deps import DatabaseDep, ProvidersDep
from app.schemas.training import LoraSummary
from app.services.loras import list_loras

router = APIRouter(prefix="/loras", tags=["loras"])


@router.get("", response_model=list[LoraSummary])
def get_loras(db: DatabaseDep, providers: ProvidersDep) -> list[LoraSummary]:
    """Adapters the editor can apply, each with the only engine compatible with it."""
    return list_loras(db, providers)
