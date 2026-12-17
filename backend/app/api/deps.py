from typing import Annotated, cast

from fastapi import Depends, Request

from app.core.config import Settings
from app.db.database import Database
from app.services.inference.registry import ProviderRegistry
from app.services.jobs.manager import JobManager
from app.services.pronosticos.batch import PronosticoBatchManager
from app.services.storage.files import FileStore


def get_app_settings(request: Request) -> Settings:
    """Settings the running app was created with (see `create_app`)."""
    return cast(Settings, request.app.state.settings)


def get_database(request: Request) -> Database:
    return cast(Database, request.app.state.db)


def get_file_store(request: Request) -> FileStore:
    return cast(FileStore, request.app.state.files)


def get_providers(request: Request) -> ProviderRegistry:
    return cast(ProviderRegistry, request.app.state.providers)


def get_job_manager(request: Request) -> JobManager:
    return cast(JobManager, request.app.state.jobs)


def get_pronostico_batches(request: Request) -> PronosticoBatchManager:
    return cast(PronosticoBatchManager, request.app.state.pronostico_batches)


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DatabaseDep = Annotated[Database, Depends(get_database)]
FileStoreDep = Annotated[FileStore, Depends(get_file_store)]
ProvidersDep = Annotated[ProviderRegistry, Depends(get_providers)]
JobManagerDep = Annotated[JobManager, Depends(get_job_manager)]
PronosticoBatchDep = Annotated[PronosticoBatchManager, Depends(get_pronostico_batches)]
