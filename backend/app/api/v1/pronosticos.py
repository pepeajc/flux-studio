from typing import cast

from fastapi import APIRouter, status
from fastapi.responses import FileResponse, Response

from app.api.deps import PronosticoBatchDep, SettingsDep
from app.core.errors import AppError, ConflictError, InvalidInputError, NotFoundError
from app.domain.jobs import ErrorKind
from app.schemas.jobs import error_responses
from app.schemas.pronosticos import (
    PronosticoAspect,
    PronosticoAspectInfo,
    PronosticoBatchRequest,
    PronosticoBatchResponse,
    PronosticoRenderRequest,
    PronosticoSplit,
    PronosticoSplitInfo,
    PronosticoTeam,
    PronosticoTeamsResponse,
)
from app.services.pronosticos.batch import PronosticoBatch
from app.services.pronosticos.catalog import Team, all_teams, find_team
from app.services.pronosticos.renderer import (
    TextOverlay,
    aspect_info,
    matchup_filename,
    render_matchup,
    split_info,
)

router = APIRouter(prefix="/pronosticos", tags=["pronosticos"])


def _team(slug: str) -> Team:
    team = find_team(slug)
    if team is None:
        raise NotFoundError(f"No existe ningún equipo con el identificador «{slug}».")
    return team


@router.get("/teams", response_model=PronosticoTeamsResponse)
def get_teams(settings: SettingsDep) -> PronosticoTeamsResponse:
    """Teams and available formats; `has_logo` tells which ones can be rendered."""
    logos_dir = settings.pronostico_logos_dir
    return PronosticoTeamsResponse(
        aspects=[
            PronosticoAspectInfo(
                id=cast(PronosticoAspect, aspect), label=label, width=width, height=height
            )
            for aspect, label, width, height in aspect_info()
        ],
        splits=[
            PronosticoSplitInfo(id=cast(PronosticoSplit, split), label=label)
            for split, label in split_info()
        ],
        teams=[
            PronosticoTeam(
                slug=team.slug,
                name=team.name,
                abbr=team.abbr,
                bg=team.bg_hex,
                alt=team.alt_hex,
                has_logo=team.has_logo(logos_dir),
            )
            for team in all_teams()
        ],
    )


@router.get(
    "/logos/{slug}",
    response_class=FileResponse,
    responses=error_responses({status.HTTP_404_NOT_FOUND: "Unknown team or missing logo"}),
)
def get_team_logo(slug: str, settings: SettingsDep) -> FileResponse:
    """Normalized logo, for the team pickers. The client never passes a path."""
    team = _team(slug)
    path = team.logo_path(settings.pronostico_logos_dir)
    if not path.is_file():
        raise NotFoundError(f"El logo de {team.name} no está instalado.")
    return FileResponse(
        path,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.post(
    "/render",
    response_class=Response,
    responses={
        status.HTTP_200_OK: {"content": {"image/png": {}}, "description": "PNG matchup image"},
        **error_responses(
            {
                status.HTTP_404_NOT_FOUND: "Unknown team",
                status.HTTP_409_CONFLICT: "Missing normalized logo",
                status.HTTP_422_UNPROCESSABLE_CONTENT: "Same team or unknown format",
            }
        ),
    },
)
def render_pronostico(body: PronosticoRenderRequest, settings: SettingsDep) -> Response:
    """Renders one matchup on demand. Nothing is persisted: the client keeps the bytes."""
    left = _team(body.left)
    right = _team(body.right)
    png = render_matchup(
        left,
        right,
        body.aspect,
        settings.pronostico_logos_dir,
        split=body.split,
        left_color=body.left_color,
        right_color=body.right_color,
        gradient=body.gradient,
        overlay=_overlay(body),
    )
    filename = matchup_filename(left, right, body.aspect)
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


def _overlay(body: PronosticoRenderRequest | PronosticoBatchRequest) -> TextOverlay | None:
    text = (body.text or "").strip()
    if not text:
        return None
    return TextOverlay(
        text=text, size=body.text_size, x=body.text_x, y=body.text_y, color=body.text_color
    )


def _batch_response(batch: PronosticoBatch) -> PronosticoBatchResponse:
    return PronosticoBatchResponse(
        id=batch.id,
        status=batch.status.value,
        total=batch.total,
        done=batch.done,
        error=batch.error,
    )


@router.post(
    "/batch",
    response_model=PronosticoBatchResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=error_responses(
        {
            status.HTTP_404_NOT_FOUND: "Unknown team",
            status.HTTP_409_CONFLICT: "Another batch is running, or a logo is missing",
            status.HTTP_422_UNPROCESSABLE_CONTENT: "Repeated team or fewer than two",
        }
    ),
)
def start_batch(
    body: PronosticoBatchRequest, settings: SettingsDep, batches: PronosticoBatchDep
) -> PronosticoBatchResponse:
    """Starts rendering every pair of the chosen teams (once each) into a ZIP; poll the id."""
    if len(set(body.teams)) != len(body.teams):
        raise InvalidInputError("Un equipo no puede repetirse en el lote.")
    teams = [_team(slug) for slug in body.teams]
    missing = [t.name for t in teams if not t.has_logo(settings.pronostico_logos_dir)]
    if missing:
        raise AppError(
            ErrorKind.NOT_INSTALLED,
            f"Faltan los logos de: {', '.join(missing)}.",
            status_code=status.HTTP_409_CONFLICT,
        )
    batch = batches.start(
        teams,
        body.aspect,
        body.split,
        settings.pronostico_logos_dir,
        gradient=body.gradient,
        both_orders=body.both_orders,
        overlay=_overlay(body),
    )
    return _batch_response(batch)


def _find_batch(batch_id: str, batches: PronosticoBatchDep) -> PronosticoBatch:
    batch = batches.get(batch_id)
    if batch is None:
        raise NotFoundError("No existe ese lote (puede haberse descartado).")
    return batch


@router.get(
    "/batch/{batch_id}",
    response_model=PronosticoBatchResponse,
    responses=error_responses({status.HTTP_404_NOT_FOUND: "Unknown batch"}),
)
def get_batch(batch_id: str, batches: PronosticoBatchDep) -> PronosticoBatchResponse:
    return _batch_response(_find_batch(batch_id, batches))


@router.get(
    "/batch/{batch_id}/download",
    response_class=FileResponse,
    responses={
        status.HTTP_200_OK: {"content": {"application/zip": {}}, "description": "ZIP of PNGs"},
        **error_responses(
            {
                status.HTTP_404_NOT_FOUND: "Unknown batch",
                status.HTTP_409_CONFLICT: "The batch is not completed",
            }
        ),
    },
)
def download_batch(batch_id: str, batches: PronosticoBatchDep) -> FileResponse:
    batch = _find_batch(batch_id, batches)
    if batch.zip_path is None or batch.status.value != "completed":
        raise ConflictError("El lote todavía no está completo.")
    return FileResponse(
        batch.zip_path,
        media_type="application/zip",
        filename="pronosticos.zip",
    )


@router.delete(
    "/batch/{batch_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses({status.HTTP_404_NOT_FOUND: "Unknown batch"}),
)
def discard_batch(batch_id: str, batches: PronosticoBatchDep) -> Response:
    """Cancels a running batch, or throws away a finished one and its ZIP."""
    if not batches.discard(batch_id):
        raise NotFoundError("No existe ese lote (puede haberse descartado).")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
