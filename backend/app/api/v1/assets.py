from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import FileResponse

from app.api.deps import DatabaseDep, FileStoreDep
from app.core.errors import NotFoundError
from app.db.repositories import get_asset
from app.schemas.jobs import error_responses

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get(
    "/{asset_id}",
    response_class=FileResponse,
    responses=error_responses({status.HTTP_404_NOT_FOUND: "Asset not found"}),
)
def get_asset_file(
    asset_id: str,
    db: DatabaseDep,
    files: FileStoreDep,
    download: Annotated[bool, Query(description="Send as an attachment to save")] = False,
) -> FileResponse:
    """Serves a stored image by id. Clients never pass paths, only ids."""
    asset = get_asset(db, asset_id)
    if asset is None:
        raise NotFoundError("Esa imagen no existe.")
    path = files.resolve(asset)
    if not path.is_file():
        raise NotFoundError("El archivo de esa imagen ya no está en el almacenamiento.")
    return FileResponse(
        path,
        media_type=asset.mime_type,
        filename=asset.filename,
        content_disposition_type="attachment" if download else "inline",
        # Asset files never change once written.
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )
