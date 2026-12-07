"""LoRA adapters seen from the editor (phase 6, ADR 0011).

An adapter is applied only to the model it was trained on (plan §7): its base model picks the
engine (`ProviderRegistry.resolve_for_lora`) and its recorded revision must match the one the
local weights come from (`app.domain.training.TRAINABLE_BASES`).
"""

from pathlib import Path

from app.core.errors import ConflictError, InvalidInputError
from app.db.database import Database
from app.db.repositories import get_lora_adapter, list_lora_adapters
from app.domain.training import LoraAdapter, get_trainable_base
from app.schemas.jobs import GenerationLora
from app.schemas.training import LoraAdapterInfo, LoraSummary
from app.services.inference.base import EditProvider, LoraSpec
from app.services.inference.registry import ProviderRegistry
from app.services.storage.files import FileStore


def list_loras(db: Database, providers: ProviderRegistry) -> list[LoraSummary]:
    """Sync. Newest first."""
    installed = providers.installed_model_ids
    summaries = []
    for adapter, dataset_name in list_lora_adapters(db):
        base = get_trainable_base(adapter.base_model)
        summaries.append(
            LoraSummary(
                **LoraAdapterInfo.from_domain(adapter).model_dump(),
                run_id=adapter.run_id,
                dataset_name=dataset_name,
                base_label=base.label if base else adapter.base_model,
                # Engine ids match the trainable base ids (registry.py, domain/training.py).
                engine_id=adapter.base_model,
                engine_installed=adapter.base_model in installed,
            )
        )
    return summaries


def _adapter_path(files: FileStore, adapter: LoraAdapter) -> Path:
    path = (files.root / adapter.rel_path).resolve()
    if not path.is_relative_to(files.root):  # pragma: no cover - rel_path is ours
        raise ValueError(f"Adapter path outside storage: {adapter.rel_path}")
    return path


def resolve_lora(
    db: Database,
    files: FileStore,
    providers: ProviderRegistry,
    lora: GenerationLora,
    model_preference: str = "auto",
) -> tuple[EditProvider, LoraSpec]:
    """Sync. The engine that may apply this adapter and the adapter to bake into it.

    An explicit engine choice is never swapped (Auto policy): `quality` cannot apply adapters,
    and `fast` only applies those trained on the distilled model FAST runs.
    """
    if model_preference == "quality":
        raise ConflictError("El motor QUALITY no admite adaptadores LoRA.")
    adapter = get_lora_adapter(db, lora.adapter_id)
    if adapter is None:
        raise InvalidInputError("Ese adaptador LoRA no existe.")
    if model_preference == "fast" and adapter.base_model != providers.klein.id:
        raise ConflictError(
            "Este adaptador no se entrenó sobre el modelo de FAST; elige Auto para aplicarlo "
            "con su motor."
        )
    base = get_trainable_base(adapter.base_model)
    if base is None:
        raise ConflictError("Ningún motor puede aplicar adaptadores de esa base.")
    if adapter.base_revision != base.revision:
        raise ConflictError(
            f"El adaptador se entrenó sobre otra revisión de {base.label}; no se aplica a la "
            "instalada."
        )
    provider = providers.resolve_for_lora(adapter.base_model)
    return provider, LoraSpec(path=_adapter_path(files, adapter), scale=lora.scale)
