from fastapi import APIRouter

from app.schemas.system import SystemResourcesResponse
from app.services.system.resources import get_system_resources

router = APIRouter(prefix="/system", tags=["system"])


# Sync on purpose: psutil and the first `sysctl` call are blocking, so FastAPI runs this
# endpoint in its threadpool instead of on the event loop.
@router.get("/resources", response_model=SystemResourcesResponse)
def system_resources() -> SystemResourcesResponse:
    return get_system_resources()
