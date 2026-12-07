"""Binary files on disk under `storage_dir`. Paths are generated here, never taken from clients."""

import hashlib
import uuid
from pathlib import Path

from app.db.database import Database
from app.db.repositories import insert_asset, utc_now
from app.domain.jobs import Asset, AssetKind

SUBDIRS: dict[AssetKind, str] = {
    AssetKind.INPUT: "inputs",
    AssetKind.OUTPUT: "outputs",
    AssetKind.THUMBNAIL: "thumbnails",
}

EXTENSION_MIME: dict[str, str] = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "webp": "image/webp",
    "avif": "image/avif",
}


class FileStore:
    def __init__(self, root: Path, db: Database) -> None:
        self.root = root.resolve()
        self.db = db

    def ensure_dirs(self) -> None:
        for subdir in SUBDIRS.values():
            (self.root / subdir).mkdir(parents=True, exist_ok=True)

    def resolve(self, asset: Asset) -> Path:
        """Absolute path of an asset, refusing anything that escapes the storage root."""
        path = (self.root / asset.rel_path).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError(f"Asset path outside storage: {asset.id}")
        return path

    def delete(self, asset: Asset) -> None:
        """Removes the asset's file. Sync. Missing files are ignored (already gone)."""
        self.delete_path(asset.rel_path)

    def delete_path(self, rel_path: str) -> None:
        """Removes a file by its storage-relative path. Sync. Missing files are ignored."""
        path = (self.root / rel_path).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError(f"Path outside storage: {rel_path}")
        path.unlink(missing_ok=True)

    def save(
        self,
        data: bytes,
        *,
        kind: AssetKind,
        extension: str,
        width: int,
        height: int,
        filename: str,
    ) -> Asset:
        """Writes the bytes under a generated name and records the asset. Sync (disk + SQLite)."""
        asset_id = uuid.uuid4().hex
        rel_path = f"{SUBDIRS[kind]}/{asset_id}.{extension}"
        path = self.root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

        asset = Asset(
            id=asset_id,
            kind=kind,
            rel_path=rel_path,
            mime_type=EXTENSION_MIME[extension],
            size_bytes=len(data),
            width=width,
            height=height,
            sha256=hashlib.sha256(data).hexdigest(),
            filename=filename,
            created_at=utc_now(),
        )
        try:
            insert_asset(self.db, asset)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return asset


def safe_stem(filename: str | None) -> str:
    """Name for downloads, from the client's filename, reduced to harmless characters."""
    stem = Path(filename or "").stem
    cleaned = "".join(ch if ch.isalnum() or ch in "-_ " else "-" for ch in stem).strip(" -_")
    return cleaned[:80] or "imagen"
