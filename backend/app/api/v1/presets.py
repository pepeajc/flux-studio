from fastapi import APIRouter, status
from fastapi.responses import Response

from app.api.deps import DatabaseDep
from app.schemas.batches import PresetBody, PresetResponse
from app.schemas.jobs import error_responses
from app.services.presets import create_preset, read_presets, remove_preset, replace_preset

router = APIRouter(prefix="/presets", tags=["presets"])

WRITE_ERRORS = error_responses(
    {
        status.HTTP_404_NOT_FOUND: "Unknown preset or palette",
        status.HTTP_409_CONFLICT: "Another preset has that name",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "No angle nor effect, or an invalid effect",
    }
)


# Sync endpoints: SQLite runs in FastAPI's threadpool.
@router.get("", response_model=list[PresetResponse])
def list_presets(db: DatabaseDep) -> list[PresetResponse]:
    """Saved presets (`angle?` + `effect?`), by name."""
    return read_presets(db)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=PresetResponse,
    responses=WRITE_ERRORS,
)
def post_preset(body: PresetBody, db: DatabaseDep) -> PresetResponse:
    """Saves a preset. It needs an angle, an effect or both; names are unique (case ignored)."""
    return create_preset(db, body)


@router.put("/{preset_id}", response_model=PresetResponse, responses=WRITE_ERRORS)
def put_preset(preset_id: str, body: PresetBody, db: DatabaseDep) -> PresetResponse:
    """Replaces a preset. Batches already created keep their own copy."""
    return replace_preset(db, preset_id, body)


@router.delete(
    "/{preset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses({status.HTTP_404_NOT_FOUND: "Unknown preset"}),
)
def delete_preset(preset_id: str, db: DatabaseDep) -> Response:
    """Deletes a preset. Batches keep their copy."""
    remove_preset(db, preset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
