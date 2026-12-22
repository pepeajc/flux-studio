"""SQLite access with the standard library (ADR 0006).

One short-lived connection per unit of work: SQLite opens in microseconds, and it keeps the code
free of shared-connection threading issues. Schema changes are numbered migrations tracked in
`PRAGMA user_version`; never edit a shipped migration, append a new one.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

MIGRATIONS: tuple[str, ...] = (
    # 1 — assets, jobs, generations
    """
    CREATE TABLE assets (
        id          TEXT PRIMARY KEY,
        kind        TEXT NOT NULL CHECK (kind IN ('input', 'output', 'thumbnail')),
        rel_path    TEXT NOT NULL UNIQUE,
        mime_type   TEXT NOT NULL,
        size_bytes  INTEGER NOT NULL,
        width       INTEGER NOT NULL,
        height      INTEGER NOT NULL,
        sha256      TEXT NOT NULL,
        filename    TEXT NOT NULL,
        created_at  TEXT NOT NULL
    );

    CREATE TABLE jobs (
        id             TEXT PRIMARY KEY,
        status         TEXT NOT NULL,
        step           INTEGER,
        total_steps    INTEGER,
        error_kind     TEXT,
        error_message  TEXT,
        created_at     TEXT NOT NULL,
        started_at     TEXT,
        finished_at    TEXT
    );

    CREATE TABLE generations (
        id                   TEXT PRIMARY KEY,
        job_id               TEXT NOT NULL UNIQUE REFERENCES jobs (id),
        input_asset_id       TEXT NOT NULL REFERENCES assets (id),
        input_thumbnail_id   TEXT NOT NULL REFERENCES assets (id),
        output_asset_id      TEXT REFERENCES assets (id),
        output_thumbnail_id  TEXT REFERENCES assets (id),
        prompt               TEXT NOT NULL,
        model_preference     TEXT NOT NULL,
        parameters_json      TEXT NOT NULL,
        engine_id            TEXT,
        engine_name          TEXT,
        simulated            INTEGER NOT NULL DEFAULT 0,
        seed_used            INTEGER,
        duration_ms          INTEGER,
        created_at           TEXT NOT NULL
    );

    CREATE INDEX generations_created_at ON generations (created_at DESC);
    """,
    # 2 — datasets and training (phase 6). Tables are created together with the dataset
    # manager; `training_runs` and `lora_adapters` are filled in by the TrainingRun work.
    """
    ALTER TABLE jobs ADD COLUMN kind TEXT NOT NULL DEFAULT 'generation';

    CREATE TABLE datasets (
        id          TEXT PRIMARY KEY,
        name        TEXT NOT NULL,
        mode        TEXT NOT NULL CHECK (mode IN ('txt2img', 'edit')),
        notes       TEXT,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL
    );

    CREATE TABLE dataset_items (
        id                    TEXT PRIMARY KEY,
        dataset_id            TEXT NOT NULL REFERENCES datasets (id),
        position              INTEGER NOT NULL,
        context_asset_id      TEXT REFERENCES assets (id),
        context_thumbnail_id  TEXT REFERENCES assets (id),
        target_asset_id       TEXT NOT NULL REFERENCES assets (id),
        target_thumbnail_id   TEXT NOT NULL REFERENCES assets (id),
        caption               TEXT NOT NULL,
        created_at            TEXT NOT NULL,
        UNIQUE (dataset_id, position)
    );

    CREATE INDEX dataset_items_dataset ON dataset_items (dataset_id, position);

    CREATE TABLE training_runs (
        id            TEXT PRIMARY KEY,
        job_id        TEXT UNIQUE REFERENCES jobs (id),
        dataset_id    TEXT NOT NULL REFERENCES datasets (id),
        mode          TEXT NOT NULL CHECK (mode IN ('txt2img', 'edit')),
        base_model    TEXT NOT NULL,
        base_revision TEXT NOT NULL,
        config_json   TEXT NOT NULL,
        created_at    TEXT NOT NULL,
        updated_at    TEXT NOT NULL
    );

    CREATE INDEX training_runs_dataset ON training_runs (dataset_id);

    CREATE TABLE lora_adapters (
        id            TEXT PRIMARY KEY,
        run_id        TEXT NOT NULL UNIQUE REFERENCES training_runs (id),
        base_model    TEXT NOT NULL,
        base_revision TEXT NOT NULL,
        mode          TEXT NOT NULL CHECK (mode IN ('txt2img', 'edit')),
        rank          INTEGER NOT NULL,
        rel_path      TEXT NOT NULL UNIQUE,
        size_bytes    INTEGER NOT NULL,
        license       TEXT NOT NULL,
        created_at    TEXT NOT NULL
    );
    """,
    # 3 — LoRA applied to an edit (phase 6, ADR 0011). No foreign key on purpose: deleting a
    # training run removes its adapter, and the history must keep saying one was used.
    """
    ALTER TABLE generations ADD COLUMN lora_adapter_id TEXT;
    ALTER TABLE generations ADD COLUMN lora_scale REAL;
    """,
    # 4 — camera angle of an edit made with the angle engine (ADR 0013).
    """
    ALTER TABLE generations ADD COLUMN angle TEXT;
    """,
    # 5 — colour effect applied to an edit's result, as JSON (B-39).
    """
    ALTER TABLE generations ADD COLUMN effect_json TEXT;
    """,
    # 6 — palettes of three colours saved by the user (B-39).
    """
    CREATE TABLE effect_palettes (
        id         TEXT PRIMARY KEY,
        name       TEXT NOT NULL,
        shadows    TEXT NOT NULL,
        midtones   TEXT NOT NULL,
        highlights TEXT NOT NULL,
        intensity  REAL NOT NULL,
        created_at TEXT NOT NULL
    );
    """,
    # 7 — presets and batches for ContentCreator (B-40, ADR 0019). A batch keeps a JSON copy of
    # its preset, so it has no foreign key to `presets`; `generation_id` has none either, like
    # the LoRA columns of migration 3.
    """
    CREATE TABLE presets (
        id          TEXT PRIMARY KEY,
        name        TEXT NOT NULL,
        angle       TEXT,
        effect_json TEXT,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL
    );

    CREATE UNIQUE INDEX presets_name ON presets (name COLLATE NOCASE);

    CREATE TABLE batches (
        id          TEXT PRIMARY KEY,
        label       TEXT,
        source      TEXT,
        preset_json TEXT NOT NULL,
        created_at  TEXT NOT NULL
    );

    CREATE INDEX batches_created_at ON batches (created_at DESC);

    CREATE TABLE batch_items (
        id                   TEXT PRIMARY KEY,
        batch_id             TEXT NOT NULL REFERENCES batches (id),
        position             INTEGER NOT NULL,
        external_ref         TEXT NOT NULL,
        job_id               TEXT NOT NULL REFERENCES jobs (id),
        input_asset_id       TEXT NOT NULL REFERENCES assets (id),
        input_thumbnail_id   TEXT NOT NULL REFERENCES assets (id),
        output_asset_id      TEXT REFERENCES assets (id),
        output_thumbnail_id  TEXT REFERENCES assets (id),
        generation_id        TEXT,
        override_json        TEXT,
        created_at           TEXT NOT NULL,
        updated_at           TEXT NOT NULL,
        UNIQUE (batch_id, position)
    );

    CREATE INDEX batch_items_batch ON batch_items (batch_id, position);
    """,
)


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """A connection inside a transaction: commits on success, rolls back on error."""
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def migrate(self) -> int:
        """Applies pending migrations and returns the resulting schema version."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            version: int = connection.execute("PRAGMA user_version").fetchone()[0]
            for number, sql in enumerate(MIGRATIONS[version:], start=version + 1):
                connection.executescript(sql)
                connection.execute(f"PRAGMA user_version = {number}")
            final_version: int = connection.execute("PRAGMA user_version").fetchone()[0]
            return final_version
