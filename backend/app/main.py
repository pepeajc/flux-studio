import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.db.database import Database
from app.frontend import mount_frontend
from app.services.inference.registry import ProviderRegistry
from app.services.jobs.manager import JobManager
from app.services.pronosticos.batch import PronosticoBatchManager
from app.services.storage.files import FileStore
from app.services.system.sleep_guard import make_sleep_guard

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepares storage and the database, then runs the job worker for the app's lifetime."""
    db: Database = app.state.db
    files: FileStore = app.state.files
    jobs: JobManager = app.state.jobs

    files.ensure_dirs()
    version = db.migrate()
    logger.info("Storage at %s (schema v%d)", files.root, version)
    await jobs.start()
    try:
        yield
    finally:
        await jobs.stop()
        await asyncio.to_thread(app.state.pronostico_batches.close)
        await app.state.providers.release_all()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)

    # Services are built here (no I/O) and started in `lifespan`.
    db = Database(settings.database_path)
    files = FileStore(settings.storage_dir, db)
    app.state.settings = settings
    app.state.db = db
    app.state.files = files
    app.state.providers = ProviderRegistry(settings)
    app.state.pronostico_batches = PronosticoBatchManager()
    app.state.jobs = JobManager(db, files, make_sleep_guard(settings.prevent_sleep))

    if settings.environment == "development":
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    register_error_handlers(app)
    app.include_router(api_router)
    if settings.serve_frontend:
        mount_frontend(app, settings.frontend_dist_dir)  # after the API: its routes match first
    return app


app = create_app()
