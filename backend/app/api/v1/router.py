from fastapi import APIRouter

from app.api.v1 import (
    assets,
    batches,
    datasets,
    effects,
    generations,
    health,
    history,
    jobs,
    loras,
    maintenance,
    models,
    presets,
    pronosticos,
    system,
    trainings,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(system.router)
api_router.include_router(models.router)
api_router.include_router(generations.router)
api_router.include_router(jobs.router)
api_router.include_router(history.router)
api_router.include_router(assets.router)
api_router.include_router(maintenance.router)
api_router.include_router(datasets.router)
api_router.include_router(trainings.router)
api_router.include_router(loras.router)
api_router.include_router(pronosticos.router)
api_router.include_router(effects.router)
api_router.include_router(presets.router)
api_router.include_router(batches.router)
