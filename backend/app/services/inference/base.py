"""Contract between the job worker and whatever edits images (plan §2: providers).

Phase 3 shipped the development mock (mock.py). The real providers (Klein FAST in phase 4,
FLUX 3 Image Klein QUALITY in phase 5, both in mflux_engine.py) implement the same protocol, so
the job manager and the API do not change.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.domain.jobs import ErrorKind, GenerationParameters


class ProviderError(Exception):
    """A failure the UI can explain. `message` says what happened; the UI adds the fix."""

    def __init__(self, kind: ErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


class Cancelled(Exception):
    """Raised by a provider when it notices the job was cancelled."""


@dataclass(frozen=True, slots=True)
class LoraSpec:
    """A LoRA adapter to apply to the engine's weights (phase 6), resolved to a server path.

    The path comes from the adapter registry (never from the client).
    """

    path: Path
    scale: float


@dataclass(frozen=True, slots=True)
class EditRequest:
    image: bytes
    prompt: str
    parameters: GenerationParameters
    seed: int
    lora: LoraSpec | None = None
    # Camera angle for the angle engine (qwen_angles.ANGLES keys). Other engines ignore it.
    angle: str | None = None


@dataclass(frozen=True, slots=True)
class EditResult:
    image_png: bytes
    width: int
    height: int


class ProgressReporter(Protocol):
    async def loading_model(self) -> None: ...

    async def running(self) -> None:
        """The engine is working but cannot report steps (cloud providers)."""
        ...

    async def step(self, step: int, total_steps: int) -> None: ...


CancelCheck = Callable[[], bool]


class EditProvider(Protocol):
    id: str
    name: str
    simulated: bool

    async def edit(
        self, request: EditRequest, progress: ProgressReporter, is_cancelled: CancelCheck
    ) -> EditResult:
        """Runs one edit. Must check `is_cancelled` between steps and raise Cancelled.

        Heavy work must not block the event loop (run it in a thread or process).
        """
        ...

    async def release(self) -> None:
        """Frees any loaded model or state (app shutdown, memory failures). No-op allowed."""
        ...
