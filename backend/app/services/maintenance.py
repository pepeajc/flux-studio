"""Storage maintenance (backlog B-04): measure usage and remove garbage.

`storage/` only holds what the app wrote; anything unreferenced is a leftover from a crash
(the delete flows already remove rows and files together, see `services/generations.py`).
No automatic retention: edits are user data, deleted explicitly from the History screen.
All functions here are sync (disk + SQLite), like the storage layer.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import ConflictError
from app.db.database import Database
from app.domain.jobs import TERMINAL_STATUSES, JobKind
from app.services.storage.files import SUBDIRS, FileStore

# Every column of `generations` that can reference an asset.
GENERATION_ASSET_COLUMNS = (
    "input_asset_id",
    "input_thumbnail_id",
    "output_asset_id",
    "output_thumbnail_id",
)

# Dataset images are assets too; a cleanup must not eat what a dataset still references.
DATASET_ITEM_ASSET_COLUMNS = (
    "context_asset_id",
    "context_thumbnail_id",
    "target_asset_id",
    "target_thumbnail_id",
)

# Images of a batch (B-40) and their results.
BATCH_ITEM_ASSET_COLUMNS = GENERATION_ASSET_COLUMNS

# (table, asset-reference columns) pairs that keep an asset alive.
REFERENCE_SOURCES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("generations", GENERATION_ASSET_COLUMNS),
    ("dataset_items", DATASET_ITEM_ASSET_COLUMNS),
    ("batch_items", BATCH_ITEM_ASSET_COLUMNS),
)


@dataclass(frozen=True, slots=True)
class DiskFile:
    rel_path: str
    size: int


@dataclass(frozen=True, slots=True)
class UnreferencedAsset:
    asset_id: str
    rel_path: str
    size: int


@dataclass(frozen=True, slots=True)
class StorageUsage:
    total_bytes: int
    orphan_files: list[DiskFile]
    unreferenced_assets: list[UnreferencedAsset]


def read_storage_usage(db: Database, files: FileStore) -> StorageUsage:
    """Compares the files on disk with the asset rows and the references from generations.

    `total_bytes` counts the whole storage directory (including the SQLite database);
    orphans are only looked for inside the image subdirectories, never next to it.
    """
    total_bytes = 0
    for dirpath, _, filenames in os.walk(files.root):
        for name in filenames:
            total_bytes += (Path(dirpath) / name).stat().st_size

    on_disk: list[DiskFile] = []
    for subdir in set(SUBDIRS.values()):
        directory = files.root / subdir
        for path in directory.rglob("*"):
            if path.is_file():
                on_disk.append(DiskFile(str(path.relative_to(files.root)), path.stat().st_size))

    with db.connect() as c:
        stored = {
            row["rel_path"]: (row["id"], row["size_bytes"])
            for row in c.execute("SELECT id, rel_path, size_bytes FROM assets")
        }
        referenced: set[str] = set()
        for table, columns in REFERENCE_SOURCES:
            for column in columns:
                referenced.update(
                    row[0]
                    for row in c.execute(
                        f"""SELECT {column} FROM {table}
                            WHERE {column} IS NOT NULL
                              AND {column} IN (SELECT id FROM assets)"""
                    )
                )

    orphans = [f for f in on_disk if f.rel_path not in stored]
    unreferenced = [
        UnreferencedAsset(asset_id=asset_id, rel_path=rel_path, size=size)
        for rel_path, (asset_id, size) in stored.items()
        if asset_id not in referenced
    ]
    return StorageUsage(
        total_bytes=total_bytes,
        orphan_files=orphans,
        unreferenced_assets=unreferenced,
    )


def _assert_no_running_jobs(db: Database) -> None:
    terminal = tuple(s.value for s in TERMINAL_STATUSES)
    with db.connect() as c:
        placeholders = ",".join("?" for _ in terminal)
        running: int = c.execute(
            # Edits and batch images write assets; training runs do not.
            f"""SELECT COUNT(*) FROM jobs
                WHERE kind != ? AND status NOT IN ({placeholders})""",
            (JobKind.TRAINING.value, *terminal),
        ).fetchone()[0]
    if running:
        raise ConflictError("Hay ediciones en marcha; cancéralas o espera antes de limpiar.")


def cleanup_storage(db: Database, files: FileStore) -> tuple[int, int, int]:
    """Removes orphan files (no row) and unreferenced assets (row + file).

    Returns (deleted_files, deleted_assets, freed_bytes). Refuses while a job is queued or
    running: the worker writes output assets between storing the file and its row.
    """
    _assert_no_running_jobs(db)
    usage = read_storage_usage(db, files)

    for orphan in usage.orphan_files:
        files.delete_path(orphan.rel_path)
    for asset in usage.unreferenced_assets:
        files.delete_path(asset.rel_path)

    ids = [asset.asset_id for asset in usage.unreferenced_assets]
    if ids:
        placeholders = ",".join("?" for _ in ids)
        with db.connect() as c:
            c.execute(f"DELETE FROM assets WHERE id IN ({placeholders})", ids)

    freed = sum(f.size for f in usage.orphan_files) + sum(a.size for a in usage.unreferenced_assets)
    return len(usage.orphan_files), len(ids), freed
