"""B-04: storage maintenance — usage, orphan cleanup, and the running-jobs guard."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.errors import ConflictError
from app.db.database import Database
from app.db.repositories import get_asset, insert_generation, save_job, utc_now
from app.domain.jobs import AssetKind, Generation, GenerationParameters, Job, JobStatus
from app.services.maintenance import cleanup_storage, read_storage_usage
from app.services.storage.files import FileStore
from tests.images import image_bytes


@pytest.fixture
def db(tmp_path: Path) -> Database:
    # Same layout as the app: the database lives inside the storage directory.
    database = Database(tmp_path / "storage" / "flux_studio.db")
    database.migrate()
    return database


@pytest.fixture
def files(tmp_path: Path, db: Database) -> FileStore:
    store = FileStore(tmp_path / "storage", db)
    store.ensure_dirs()
    return store


def referenced_generation(
    db: Database, files: FileStore, job_status: JobStatus = JobStatus.COMPLETED
) -> None:
    """One generation whose input and thumbnail are referenced (job finished by default)."""
    original = files.save(
        image_bytes(),
        kind=AssetKind.INPUT,
        extension="png",
        width=64,
        height=64,
        filename="original.png",
    )
    thumb = files.save(
        image_bytes(),
        kind=AssetKind.THUMBNAIL,
        extension="webp",
        width=32,
        height=32,
        filename="original-miniatura.webp",
    )
    save_job(db, Job(id="job-1", status=job_status, created_at=datetime.now(UTC)))
    insert_generation(
        db,
        Generation(
            id="gen-1",
            job_id="job-1",
            input_asset_id=original.id,
            input_thumbnail_id=thumb.id,
            prompt="prueba",
            model_preference="auto",
            parameters=GenerationParameters(seed=1, steps=4, guidance=1.0),
            created_at=utc_now(),
        ),
    )


def orphan_file(files: FileStore, name: str) -> Path:
    path = files.root / "outputs" / name
    path.write_bytes(b"leftover" * 10)
    return path


def unreferenced_asset(files: FileStore) -> str:
    return files.save(
        image_bytes(),
        kind=AssetKind.OUTPUT,
        extension="png",
        width=64,
        height=64,
        filename="huerfano.png",
    ).id


# ---------------------------------------------------------------- usage


def test_usage_of_empty_storage(db: Database, files: FileStore) -> None:
    usage = read_storage_usage(db, files)

    assert usage.total_bytes > 0  # the database file itself
    assert usage.orphan_files == []
    assert usage.unreferenced_assets == []


def test_usage_counts_referenced_content_without_orphans(db: Database, files: FileStore) -> None:
    referenced_generation(db, files)

    usage = read_storage_usage(db, files)

    assert usage.orphan_files == []
    assert usage.unreferenced_assets == []


def test_usage_spots_orphan_files_and_unreferenced_assets(db: Database, files: FileStore) -> None:
    referenced_generation(db, files)
    stray = orphan_file(files, "huerfano.png")
    orphan_asset_id = unreferenced_asset(files)

    usage = read_storage_usage(db, files)

    assert [f.rel_path for f in usage.orphan_files] == [str(stray.relative_to(files.root))]
    assert [(a.asset_id, a.rel_path) for a in usage.unreferenced_assets] == [
        (orphan_asset_id, f"outputs/{orphan_asset_id}.png")
    ]


# ---------------------------------------------------------------- cleanup


def test_cleanup_removes_only_orphans(db: Database, files: FileStore) -> None:
    referenced_generation(db, files)
    stray = orphan_file(files, "huerfano.png")
    orphan_asset_id = unreferenced_asset(files)
    files_before = {p for p in files.root.rglob("*") if p.is_file()}
    expected_after = files_before - {stray, files.root / "outputs" / f"{orphan_asset_id}.png"}

    deleted_files, deleted_assets, freed = cleanup_storage(db, files)

    assert (deleted_files, deleted_assets) == (1, 1)
    assert freed > 0
    assert not stray.exists()
    assert not (files.root / "outputs" / f"{orphan_asset_id}.png").exists()
    assert get_asset(db, orphan_asset_id) is None
    assert {p for p in files.root.rglob("*") if p.is_file()} == expected_after
    usage = read_storage_usage(db, files)
    assert usage.orphan_files == [] and usage.unreferenced_assets == []


def test_cleanup_refuses_while_a_job_is_running(db: Database, files: FileStore) -> None:
    referenced_generation(db, files, job_status=JobStatus.RUNNING)

    with pytest.raises(ConflictError):
        cleanup_storage(db, files)


# ---------------------------------------------------------------- API


def test_maintenance_endpoints(client: TestClient) -> None:
    assert client.post("/api/v1/maintenance/cleanup").json() == {
        "deleted_files": 0,
        "deleted_assets": 0,
        "freed_bytes": 0,
    }
    usage = client.get("/api/v1/maintenance/storage").json()
    assert set(usage) == {
        "total_bytes",
        "orphan_files",
        "orphan_bytes",
        "unreferenced_assets",
        "unreferenced_bytes",
    }
