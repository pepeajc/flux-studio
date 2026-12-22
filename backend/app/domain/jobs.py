"""Jobs, generations and assets (plan §5-§6). No framework imports."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class JobStatus(StrEnum):
    QUEUED = "queued"
    PREPARING = "preparing"
    LOADING_MODEL = "loading_model"
    RUNNING = "running"
    SAVING = "saving"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_terminal(self) -> bool:
        return self in TERMINAL_STATUSES


TERMINAL_STATUSES = frozenset({JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED})


class JobKind(StrEnum):
    """What a job produces: an edit (generation) or a LoRA adapter (training, phase 6)."""

    GENERATION = "generation"
    TRAINING = "training"
    # One image of a batch with only a colour effect (B-40). A batch image with an angle runs
    # as a generation, because it also goes to the history.
    BATCH_ITEM = "batch_item"


class ErrorKind(StrEnum):
    """Failure kinds the UI must tell apart: each one needs a different fix."""

    NOT_INSTALLED = "not_installed"
    OUT_OF_MEMORY = "out_of_memory"
    LICENSE = "license"
    # Cloud provider: missing/invalid credentials, its quota, or a content-filter rejection.
    AUTH = "auth"
    QUOTA = "quota"
    CONTENT = "content"
    INVALID_INPUT = "invalid_input"
    INFERENCE = "inference"
    CANCELLED = "cancelled"
    # The app stopped while the job was running (restart policy, ADR 0006).
    INTERRUPTED = "interrupted"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"


class AssetKind(StrEnum):
    INPUT = "input"
    OUTPUT = "output"
    THUMBNAIL = "thumbnail"


@dataclass(frozen=True, slots=True)
class Asset:
    id: str
    kind: AssetKind
    rel_path: str
    mime_type: str
    size_bytes: int
    width: int
    height: int
    sha256: str
    # Suggested name when downloading (e.g. "foto-editada.png").
    filename: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class JobError:
    kind: ErrorKind
    message: str


@dataclass(slots=True)
class Job:
    id: str
    status: JobStatus
    created_at: datetime
    kind: JobKind = JobKind.GENERATION
    step: int | None = None
    total_steps: int | None = None
    error: JobError | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class GenerationParameters:
    seed: int | None
    steps: int
    guidance: float


@dataclass(frozen=True, slots=True)
class EffectFocus:
    """Spotlight of an effect. Without a position it goes on the result's main face."""

    size: float
    strength: float
    x: float | None = None
    y: float | None = None
    # Glow width over height: 1 is a circle.
    ratio: float = 1.0
    # Colour of the glow (#RRGGBB); white is the classic soft light.
    color: str = "#FFFFFF"


@dataclass(frozen=True, slots=True)
class GenerationEffect:
    """Colour effect applied to an edit's result, whatever the engine (B-39).

    Either a ready-made `palette` id or the three custom `colors` (shadows, midtones, highlights).
    """

    intensity: float
    palette: str | None = None
    colors: tuple[str, str, str] | None = None
    foci: tuple[EffectFocus, ...] = ()
    # How much of its original colours the main subject keeps (0 = the effect covers everything).
    protect_subject: float = 0.0


@dataclass(slots=True)
class Generation:
    id: str
    job_id: str
    input_asset_id: str
    input_thumbnail_id: str
    prompt: str
    model_preference: str
    parameters: GenerationParameters
    created_at: datetime
    output_asset_id: str | None = None
    output_thumbnail_id: str | None = None
    engine_id: str | None = None
    engine_name: str | None = None
    simulated: bool = False
    seed_used: int | None = None
    duration_ms: int | None = None
    # LoRA adapter applied to the edit (phase 6, ADR 0011). The id is kept even if the adapter
    # is deleted later, so the history still says an adapter was used.
    lora_adapter_id: str | None = None
    lora_scale: float | None = None
    # Camera angle (angle engine, ADR 0013): one of the predefined ids, or None.
    angle: str | None = None
    # Colour effect applied to the engine's output before it is stored (None = no effect).
    effect: GenerationEffect | None = None
