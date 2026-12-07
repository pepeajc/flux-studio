"""Contracts for storage maintenance (backlog B-04)."""

from pydantic import BaseModel


class StorageUsage(BaseModel):
    """Disk usage of the storage directory and its unreferenced content.

    Orphan files are on disk but have no row in `assets`; unreferenced assets have a row
    that nothing points to (no generation and no dataset item, e.g. a crash between saving
    the file and its rows).
    """

    total_bytes: int
    orphan_files: int
    orphan_bytes: int
    unreferenced_assets: int
    unreferenced_bytes: int


class CleanupResult(BaseModel):
    """What a storage cleanup removed (files without a row, rows without a generation)."""

    deleted_files: int
    deleted_assets: int
    freed_bytes: int
