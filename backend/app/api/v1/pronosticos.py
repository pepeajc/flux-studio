from typing import cast

from fastapi import APIRouter, status
from fastapi.responses import FileResponse, Response

from app.api.deps import SettingsDep
from app.core.errors import NotFoundError
from app.schemas.jobs import error_responses
from app.schemas.pronosticos import (
    PronosticoAspect,
    PronosticoAspectInfo,
    PronosticoRenderRequest,
    PronosticoSplit,
    PronosticoSplitInfo,
    PronosticoTeam,
    PronosticoTeamsResponse,
)
from app.services.pronosticos.catalog import Team, all_teams, find_team
from app.services.pronosticos.renderer import (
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
    )
    filename = matchup_filename(left, right, body.aspect)
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )
