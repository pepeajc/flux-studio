"""Dataset manager for LoRA training (phase 6): create, fill and export to mflux layout.

All functions are sync (SQLite + Pillow + disk) and run in FastAPI's threadpool or via
`asyncio.to_thread`. The images are stored through `FileStore` as regular assets; the
mflux export (`storage/dataset_exports/{id}/`) is derived data, rebuilt from scratch on
every export and removed with the dataset. Like `services/generations.py`, the functions
return schemas (the OpenAPI contracts), built from the domain.
"""

import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from app.core.config import Settings
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.db.database import Database
from app.db.repositories import (
    bump_dataset_updated_at,
    dataset_has_training_runs,
    dataset_item_asset_ids,
    delete_assets,
    delete_dataset_item,
    get_assets,
    get_dataset,
    get_dataset_item,
    insert_dataset,
    insert_dataset_item,
    list_dataset_items,
    list_datasets,
    max_dataset_position,
    utc_now,
)
from app.db.repositories import (
    delete_dataset as delete_dataset_row,
)
from app.domain.datasets import Dataset, DatasetItem, DatasetMode
from app.domain.jobs import Asset, AssetKind
from app.schemas.datasets import (
    MAX_CAPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_NOTES_LENGTH,
    DatasetItemResponse,
    DatasetItemsPage,
    DatasetPage,
    DatasetResponse,
    ExportResult,
)
from app.services.storage.files import FileStore, safe_stem
from app.services.storage.images import inspect_image, make_thumbnail

# Derived export layout, under the storage root but outside the asset subdirectories
# (so the maintenance orphan scan never sees it).
EXPORT_SUBDIR = "dataset_exports"


@dataclass(frozen=True, slots=True)
class ImageUpload:
    data: bytes
    filename: str | None


def _validate_text(label: str, value: str | None, max_length: int) -> str | None:
    cleaned = value.strip() if value else ""
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise InvalidInputError(f"{label} no puede pasar de {max_length} caracteres.")
    return cleaned


def _validate_caption(caption: str | None) -> str:
    cleaned = _validate_text("El caption", caption, MAX_CAPTION_LENGTH)
    if cleaned is None:
        raise InvalidInputError("Escribe el caption de la imagen.")
    return cleaned


def _check_size(data: bytes, settings: Settings) -> None:
    if len(data) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes // 1024**2
        raise InvalidInputError(f"La imagen supera el máximo de {limit_mb} MB.", status_code=413)


def _store_image(
    files: FileStore, data: bytes, filename: str | None, settings: Settings
) -> tuple[Asset, Asset]:
    """Validates and stores an image plus its thumbnail. Sync (Pillow, disk, SQLite)."""
    info = inspect_image(data, min_side=settings.min_image_side, max_side=settings.max_image_side)
    stem = safe_stem(filename)
    original = files.save(
        data,
        kind=AssetKind.INPUT,
        extension=info.extension,
        width=info.width,
        height=info.height,
        filename=f"{stem}.{info.extension}",
    )
    thumb_bytes, tw, th = make_thumbnail(data)
    thumb = files.save(
        thumb_bytes,
        kind=AssetKind.THUMBNAIL,
        extension="webp",
        width=tw,
        height=th,
        filename=f"{stem}-miniatura.webp",
    )
    return original, thumb


def _discard_assets(db: Database, files: FileStore, assets: list[Asset]) -> None:
    """Best-effort rollback when an item cannot be saved (avoids maintenance garbage)."""
    for asset in assets:
        files.delete(asset)
    delete_assets(db, [asset.id for asset in assets])


def _item_response(item: DatasetItem, assets: dict[str, Asset]) -> DatasetItemResponse:
    def asset(asset_id: str | None) -> Asset | None:
        return assets.get(asset_id) if asset_id else None

    context = asset(item.context_asset_id)
    context_thumbnail = asset(item.context_thumbnail_id)
    target = asset(item.target_asset_id)
    target_thumbnail = asset(item.target_thumbnail_id)
    if target is None or target_thumbnail is None:
        raise ValueError(f"Dataset item {item.id} is missing its target assets")
    return DatasetItemResponse.from_domain(
        item,
        context=context,
        context_thumbnail=context_thumbnail,
        target=target,
        target_thumbnail=target_thumbnail,
    )


# ------------------------------------------------------------------- datasets


def create_dataset(
    db: Database, *, name: str, mode: DatasetMode, notes: str | None
) -> DatasetResponse:
    clean_name = _validate_text("El nombre", name, MAX_NAME_LENGTH)
    if clean_name is None:
        raise InvalidInputError("Ponle un nombre al dataset.")
    clean_notes = _validate_text("Las notas", notes, MAX_NOTES_LENGTH)
    dataset = Dataset(
        id=uuid.uuid4().hex,
        name=clean_name,
        mode=mode,
        notes=clean_notes,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    insert_dataset(db, dataset)
    return DatasetResponse.from_domain(dataset)


def read_dataset(db: Database, dataset_id: str) -> DatasetResponse:
    dataset = get_dataset(db, dataset_id)
    if dataset is None:
        raise NotFoundError("Ese dataset no existe.")
    return DatasetResponse.from_domain(dataset)


def read_datasets(db: Database, limit: int, offset: int) -> DatasetPage:
    """Sync. Newest first."""
    page = list_datasets(db, limit=limit, offset=offset)
    return DatasetPage(
        items=[DatasetResponse.from_domain(d) for d in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


def delete_dataset(db: Database, files: FileStore, dataset_id: str) -> int:
    """Deletes the dataset with its items, asset files and derived export. Sync.

    409 while a training run references it: the run may still be reading the files.
    """
    dataset = read_dataset(db, dataset_id)
    if dataset_has_training_runs(db, dataset_id):
        raise ConflictError("Hay entrenamientos que usan este dataset; bórralos primero.")
    asset_ids = dataset_item_asset_ids(db, dataset_id)
    assets = list(get_assets(db, asset_ids).values())
    with db.connect() as c:
        c.execute("DELETE FROM dataset_items WHERE dataset_id = ?", (dataset_id,))
    delete_dataset_row(db, dataset.id)
    delete_assets(db, asset_ids)
    for asset in assets:
        files.delete(asset)
    shutil.rmtree(_export_root(files, dataset.id), ignore_errors=True)
    return 1


# ---------------------------------------------------------------------- items


def add_item(
    db: Database,
    files: FileStore,
    settings: Settings,
    dataset_id: str,
    *,
    target: ImageUpload,
    context: ImageUpload | None,
    caption: str | None,
) -> DatasetItemResponse:
    """Stores one image (plus its context image in edit mode) as a dataset item. Sync."""
    dataset = get_dataset(db, dataset_id)
    if dataset is None:
        raise NotFoundError("Ese dataset no existe.")
    clean_caption = _validate_caption(caption)
    if dataset.mode is DatasetMode.EDIT and context is None:
        raise InvalidInputError("Un dataset de edición necesita la imagen de contexto (antes).")
    if dataset.mode is DatasetMode.TXT2IMG and context is not None:
        raise InvalidInputError("Un dataset txt2img no lleva imagen de contexto.")
    _check_size(target.data, settings)
    if context is not None:
        _check_size(context.data, settings)

    created: list[Asset] = []
    try:
        target_asset, target_thumb = _store_image(files, target.data, target.filename, settings)
        created += [target_asset, target_thumb]
        context_asset: Asset | None = None
        context_thumb: Asset | None = None
        if context is not None:
            context_asset, context_thumb = _store_image(
                files, context.data, context.filename, settings
            )
            created += [context_asset, context_thumb]
        item = DatasetItem(
            id=uuid.uuid4().hex,
            dataset_id=dataset.id,
            position=max_dataset_position(db, dataset.id) + 1,
            caption=clean_caption,
            context_asset_id=context_asset.id if context_asset else None,
            context_thumbnail_id=context_thumb.id if context_thumb else None,
            target_asset_id=target_asset.id,
            target_thumbnail_id=target_thumb.id,
            created_at=utc_now(),
        )
        insert_dataset_item(db, item)
    except Exception:
        _discard_assets(db, files, created)
        raise
    bump_dataset_updated_at(db, dataset.id)
    ids = [
        i
        for i in (
            item.context_asset_id,
            item.context_thumbnail_id,
            item.target_asset_id,
            item.target_thumbnail_id,
        )
        if i
    ]
    return _item_response(item, get_assets(db, ids))


def read_dataset_items(db: Database, dataset_id: str, limit: int, offset: int) -> DatasetItemsPage:
    """Sync. Position order."""
    read_dataset(db, dataset_id)  # 404 for unknown datasets
    page = list_dataset_items(db, dataset_id, limit=limit, offset=offset)
    assets = get_assets(
        db,
        [
            asset_id
            for item in page.items
            for asset_id in (
                item.context_asset_id,
                item.context_thumbnail_id,
                item.target_asset_id,
                item.target_thumbnail_id,
            )
            if asset_id
        ],
    )
    return DatasetItemsPage(
        items=[_item_response(item, assets) for item in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


def delete_item(db: Database, files: FileStore, dataset_id: str, item_id: str) -> int:
    """Deletes one item with its asset files. Sync."""
    read_dataset(db, dataset_id)  # 404 for unknown datasets
    item = get_dataset_item(db, dataset_id, item_id)
    if item is None:
        raise NotFoundError("Ese elemento no existe en el dataset.")
    asset_ids = [
        i
        for i in (
            item.context_asset_id,
            item.context_thumbnail_id,
            item.target_asset_id,
            item.target_thumbnail_id,
        )
        if i
    ]
    assets = list(get_assets(db, asset_ids).values())
    delete_dataset_item(db, item.id)
    delete_assets(db, asset_ids)
    for asset in assets:
        files.delete(asset)
    bump_dataset_updated_at(db, dataset_id)
    return 1


# --------------------------------------------------------------------- export


def _export_root(files: FileStore, dataset_id: str) -> Path:
    path = (files.root / EXPORT_SUBDIR / dataset_id).resolve()
    if not path.is_relative_to(files.root):
        raise ValueError(f"Export path outside storage: {dataset_id}")
    return path


def _asset_extension(asset: Asset) -> str:
    return asset.rel_path.rsplit(".", 1)[-1]


def _export_image(files: FileStore, asset: Asset, destination: Path) -> None:
    """Copies the image as-is, or converts it to PNG when mflux may not read the format."""
    source = files.resolve(asset)
    if _asset_extension(asset) in {"png", "jpg"}:
        shutil.copyfile(source, destination)
        return
    with Image.open(source) as image:
        image.convert("RGB").save(destination, format="PNG")


def export_dataset(db: Database, files: FileStore, dataset_id: str) -> ExportResult:
    """Materializes the mflux layout under `storage/dataset_exports/{id}/`. Sync.

    txt2img pairs (`NN.txt` + `NN.png|jpg`) and edit triplets (`NN_in.txt` + `NN_in.png`
    + `NN_out.png`). Rebuilt from scratch so it always reflects the dataset.
    """
    dataset = get_dataset(db, dataset_id)
    if dataset is None:
        raise NotFoundError("Ese dataset no existe.")
    items = list_dataset_items(db, dataset_id, limit=None, offset=0).items

    export_root = _export_root(files, dataset_id)
    shutil.rmtree(export_root, ignore_errors=True)
    if not items:
        # Nothing to write; the derived export is removed so nothing stale remains.
        raise InvalidInputError("El dataset está vacío; añade imágenes antes de exportar.")

    assets = get_assets(
        db,
        [
            asset_id
            for item in items
            for asset_id in (item.context_asset_id, item.target_asset_id)
            if asset_id
        ],
    )

    export_root.mkdir(parents=True)

    for item in items:
        prefix = f"{item.position:03d}"
        target = assets[item.target_asset_id]
        if dataset.mode is DatasetMode.EDIT:
            context_id = item.context_asset_id
            if context_id is None:
                raise ValueError(f"Edit item {item.id} is missing its context asset")
            context = assets[context_id]
            _export_image(files, context, export_root / f"{prefix}_in.{_asset_extension(context)}")
            _export_image(files, target, export_root / f"{prefix}_out.{_asset_extension(target)}")
            (export_root / f"{prefix}_in.txt").write_text(item.caption, encoding="utf-8")
        else:
            _export_image(files, target, export_root / f"{prefix}.{_asset_extension(target)}")
            (export_root / f"{prefix}.txt").write_text(item.caption, encoding="utf-8")
    return ExportResult(dataset_id=dataset.id, mode=dataset.mode, items=len(items))
