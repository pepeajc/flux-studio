"""Saved presets (`angle?` + `effect?`) that batches copy when they are created (B-40)."""

import uuid

from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.db.database import Database
from app.db.repositories import (
    delete_preset,
    get_preset,
    insert_preset,
    list_presets,
    preset_name_taken,
    update_preset,
    utc_now,
)
from app.domain.batches import Preset, Treatment
from app.schemas.batches import PresetBody, PresetResponse
from app.services.effects.gradient_map import find_palette


def validate_treatment(treatment: Treatment) -> None:
    """A preset or a rerun needs something to do, and a palette that exists."""
    if treatment.angle is None and treatment.effect is None:
        raise InvalidInputError("Elige un ángulo, un efecto o los dos.")
    palette = treatment.effect.palette if treatment.effect else None
    if palette is not None and find_palette(palette) is None:
        raise NotFoundError(f"No existe ninguna paleta con el identificador «{palette}».")


def _clean_name(db: Database, name: str, except_id: str | None = None) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise InvalidInputError("Ponle un nombre al preset.")
    if preset_name_taken(db, cleaned, except_id):
        raise ConflictError(f"Ya hay un preset que se llama «{cleaned}».")
    return cleaned


def read_presets(db: Database) -> list[PresetResponse]:
    """Sync. By name."""
    return [PresetResponse.from_preset(p) for p in list_presets(db)]


def create_preset(db: Database, body: PresetBody) -> PresetResponse:
    """Sync."""
    treatment = body.to_domain()
    validate_treatment(treatment)
    now = utc_now()
    preset = Preset(
        id=uuid.uuid4().hex,
        name=_clean_name(db, body.name),
        treatment=treatment,
        created_at=now,
        updated_at=now,
    )
    insert_preset(db, preset)
    return PresetResponse.from_preset(preset)


def replace_preset(db: Database, preset_id: str, body: PresetBody) -> PresetResponse:
    """Sync. Batches already created keep their own copy."""
    current = get_preset(db, preset_id)
    if current is None:
        raise NotFoundError("Ese preset no existe.")
    treatment = body.to_domain()
    validate_treatment(treatment)
    preset = Preset(
        id=current.id,
        name=_clean_name(db, body.name, except_id=current.id),
        treatment=treatment,
        created_at=current.created_at,
        updated_at=utc_now(),
    )
    update_preset(db, preset)
    return PresetResponse.from_preset(preset)


def remove_preset(db: Database, preset_id: str) -> None:
    """Sync. Batches keep their copy."""
    if not delete_preset(db, preset_id):
        raise NotFoundError("Ese preset no existe.")
