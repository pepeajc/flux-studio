from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.core.errors import InvalidInputError
from app.db.database import MIGRATIONS, Database
from app.db.repositories import get_asset, get_job, mark_interrupted_jobs, save_job
from app.domain.jobs import Asset, AssetKind, ErrorKind, Job, JobStatus
from app.services.storage.files import FileStore, safe_stem
from app.services.storage.images import (
    THUMBNAIL_MAX_SIDE,
    inspect_image,
    make_thumbnail,
    resize_for_work,
)
from tests.images import image_bytes

LIMITS = {"min_side": 64, "max_side": 4096}


@pytest.fixture
def db(tmp_path: Path) -> Database:
    database = Database(tmp_path / "test.db")
    database.migrate()
    return database


# ---------------------------------------------------------------- images


@pytest.mark.parametrize(
    ("fmt", "mime"),
    [("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp"), ("AVIF", "image/avif")],
)
def test_inspect_accepts_supported_formats(fmt: str, mime: str) -> None:
    info = inspect_image(image_bytes(fmt, (300, 150)), **LIMITS)

    assert (info.mime_type, info.width, info.height) == (mime, 300, 150)


def test_inspect_rejects_other_formats_by_content_not_name() -> None:
    with pytest.raises(InvalidInputError, match="Formato no admitido"):
        inspect_image(image_bytes("GIF"), **LIMITS)


def test_inspect_rejects_bytes_that_are_not_an_image() -> None:
    with pytest.raises(InvalidInputError, match="No se pudo leer"):
        inspect_image(b"definitely not an image", **LIMITS)


def test_inspect_rejects_truncated_images() -> None:
    with pytest.raises(InvalidInputError, match="No se pudo leer"):
        inspect_image(image_bytes("PNG")[:200], **LIMITS)


def test_inspect_enforces_side_limits() -> None:
    with pytest.raises(InvalidInputError, match="lado mayor"):
        inspect_image(image_bytes("PNG", (500, 100)), min_side=64, max_side=400)
    with pytest.raises(InvalidInputError, match="lado menor"):
        inspect_image(image_bytes("PNG", (500, 40)), **LIMITS)


def test_thumbnail_is_small_webp_keeping_aspect() -> None:
    data, width, height = make_thumbnail(image_bytes("PNG", (1600, 800)))

    assert data[8:12] == b"WEBP"
    assert (width, height) == (THUMBNAIL_MAX_SIDE, THUMBNAIL_MAX_SIDE // 2)


def test_working_copy_downscales_keeping_aspect_as_png() -> None:
    data, width, height = resize_for_work(image_bytes("PNG", (1600, 800)), 400)

    assert data[1:4] == b"PNG"
    assert (width, height) == (400, 200)


def test_working_copy_never_upscales() -> None:
    data, width, height = resize_for_work(image_bytes("PNG", (320, 200)), 2000)

    assert data[1:4] == b"PNG"
    assert (width, height) == (320, 200)


def test_working_copy_honors_exif_orientation() -> None:
    image = Image.new("RGB", (400, 200), (10, 20, 30))
    exif = image.getexif()
    exif[274] = 6  # displayed rotated 90° clockwise: the working copy must transpose it
    source = BytesIO()
    image.save(source, format="JPEG", exif=exif)

    _, width, height = resize_for_work(source.getvalue(), 1000)

    assert (width, height) == (200, 400)


# -------------------------------------------------------------- database


def test_migrate_is_idempotent(tmp_path: Path) -> None:
    database = Database(tmp_path / "nested" / "app.db")

    assert database.migrate() == len(MIGRATIONS)
    assert database.migrate() == len(MIGRATIONS)


def test_unfinished_jobs_are_marked_interrupted(db: Database) -> None:
    now = datetime.now(UTC)
    save_job(db, Job(id="running", status=JobStatus.RUNNING, created_at=now))
    save_job(db, Job(id="queued", status=JobStatus.QUEUED, created_at=now))
    save_job(db, Job(id="done", status=JobStatus.COMPLETED, created_at=now))

    assert mark_interrupted_jobs(db) == 2

    running = get_job(db, "running")
    assert running is not None
    assert running.status is JobStatus.FAILED
    assert running.error is not None and running.error.kind is ErrorKind.INTERRUPTED
    assert running.finished_at is not None
    done = get_job(db, "done")
    assert done is not None and done.status is JobStatus.COMPLETED


# ----------------------------------------------------------------- files


def test_save_writes_file_and_records_asset(tmp_path: Path, db: Database) -> None:
    store = FileStore(tmp_path / "storage", db)
    data = image_bytes("PNG")

    asset = store.save(
        data, kind=AssetKind.INPUT, extension="png", width=320, height=200, filename="a.png"
    )

    assert store.resolve(asset).read_bytes() == data
    assert asset.rel_path.startswith("inputs/")
    assert get_asset(db, asset.id) == asset


def test_resolve_refuses_paths_outside_storage(tmp_path: Path, db: Database) -> None:
    store = FileStore(tmp_path / "storage", db)
    evil = Asset(
        id="x",
        kind=AssetKind.INPUT,
        rel_path="../../etc/passwd",
        mime_type="image/png",
        size_bytes=1,
        width=1,
        height=1,
        sha256="",
        filename="x",
        created_at=datetime.now(UTC),
    )

    with pytest.raises(ValueError, match="outside storage"):
        store.resolve(evil)


@pytest.mark.parametrize(
    ("name", "stem"),
    [
        ("foto.jpg", "foto"),
        ("../../secreto.png", "secreto"),
        ("mi foto (1).webp", "mi foto -1"),
        (None, "imagen"),
        ("....png", "imagen"),
    ],
)
def test_safe_stem(name: str | None, stem: str) -> None:
    assert safe_stem(name) == stem
