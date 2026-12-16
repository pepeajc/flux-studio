import asyncio
import re
import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile, status
from fastapi.responses import Response
from pydantic import TypeAdapter, ValidationError

from app.api.deps import DatabaseDep, SettingsDep
from app.core.config import Settings
from app.core.errors import InvalidInputError, NotFoundError
from app.db.repositories import (
    delete_saved_palette,
    insert_saved_palette,
    list_saved_palettes,
    utc_now,
)
from app.domain.effects import SavedPalette
from app.schemas.effects import (
    MAX_FOCI,
    EffectFocusCandidate,
    EffectFocusSettings,
    EffectFocusSuggestion,
    EffectPalette,
    EffectPalettesResponse,
    EffectStop,
    SavedPaletteCreate,
    SavedPaletteResponse,
)
from app.schemas.jobs import error_responses
from app.services.effects.focus import detect_focus
from app.services.effects.gradient_map import (
    CUSTOM_MIDPOINT,
    DEFAULT_FOCUS_SIZE,
    DEFAULT_FOCUS_STRENGTH,
    DEFAULT_INTENSITY,
    PALETTES,
    Focus,
    Stop,
    apply_gradient_map,
    custom_stops,
    find_palette,
)
from app.services.storage.images import inspect_image

router = APIRouter(prefix="/effects", tags=["effects"])

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


@router.get("/palettes", response_model=EffectPalettesResponse)
def get_palettes() -> EffectPalettesResponse:
    """Ready-made palettes for the gradient-map effect."""
    return EffectPalettesResponse(
        palettes=[
            EffectPalette(
                id=palette.id,
                name=palette.name,
                stops=[EffectStop(position=p, color=c) for p, c in palette.stops],
                intensity=palette.intensity,
            )
            for palette in PALETTES
        ],
        custom_midpoint=CUSTOM_MIDPOINT,
        default_intensity=DEFAULT_INTENSITY,
        default_focus_size=DEFAULT_FOCUS_SIZE,
        default_focus_strength=DEFAULT_FOCUS_STRENGTH,
    )


def _resolve_stops(
    palette: str | None, shadows: str | None, midtones: str | None, highlights: str | None
) -> tuple[Stop, ...]:
    colors = (shadows, midtones, highlights)
    if any(colors):
        if not all(colors):
            raise InvalidInputError("Indica los tres colores: sombras, medios y luces.")
        if not all(color is not None and _HEX.match(color) for color in colors):
            raise InvalidInputError("Los colores deben tener el formato #RRGGBB.")
        assert shadows and midtones and highlights  # narrowed by the checks above
        return custom_stops(shadows, midtones, highlights)
    if palette is None:
        raise InvalidInputError("Elige una paleta o indica los tres colores.")
    found = find_palette(palette)
    if found is None:
        raise NotFoundError(f"No existe ninguna paleta con el identificador «{palette}».")
    return found.stops


_FOCI = TypeAdapter(list[EffectFocusSettings])


def _parse_foci(raw: str | None) -> list[Focus]:
    """The `foci` form field as spotlights; every one needs its position here."""
    if not raw:
        return []
    try:
        parsed = _FOCI.validate_json(raw)
    except ValidationError as error:
        raise InvalidInputError("Los focos indicados no son válidos.") from error
    if len(parsed) > MAX_FOCI:
        raise InvalidInputError(f"Se admiten como mucho {MAX_FOCI} focos.")
    spots: list[Focus] = []
    for spot in parsed:
        if spot.x is None or spot.y is None:
            raise InvalidInputError("Indica las dos coordenadas del foco: horizontal y vertical.")
        spots.append(
            Focus(x=spot.x, y=spot.y, size=spot.size, strength=spot.strength, ratio=spot.ratio)
        )
    return spots


async def _read_image(image: UploadFile, settings: Settings) -> bytes:
    """Upload bytes, checked for size and by content like every other image entry point."""
    data = await image.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes // 1024**2
        raise InvalidInputError(
            f"La imagen pesa más de {limit_mb} MB, el máximo permitido.", status_code=413
        )
    inspect_image(data, min_side=settings.min_image_side, max_side=settings.max_image_side)
    return data


@router.post(
    "/focus",
    response_model=EffectFocusSuggestion,
    responses=error_responses(
        {
            status.HTTP_413_CONTENT_TOO_LARGE: "File too large",
            status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid image",
        }
    ),
)
async def suggest_focus(
    image: Annotated[UploadFile, File(description="PNG, JPEG, WebP or AVIF")],
    settings: SettingsDep,
) -> EffectFocusSuggestion:
    """Default spotlight position: the main character's face, else the centre of the action."""
    data = await _read_image(image, settings)
    point = await asyncio.to_thread(detect_focus, data)
    return EffectFocusSuggestion(
        x=point.x,
        y=point.y,
        source=point.source,
        faces=point.faces,
        candidates=[EffectFocusCandidate(x=c.x, y=c.y, size=c.size) for c in point.candidates],
    )


@router.post(
    "/render",
    response_class=Response,
    responses={
        status.HTTP_200_OK: {"content": {"image/png": {}}, "description": "PNG with the effect"},
        **error_responses(
            {
                status.HTTP_404_NOT_FOUND: "Unknown palette",
                status.HTTP_413_CONTENT_TOO_LARGE: "File too large",
                status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid image, colours or intensity",
            }
        ),
    },
)
async def render_effect(
    image: Annotated[UploadFile, File(description="PNG, JPEG, WebP or AVIF")],
    settings: SettingsDep,
    palette: Annotated[str | None, Form(description="Id from GET /effects/palettes")] = None,
    shadows: Annotated[str | None, Form(description="#RRGGBB, with the other two")] = None,
    midtones: Annotated[str | None, Form()] = None,
    highlights: Annotated[str | None, Form()] = None,
    intensity: Annotated[float, Form(ge=0, le=1)] = DEFAULT_INTENSITY,
    foci: Annotated[
        str | None,
        Form(
            description=(
                "JSON list (up to 5) of spotlights: {x, y, size, strength, ratio}. `x` and `y` "
                "(0..1 of the photo) are required here; `ratio` is the glow's width over height."
            )
        ),
    ] = None,
) -> Response:
    """Applies the gradient map, and optionally spotlights, to a photo. Nothing is stored."""
    stops = _resolve_stops(palette, shadows, midtones, highlights)
    spots = _parse_foci(foci)
    data = await _read_image(image, settings)
    png = await asyncio.to_thread(apply_gradient_map, data, stops, intensity, spots)
    return Response(
        content=png,
        media_type="image/png",
        headers={"Content-Disposition": 'inline; filename="efecto.png"'},
    )


@router.get("/saved-palettes", response_model=list[SavedPaletteResponse])
def get_saved_palettes(db: DatabaseDep) -> list[SavedPaletteResponse]:
    """The user's own palettes (three colours and an intensity), oldest first."""
    return [SavedPaletteResponse.from_domain(p) for p in list_saved_palettes(db)]


@router.post(
    "/saved-palettes",
    status_code=status.HTTP_201_CREATED,
    response_model=SavedPaletteResponse,
    responses=error_responses({status.HTTP_422_UNPROCESSABLE_CONTENT: "Invalid name or colours"}),
)
def create_saved_palette(body: SavedPaletteCreate, db: DatabaseDep) -> SavedPaletteResponse:
    """Saves three colours under a name so they can be reused in Efectos and in the editor."""
    name = body.name.strip()
    if not name:
        raise InvalidInputError("Ponle un nombre a la paleta.")
    palette = SavedPalette(
        id=uuid.uuid4().hex,
        name=name,
        shadows=body.colors.shadows.lower(),
        midtones=body.colors.midtones.lower(),
        highlights=body.colors.highlights.lower(),
        intensity=body.intensity,
        created_at=utc_now(),
    )
    insert_saved_palette(db, palette)
    return SavedPaletteResponse.from_domain(palette)


@router.delete(
    "/saved-palettes/{palette_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=error_responses({status.HTTP_404_NOT_FOUND: "Unknown palette"}),
)
def remove_saved_palette(palette_id: str, db: DatabaseDep) -> Response:
    if not delete_saved_palette(db, palette_id):
        raise NotFoundError("Esa paleta guardada no existe.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
