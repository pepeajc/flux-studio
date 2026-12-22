"""Persistence for assets, jobs and generations. Plain functions over a Database; all sync.

Call them from sync endpoints (FastAPI threadpool) or through `asyncio.to_thread` from async
code, never directly on the event loop.
"""

import json
import sqlite3
import unicodedata
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from app.db.database import Database
from app.domain.batches import Batch, BatchItem, Preset, PresetSnapshot, Treatment
from app.domain.datasets import Dataset, DatasetItem, DatasetMode
from app.domain.effects import SavedPalette
from app.domain.jobs import (
    Asset,
    AssetKind,
    EffectFocus,
    ErrorKind,
    Generation,
    GenerationEffect,
    GenerationParameters,
    Job,
    JobError,
    JobKind,
    JobStatus,
)
from app.domain.training import LoraAdapter, TrainingRun

INTERRUPTED_MESSAGE = "La aplicación se cerró antes de terminar esta edición."


def utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


# ---------------------------------------------------------------- assets


def insert_asset(db: Database, asset: Asset) -> None:
    with db.connect() as c:
        c.execute(
            """INSERT INTO assets (id, kind, rel_path, mime_type, size_bytes, width, height,
                                   sha256, filename, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                asset.id,
                asset.kind.value,
                asset.rel_path,
                asset.mime_type,
                asset.size_bytes,
                asset.width,
                asset.height,
                asset.sha256,
                asset.filename,
                _iso(asset.created_at),
            ),
        )


def _asset(row: sqlite3.Row) -> Asset:
    return Asset(
        id=row["id"],
        kind=AssetKind(row["kind"]),
        rel_path=row["rel_path"],
        mime_type=row["mime_type"],
        size_bytes=row["size_bytes"],
        width=row["width"],
        height=row["height"],
        sha256=row["sha256"],
        filename=row["filename"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def get_asset(db: Database, asset_id: str) -> Asset | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
    return _asset(row) if row else None


def get_assets(db: Database, asset_ids: list[str]) -> dict[str, Asset]:
    if not asset_ids:
        return {}
    placeholders = ",".join("?" for _ in asset_ids)
    with db.connect() as c:
        rows = c.execute(f"SELECT * FROM assets WHERE id IN ({placeholders})", asset_ids).fetchall()
    return {row["id"]: _asset(row) for row in rows}


# ------------------------------------------------------------------ jobs


def _job(row: sqlite3.Row) -> Job:
    error = (
        JobError(ErrorKind(row["error_kind"]), row["error_message"]) if row["error_kind"] else None
    )
    return Job(
        id=row["id"],
        status=JobStatus(row["status"]),
        kind=JobKind(row["kind"]),
        step=row["step"],
        total_steps=row["total_steps"],
        error=error,
        created_at=datetime.fromisoformat(row["created_at"]),
        started_at=_dt(row["started_at"]),
        finished_at=_dt(row["finished_at"]),
    )


def save_job(db: Database, job: Job) -> None:
    """Inserts or updates the full job row."""
    with db.connect() as c:
        c.execute(
            """INSERT INTO jobs (id, kind, status, step, total_steps, error_kind, error_message,
                                 created_at, started_at, finished_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (id) DO UPDATE SET
                 kind = excluded.kind, status = excluded.status, step = excluded.step,
                 total_steps = excluded.total_steps, error_kind = excluded.error_kind,
                 error_message = excluded.error_message, started_at = excluded.started_at,
                 finished_at = excluded.finished_at""",
            (
                job.id,
                job.kind.value,
                job.status.value,
                job.step,
                job.total_steps,
                job.error.kind.value if job.error else None,
                job.error.message if job.error else None,
                _iso(job.created_at),
                _iso(job.started_at),
                _iso(job.finished_at),
            ),
        )


def get_job(db: Database, job_id: str) -> Job | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return _job(row) if row else None


def get_jobs(db: Database, job_ids: list[str]) -> dict[str, Job]:
    if not job_ids:
        return {}
    placeholders = ",".join("?" for _ in job_ids)
    with db.connect() as c:
        rows = c.execute(f"SELECT * FROM jobs WHERE id IN ({placeholders})", job_ids).fetchall()
    return {row["id"]: _job(row) for row in rows}


def mark_interrupted_jobs(db: Database) -> int:
    """Restart policy (ADR 0006): unfinished jobs fail as `interrupted`; nothing re-runs."""
    terminal = tuple(s.value for s in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED))
    with db.connect() as c:
        cursor = c.execute(
            f"""UPDATE jobs SET status = ?, error_kind = ?, error_message = ?, finished_at = ?
                WHERE status NOT IN ({",".join("?" for _ in terminal)})""",
            (
                JobStatus.FAILED.value,
                ErrorKind.INTERRUPTED.value,
                INTERRUPTED_MESSAGE,
                _iso(utc_now()),
                *terminal,
            ),
        )
        return cursor.rowcount


# ----------------------------------------------------------- generations


def _effect_to_json(effect: GenerationEffect | None) -> str | None:
    return json.dumps(asdict(effect)) if effect else None


def _effect_from_json(raw: str | None) -> GenerationEffect | None:
    if not raw:
        return None
    data = json.loads(raw)
    # Rows written before several spotlights existed hold a single `focus`.
    legacy = data.get("focus")
    foci = data.get("foci") or ([legacy] if legacy else [])
    colors = data.get("colors")
    return GenerationEffect(
        intensity=data["intensity"],
        palette=data.get("palette"),
        colors=(colors[0], colors[1], colors[2]) if colors else None,
        foci=tuple(EffectFocus(**focus) for focus in foci),
        protect_subject=data.get("protect_subject", 0.0),
    )


def insert_generation(db: Database, generation: Generation) -> None:
    p = generation.parameters
    with db.connect() as c:
        c.execute(
            """INSERT INTO generations (id, job_id, input_asset_id, input_thumbnail_id, prompt,
                                        model_preference, parameters_json, created_at,
                                        lora_adapter_id, lora_scale, angle, effect_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                generation.id,
                generation.job_id,
                generation.input_asset_id,
                generation.input_thumbnail_id,
                generation.prompt,
                generation.model_preference,
                json.dumps({"seed": p.seed, "steps": p.steps, "guidance": p.guidance}),
                _iso(generation.created_at),
                generation.lora_adapter_id,
                generation.lora_scale,
                generation.angle,
                _effect_to_json(generation.effect),
            ),
        )


def save_generation_outcome(db: Database, generation: Generation) -> None:
    """Stores the fields the worker fills in: engine (at start), output and timings (at end)."""
    with db.connect() as c:
        c.execute(
            """UPDATE generations SET output_asset_id = ?, output_thumbnail_id = ?,
                 engine_id = ?, engine_name = ?, simulated = ?, seed_used = ?, duration_ms = ?
               WHERE id = ?""",
            (
                generation.output_asset_id,
                generation.output_thumbnail_id,
                generation.engine_id,
                generation.engine_name,
                int(generation.simulated),
                generation.seed_used,
                generation.duration_ms,
                generation.id,
            ),
        )


def _generation(row: sqlite3.Row) -> Generation:
    params = json.loads(row["parameters_json"])
    return Generation(
        id=row["id"],
        job_id=row["job_id"],
        input_asset_id=row["input_asset_id"],
        input_thumbnail_id=row["input_thumbnail_id"],
        output_asset_id=row["output_asset_id"],
        output_thumbnail_id=row["output_thumbnail_id"],
        prompt=row["prompt"],
        model_preference=row["model_preference"],
        parameters=GenerationParameters(
            seed=params["seed"], steps=params["steps"], guidance=params["guidance"]
        ),
        engine_id=row["engine_id"],
        engine_name=row["engine_name"],
        simulated=bool(row["simulated"]),
        seed_used=row["seed_used"],
        duration_ms=row["duration_ms"],
        created_at=datetime.fromisoformat(row["created_at"]),
        lora_adapter_id=row["lora_adapter_id"],
        lora_scale=row["lora_scale"],
        angle=row["angle"],
        effect=_effect_from_json(row["effect_json"]),
    )


def get_generation(db: Database, generation_id: str) -> Generation | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM generations WHERE id = ?", (generation_id,)).fetchone()
    return _generation(row) if row else None


def get_generation_by_job(db: Database, job_id: str) -> Generation | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM generations WHERE job_id = ?", (job_id,)).fetchone()
    return _generation(row) if row else None


@dataclass(frozen=True, slots=True)
class GenerationPage:
    items: list[tuple[Generation, Job]]
    total: int


def list_generations(db: Database, limit: int, offset: int) -> GenerationPage:
    """Newest first, each with its job."""
    with db.connect() as c:
        total: int = c.execute("SELECT COUNT(*) FROM generations").fetchone()[0]
        rows = c.execute(
            """SELECT g.*, j.id AS j_id, j.kind AS j_kind, j.status, j.step,
                      j.total_steps, j.error_kind, j.error_message,
                      j.created_at AS j_created_at, j.started_at, j.finished_at
               FROM generations g JOIN jobs j ON j.id = g.job_id
               ORDER BY g.created_at DESC, g.id DESC
               LIMIT ? OFFSET ?""",
            (limit, offset),
        ).fetchall()
    items = []
    for row in rows:
        job = Job(
            id=row["j_id"],
            status=JobStatus(row["status"]),
            kind=JobKind(row["j_kind"]),
            step=row["step"],
            total_steps=row["total_steps"],
            error=JobError(ErrorKind(row["error_kind"]), row["error_message"])
            if row["error_kind"]
            else None,
            created_at=datetime.fromisoformat(row["j_created_at"]),
            started_at=_dt(row["started_at"]),
            finished_at=_dt(row["finished_at"]),
        )
        items.append((_generation(row), job))
    return GenerationPage(items=items, total=total)


# -------------------------------------------------------------- datasets


def insert_dataset(db: Database, dataset: Dataset) -> None:
    with db.connect() as c:
        c.execute(
            """INSERT INTO datasets (id, name, mode, notes, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                dataset.id,
                dataset.name,
                dataset.mode.value,
                dataset.notes,
                _iso(dataset.created_at),
                _iso(dataset.updated_at),
            ),
        )


_DATASET_SELECT = """SELECT d.*,
                            (SELECT COUNT(*) FROM dataset_items i WHERE i.dataset_id = d.id)
                                AS item_count
                     FROM datasets d"""


def _dataset(row: sqlite3.Row) -> Dataset:
    return Dataset(
        id=row["id"],
        name=row["name"],
        mode=DatasetMode(row["mode"]),
        notes=row["notes"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        item_count=row["item_count"],
    )


def get_dataset(db: Database, dataset_id: str) -> Dataset | None:
    with db.connect() as c:
        row = c.execute(f"{_DATASET_SELECT} WHERE d.id = ?", (dataset_id,)).fetchone()
    return _dataset(row) if row else None


@dataclass(frozen=True, slots=True)
class DatasetPage:
    items: list[Dataset]
    total: int


def list_datasets(db: Database, limit: int, offset: int) -> DatasetPage:
    """Newest first."""
    with db.connect() as c:
        total: int = c.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
        rows = c.execute(
            f"{_DATASET_SELECT} ORDER BY d.created_at DESC, d.id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return DatasetPage(items=[_dataset(row) for row in rows], total=total)


def bump_dataset_updated_at(db: Database, dataset_id: str) -> None:
    with db.connect() as c:
        c.execute("UPDATE datasets SET updated_at = ? WHERE id = ?", (_iso(utc_now()), dataset_id))


def insert_dataset_item(db: Database, item: DatasetItem) -> None:
    with db.connect() as c:
        c.execute(
            """INSERT INTO dataset_items (id, dataset_id, position, context_asset_id,
                                          context_thumbnail_id, target_asset_id,
                                          target_thumbnail_id, caption, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                item.id,
                item.dataset_id,
                item.position,
                item.context_asset_id,
                item.context_thumbnail_id,
                item.target_asset_id,
                item.target_thumbnail_id,
                item.caption,
                _iso(item.created_at),
            ),
        )


def _dataset_item(row: sqlite3.Row) -> DatasetItem:
    return DatasetItem(
        id=row["id"],
        dataset_id=row["dataset_id"],
        position=row["position"],
        caption=row["caption"],
        context_asset_id=row["context_asset_id"],
        context_thumbnail_id=row["context_thumbnail_id"],
        target_asset_id=row["target_asset_id"],
        target_thumbnail_id=row["target_thumbnail_id"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def get_dataset_item(db: Database, dataset_id: str, item_id: str) -> DatasetItem | None:
    with db.connect() as c:
        row = c.execute(
            "SELECT * FROM dataset_items WHERE dataset_id = ? AND id = ?", (dataset_id, item_id)
        ).fetchone()
    return _dataset_item(row) if row else None


def max_dataset_position(db: Database, dataset_id: str) -> int:
    with db.connect() as c:
        value: int | None = c.execute(
            "SELECT MAX(position) FROM dataset_items WHERE dataset_id = ?", (dataset_id,)
        ).fetchone()[0]
    return value or 0


@dataclass(frozen=True, slots=True)
class DatasetItemPage:
    items: list[DatasetItem]
    total: int


def list_dataset_items(
    db: Database, dataset_id: str, limit: int | None, offset: int
) -> DatasetItemPage:
    """Position order. `limit=None` returns everything (the export needs all of them)."""
    sql = "SELECT * FROM dataset_items WHERE dataset_id = ? ORDER BY position"
    params: list[object] = [dataset_id]
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        params += [limit, offset]
    with db.connect() as c:
        total: int = c.execute(
            "SELECT COUNT(*) FROM dataset_items WHERE dataset_id = ?", (dataset_id,)
        ).fetchone()[0]
        rows = c.execute(sql, params).fetchall()
    return DatasetItemPage(items=[_dataset_item(row) for row in rows], total=total)


def delete_dataset_item(db: Database, item_id: str) -> None:
    with db.connect() as c:
        c.execute("DELETE FROM dataset_items WHERE id = ?", (item_id,))


def dataset_item_asset_ids(db: Database, dataset_id: str) -> list[str]:
    """Every asset referenced by the dataset's items, in a stable order."""
    with db.connect() as c:
        rows = c.execute(
            """SELECT context_asset_id, context_thumbnail_id, target_asset_id,
                      target_thumbnail_id
               FROM dataset_items WHERE dataset_id = ?""",
            (dataset_id,),
        ).fetchall()
    ids = [
        asset_id
        for row in rows
        for asset_id in row
        if asset_id  # context columns are NULL in txt2img datasets
    ]
    return list(dict.fromkeys(ids))


def delete_dataset(db: Database, dataset_id: str) -> None:
    """Deletes the dataset row; its items and assets are deleted by the caller first."""
    with db.connect() as c:
        c.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))


def delete_assets(db: Database, asset_ids: list[str]) -> None:
    if not asset_ids:
        return
    placeholders = ",".join("?" for _ in asset_ids)
    with db.connect() as c:
        c.execute(f"DELETE FROM assets WHERE id IN ({placeholders})", asset_ids)


def dataset_has_training_runs(db: Database, dataset_id: str) -> bool:
    with db.connect() as c:
        count: int = c.execute(
            "SELECT COUNT(*) FROM training_runs WHERE dataset_id = ?", (dataset_id,)
        ).fetchone()[0]
    return count > 0


# ------------------------------------------------------------ training runs


def insert_training_run(db: Database, run: TrainingRun) -> None:
    with db.connect() as c:
        c.execute(
            """INSERT INTO training_runs (id, job_id, dataset_id, mode, base_model,
                                         base_revision, config_json, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run.id,
                run.job_id,
                run.dataset_id,
                run.mode.value,
                run.base_model,
                run.base_revision,
                run.config_json,
                _iso(run.created_at),
                _iso(run.updated_at),
            ),
        )


def _training_run(row: sqlite3.Row) -> TrainingRun:
    return TrainingRun(
        id=row["id"],
        job_id=row["job_id"],
        dataset_id=row["dataset_id"],
        mode=DatasetMode(row["mode"]),
        base_model=row["base_model"],
        base_revision=row["base_revision"],
        config_json=row["config_json"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def get_training_run(db: Database, run_id: str) -> TrainingRun | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM training_runs WHERE id = ?", (run_id,)).fetchone()
    return _training_run(row) if row else None


def get_training_run_by_job(db: Database, job_id: str) -> TrainingRun | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM training_runs WHERE job_id = ?", (job_id,)).fetchone()
    return _training_run(row) if row else None


@dataclass(frozen=True, slots=True)
class TrainingRunPage:
    items: list[tuple[TrainingRun, Job]]
    total: int


def list_training_runs(db: Database, limit: int, offset: int) -> TrainingRunPage:
    """Newest first, each with its job."""
    with db.connect() as c:
        total: int = c.execute("SELECT COUNT(*) FROM training_runs").fetchone()[0]
        rows = c.execute(
            """SELECT r.*, j.id AS j_id, j.kind AS j_kind, j.status, j.step,
                      j.total_steps, j.error_kind, j.error_message,
                      j.created_at AS j_created_at, j.started_at, j.finished_at
               FROM training_runs r JOIN jobs j ON j.id = r.job_id
               ORDER BY r.created_at DESC, r.id DESC
               LIMIT ? OFFSET ?""",
            (limit, offset),
        ).fetchall()
    items = []
    for row in rows:
        job = Job(
            id=row["j_id"],
            status=JobStatus(row["status"]),
            kind=JobKind(row["j_kind"]),
            step=row["step"],
            total_steps=row["total_steps"],
            error=JobError(ErrorKind(row["error_kind"]), row["error_message"])
            if row["error_kind"]
            else None,
            created_at=datetime.fromisoformat(row["j_created_at"]),
            started_at=_dt(row["started_at"]),
            finished_at=_dt(row["finished_at"]),
        )
        items.append((_training_run(row), job))
    return TrainingRunPage(items=items, total=total)


def bump_training_run_updated_at(db: Database, run_id: str) -> None:
    with db.connect() as c:
        c.execute("UPDATE training_runs SET updated_at = ? WHERE id = ?", (_iso(utc_now()), run_id))


def delete_training_run(db: Database, run_id: str) -> None:
    """Deletes the run row; its adapter row and files are deleted by the caller first."""
    with db.connect() as c:
        c.execute("DELETE FROM training_runs WHERE id = ?", (run_id,))


# ----------------------------------------------------------- lora adapters


def insert_lora_adapter(db: Database, adapter: LoraAdapter) -> None:
    with db.connect() as c:
        c.execute(
            """INSERT INTO lora_adapters (id, run_id, base_model, base_revision, mode, rank,
                                          rel_path, size_bytes, license, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                adapter.id,
                adapter.run_id,
                adapter.base_model,
                adapter.base_revision,
                adapter.mode.value,
                adapter.rank,
                adapter.rel_path,
                adapter.size_bytes,
                adapter.license,
                _iso(adapter.created_at),
            ),
        )


def _lora_adapter(row: sqlite3.Row) -> LoraAdapter:
    return LoraAdapter(
        id=row["id"],
        run_id=row["run_id"],
        base_model=row["base_model"],
        base_revision=row["base_revision"],
        mode=DatasetMode(row["mode"]),
        rank=row["rank"],
        rel_path=row["rel_path"],
        size_bytes=row["size_bytes"],
        license=row["license"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def get_lora_adapter(db: Database, adapter_id: str) -> LoraAdapter | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM lora_adapters WHERE id = ?", (adapter_id,)).fetchone()
    return _lora_adapter(row) if row else None


def list_lora_adapters(db: Database) -> list[tuple[LoraAdapter, str]]:
    """Every adapter, newest first, with the name of the dataset it was trained on."""
    with db.connect() as c:
        rows = c.execute(
            """SELECT a.*, d.name AS dataset_name
               FROM lora_adapters a
               JOIN training_runs r ON r.id = a.run_id
               JOIN datasets d ON d.id = r.dataset_id
               ORDER BY a.created_at DESC, a.id DESC"""
        ).fetchall()
    return [(_lora_adapter(row), row["dataset_name"]) for row in rows]


def get_lora_adapter_by_run(db: Database, run_id: str) -> LoraAdapter | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM lora_adapters WHERE run_id = ?", (run_id,)).fetchone()
    return _lora_adapter(row) if row else None


def delete_lora_adapter(db: Database, run_id: str) -> LoraAdapter | None:
    """Deletes and returns the adapter row of a run (the caller removes its file)."""
    adapter = get_lora_adapter_by_run(db, run_id)
    if adapter is None:
        return None
    with db.connect() as c:
        c.execute("DELETE FROM lora_adapters WHERE run_id = ?", (run_id,))
    return adapter


# ----------------------------------------------------------- saved effect palettes


def insert_saved_palette(db: Database, palette: SavedPalette) -> None:
    with db.connect() as c:
        c.execute(
            """INSERT INTO effect_palettes
                   (id, name, shadows, midtones, highlights, intensity, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                palette.id,
                palette.name,
                palette.shadows,
                palette.midtones,
                palette.highlights,
                palette.intensity,
                _iso(palette.created_at),
            ),
        )


def _saved_palette(row: sqlite3.Row) -> SavedPalette:
    return SavedPalette(
        id=row["id"],
        name=row["name"],
        shadows=row["shadows"],
        midtones=row["midtones"],
        highlights=row["highlights"],
        intensity=row["intensity"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def list_saved_palettes(db: Database) -> list[SavedPalette]:
    """Oldest first, so a new palette lands at the end of the list."""
    with db.connect() as c:
        rows = c.execute("SELECT * FROM effect_palettes ORDER BY created_at, id").fetchall()
    return [_saved_palette(row) for row in rows]


def delete_saved_palette(db: Database, palette_id: str) -> bool:
    """True if a palette was deleted."""
    with db.connect() as c:
        return c.execute("DELETE FROM effect_palettes WHERE id = ?", (palette_id,)).rowcount > 0


# ------------------------------------------------------------- presets and batches (B-40)


def _treatment_to_dict(treatment: Treatment) -> dict[str, object]:
    return {
        "angle": treatment.angle,
        "effect": asdict(treatment.effect) if treatment.effect else None,
    }


def _treatment_from_dict(data: dict[str, object]) -> Treatment:
    effect = data.get("effect")
    angle = data.get("angle")
    return Treatment(
        angle=angle if isinstance(angle, str) else None,
        effect=_effect_from_json(json.dumps(effect)) if effect else None,
    )


def insert_preset(db: Database, preset: Preset) -> None:
    with db.connect() as c:
        c.execute(
            """INSERT INTO presets (id, name, angle, effect_json, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                preset.id,
                preset.name,
                preset.treatment.angle,
                _effect_to_json(preset.treatment.effect),
                _iso(preset.created_at),
                _iso(preset.updated_at),
            ),
        )


def update_preset(db: Database, preset: Preset) -> None:
    with db.connect() as c:
        c.execute(
            """UPDATE presets SET name = ?, angle = ?, effect_json = ?, updated_at = ?
               WHERE id = ?""",
            (
                preset.name,
                preset.treatment.angle,
                _effect_to_json(preset.treatment.effect),
                _iso(preset.updated_at),
                preset.id,
            ),
        )


def _preset(row: sqlite3.Row) -> Preset:
    return Preset(
        id=row["id"],
        name=row["name"],
        treatment=Treatment(angle=row["angle"], effect=_effect_from_json(row["effect_json"])),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def get_preset(db: Database, preset_id: str) -> Preset | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM presets WHERE id = ?", (preset_id,)).fetchone()
    return _preset(row) if row else None


def name_key(name: str) -> str:
    """How preset names compare and sort: no case, no accents («Ángulo» = «angulo»).

    SQLite's NOCASE only folds ASCII, so this is done here.
    """
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def list_presets(db: Database) -> list[Preset]:
    """By name, ignoring case and accents."""
    with db.connect() as c:
        rows = c.execute("SELECT * FROM presets").fetchall()
    return sorted((_preset(row) for row in rows), key=lambda p: (name_key(p.name), p.id))


def preset_name_taken(db: Database, name: str, except_id: str | None = None) -> bool:
    key = name_key(name)
    return any(p.id != except_id and name_key(p.name) == key for p in list_presets(db))


def delete_preset(db: Database, preset_id: str) -> bool:
    with db.connect() as c:
        return c.execute("DELETE FROM presets WHERE id = ?", (preset_id,)).rowcount > 0


def _snapshot_to_json(snapshot: PresetSnapshot) -> str:
    return json.dumps(
        {"preset_id": snapshot.preset_id, "name": snapshot.name}
        | _treatment_to_dict(snapshot.treatment)
    )


def _batch(row: sqlite3.Row) -> Batch:
    data = json.loads(row["preset_json"])
    return Batch(
        id=row["id"],
        label=row["label"],
        source=row["source"],
        preset=PresetSnapshot(
            preset_id=data["preset_id"], name=data["name"], treatment=_treatment_from_dict(data)
        ),
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _item_values(item: BatchItem) -> tuple[object, ...]:
    return (
        item.job_id,
        item.output_asset_id,
        item.output_thumbnail_id,
        item.generation_id,
        json.dumps(_treatment_to_dict(item.override)) if item.override else None,
        _iso(item.updated_at),
    )


def insert_batch(db: Database, batch: Batch, items: list[BatchItem]) -> None:
    """The batch and its items in one transaction (their jobs and assets already exist)."""
    with db.connect() as c:
        c.execute(
            """INSERT INTO batches (id, label, source, preset_json, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (
                batch.id,
                batch.label,
                batch.source,
                _snapshot_to_json(batch.preset),
                _iso(batch.created_at),
            ),
        )
        c.executemany(
            """INSERT INTO batch_items (id, batch_id, position, external_ref, input_asset_id,
                                        input_thumbnail_id, created_at, job_id,
                                        output_asset_id, output_thumbnail_id, generation_id,
                                        override_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    item.id,
                    item.batch_id,
                    item.position,
                    item.external_ref,
                    item.input_asset_id,
                    item.input_thumbnail_id,
                    _iso(item.created_at),
                    *_item_values(item),
                )
                for item in items
            ],
        )


def update_batch_item(db: Database, item: BatchItem) -> None:
    """Stores what changes after creation: the job, the output and the override."""
    with db.connect() as c:
        c.execute(
            """UPDATE batch_items SET job_id = ?, output_asset_id = ?, output_thumbnail_id = ?,
                 generation_id = ?, override_json = ?, updated_at = ?
               WHERE id = ?""",
            (*_item_values(item), item.id),
        )


def _batch_item(row: sqlite3.Row) -> BatchItem:
    override = row["override_json"]
    return BatchItem(
        id=row["id"],
        batch_id=row["batch_id"],
        position=row["position"],
        external_ref=row["external_ref"],
        job_id=row["job_id"],
        input_asset_id=row["input_asset_id"],
        input_thumbnail_id=row["input_thumbnail_id"],
        output_asset_id=row["output_asset_id"],
        output_thumbnail_id=row["output_thumbnail_id"],
        generation_id=row["generation_id"],
        override=_treatment_from_dict(json.loads(override)) if override else None,
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def get_batch(db: Database, batch_id: str) -> Batch | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
    return _batch(row) if row else None


@dataclass(frozen=True, slots=True)
class BatchPage:
    items: list[Batch]
    total: int


def list_batches(db: Database, limit: int, offset: int) -> BatchPage:
    """Newest first."""
    with db.connect() as c:
        total: int = c.execute("SELECT COUNT(*) FROM batches").fetchone()[0]
        rows = c.execute(
            "SELECT * FROM batches ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return BatchPage(items=[_batch(row) for row in rows], total=total)


def list_batch_items(db: Database, batch_ids: list[str]) -> dict[str, list[BatchItem]]:
    """Items of each batch, in position order."""
    found: dict[str, list[BatchItem]] = {batch_id: [] for batch_id in batch_ids}
    if not batch_ids:
        return found
    placeholders = ",".join("?" for _ in batch_ids)
    with db.connect() as c:
        rows = c.execute(
            f"""SELECT * FROM batch_items WHERE batch_id IN ({placeholders})
                ORDER BY batch_id, position""",
            batch_ids,
        ).fetchall()
    for row in rows:
        found[row["batch_id"]].append(_batch_item(row))
    return found


def get_batch_item(db: Database, batch_id: str, item_id: str) -> BatchItem | None:
    with db.connect() as c:
        row = c.execute(
            "SELECT * FROM batch_items WHERE batch_id = ? AND id = ?", (batch_id, item_id)
        ).fetchone()
    return _batch_item(row) if row else None


def get_batch_item_by_job(db: Database, job_id: str) -> BatchItem | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM batch_items WHERE job_id = ?", (job_id,)).fetchone()
    return _batch_item(row) if row else None


def generation_in_batch(db: Database, generation_id: str) -> bool:
    with db.connect() as c:
        row = c.execute(
            "SELECT 1 FROM batch_items WHERE generation_id = ?", (generation_id,)
        ).fetchone()
    return row is not None
