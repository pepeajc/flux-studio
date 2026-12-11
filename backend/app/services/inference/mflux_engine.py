"""Shared orchestration for the real engines that run on mflux/MLX (FAST and QUALITY).

Each engine (klein.py, flux3.py) only says how to load its mflux variant and how to call it;
this base owns the lifecycle every one of them needs:

- The `ml` dependency group (mflux, mlx, torch) is optional, so mflux is imported lazily inside
  the worker thread and a missing group or weights is reported as `not_installed`, never as a
  crash.
- The model loads on the first edit (with a lock so two jobs cannot load at once) and stays
  resident until `release()`.
- Only one engine is resident at a time (plan §2, Auto policy: "unload the previous model
  before loading another"): engines share a `ResidentSlot`, and loading one releases the other.
- All MLX work (load, generate, release) runs on ONE dedicated thread owned by the slot. MLX
  streams are per thread: a model loaded in one thread fails in another with "There is no
  Stream(cpu, N) in current thread" (seen with mlx 0.32.5 when the default thread pool handed
  load and run to different threads).
- LoRA adapters (phase 6) are baked into the weights when the model loads, so the resident
  model remembers which adapter and scale it holds and reloads when an edit asks for another
  one (or for none).
- A custom in-loop callback reports per-step progress through the (async) progress reporter
  and aborts the run when the job was cancelled.

Normalized failures (ErrorKind): `not_installed`, `out_of_memory` (the model is released),
`invalid_input` (parameters the engine does not accept) and `inference` (anything else).
"""

import asyncio
import gc
import importlib.util
import io
import logging
import tempfile
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Protocol, TypeVar

from PIL import Image, ImageOps

from app.core.config import Settings
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import (
    CancelCheck,
    Cancelled,
    EditRequest,
    EditResult,
    LoraSpec,
    ProgressReporter,
    ProviderError,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

OUTPUT_MULTIPLE = 16
OUTPUT_MIN_SIDE = 64
# Allocation failures look like this in MLX/Metal; anything else is a plain inference error.
_MEMORY_MARKERS = ("memory", "allocat")


class MfluxModel(Protocol):
    """Just enough of an mflux variant for these providers (mflux ships no stubs)."""

    callbacks: Any

    def generate_image(self, **kwargs: Any) -> Any: ...


def ml_available() -> bool:
    return importlib.util.find_spec("mflux") is not None


def fit_output_size(width: int, height: int, max_pixels: int) -> tuple[int, int]:
    """Follows the input aspect, snapped to multiples of 16 and capped at `max_pixels`."""
    if width * height > max_pixels:
        factor = (max_pixels / (width * height)) ** 0.5
        width, height = int(width * factor), int(height * factor)
    snapped_w = max(OUTPUT_MIN_SIDE, round(width / OUTPUT_MULTIPLE) * OUTPUT_MULTIPLE)
    snapped_h = max(OUTPUT_MIN_SIDE, round(height / OUTPUT_MULTIPLE) * OUTPUT_MULTIPLE)
    while snapped_w * snapped_h > max_pixels:  # snapping can overshoot on long formats
        if snapped_w >= snapped_h:
            snapped_w -= OUTPUT_MULTIPLE
        else:
            snapped_h -= OUTPUT_MULTIPLE
    return snapped_w, snapped_h


class ResidentSlot:
    """At most one mflux engine holds its weights in memory; taking the slot evicts the other.

    It also owns the single MLX thread every engine runs on (see the module docstring).
    """

    def __init__(self) -> None:
        self._holder: MfluxEditProvider | None = None
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")

    async def run(self, fn: Callable[..., T], *args: Any) -> T:
        """Runs `fn` on the MLX thread without blocking the event loop."""
        return await asyncio.get_running_loop().run_in_executor(self._executor, fn, *args)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=True)

    @property
    def holder(self) -> "MfluxEditProvider | None":
        return self._holder

    def take(self, provider: "MfluxEditProvider") -> None:
        """Called from the worker thread before loading `provider`."""
        with self._lock:
            previous, self._holder = self._holder, provider
        if previous is not None and previous is not provider:
            logger.info("Releasing %s before loading %s", previous.name, provider.name)
            previous.release_sync()

    def leave(self, provider: "MfluxEditProvider") -> None:
        with self._lock:
            if self._holder is provider:
                self._holder = None


class MfluxEditProvider(ABC):
    """Base for the real engines. Subclasses define the identity, the load and the call."""

    id: str
    name: str
    simulated = False
    # Shown in user-facing messages ("El motor FAST …").
    profile_label: str
    # File (relative to the weights dir) whose presence means the weights are installed.
    weights_marker: str
    # Whether this engine can apply LoRA adapters trained on its exact base (phase 6).
    supports_lora = True

    def __init__(self, settings: Settings, slot: ResidentSlot | None = None) -> None:
        self._settings = settings
        self._slot = slot or ResidentSlot()
        self._model: MfluxModel | None = None
        # The adapter baked into the loaded weights (None = plain weights).
        self._loaded_lora: LoraSpec | None = None
        self._bridge = _StepBridge()
        self._memory_saver: Any | None = None
        # Reentrant: `_ensure_model` holds it while releasing after a failed load.
        self._load_lock = threading.RLock()

    # ------------------------------------------------------- subclass contract

    @property
    @abstractmethod
    def enabled(self) -> bool: ...

    @property
    @abstractmethod
    def model_dir(self) -> Path: ...

    @abstractmethod
    def _load_model(self, lora: LoraSpec | None) -> MfluxModel:
        """Builds the mflux variant with `lora_kwargs(lora)` and registers its callbacks
        (call `_register_callbacks`)."""

    @abstractmethod
    def _output_size(self, width: int, height: int) -> tuple[int, int]: ...

    @abstractmethod
    def _validate_parameters(self, parameters: GenerationParameters) -> None:
        """Raises ProviderError(INVALID_INPUT) for parameters the engine cannot honour."""

    @abstractmethod
    def _generate(
        self, model: MfluxModel, request: EditRequest, reference: Path, width: int, height: int
    ) -> Any:
        """Runs mflux and returns its GeneratedImage."""

    def _prepare_reference(self, source: Image.Image, width: int, height: int) -> Image.Image:
        """The image handed to mflux as reference. Default: the upload as is."""
        del width, height
        return source

    def _after_generation(self, model: MfluxModel) -> None:
        """Hook to drop per-edit state the variant keeps (caches). Default: nothing."""
        del model

    # ------------------------------------------------------------------ state

    @property
    def is_installed(self) -> bool:
        """Cheap check (no heavy import): enabled, ml group importable and weights present."""
        if not self.enabled:
            return False
        return ml_available() and (self.model_dir / self.weights_marker).is_file()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    async def release(self) -> None:
        """Frees the loaded model (shutdown, memory failures, another engine loading)."""
        await self._slot.run(self.release_sync)

    def release_sync(self) -> None:
        with self._load_lock:
            if self._model is None:
                return
            self._model = None
            self._loaded_lora = None
            self._memory_saver = None
            self._slot.leave(self)
            gc.collect()
            try:
                import mlx.core as mx

                mx.clear_cache()
            except ImportError:  # pragma: no cover - ml group present if a model was loaded
                pass
            logger.info("%s model released", self.name)

    # ------------------------------------------------------------------- edit

    async def edit(
        self, request: EditRequest, progress: ProgressReporter, is_cancelled: CancelCheck
    ) -> EditResult:
        if is_cancelled():
            raise Cancelled
        if not self.is_installed:
            raise ProviderError(
                ErrorKind.NOT_INSTALLED,
                f"El motor {self.profile_label} no está instalado: faltan las dependencias de "
                "ML o los pesos.",
            )
        self._validate_parameters(request.parameters)
        if request.lora is not None:
            if not self.supports_lora:
                raise ProviderError(
                    ErrorKind.INVALID_INPUT,
                    f"El motor {self.profile_label} no admite adaptadores LoRA.",
                )
            if not request.lora.path.is_file():
                raise ProviderError(
                    ErrorKind.NOT_INSTALLED, "El archivo del adaptador LoRA ya no está en disco."
                )

        await progress.loading_model()
        await self._slot.run(self._ensure_model, request.lora)
        png, width, height = await self._slot.run(
            self._run, request, progress, is_cancelled, asyncio.get_running_loop()
        )
        return EditResult(image_png=png, width=width, height=height)

    # ------------------------------------------------------------ worker side

    def _ensure_model(self, lora: LoraSpec | None = None) -> None:
        """Lazy load, thread-safe. Keeps the model resident across edits that use the same
        LoRA (or none); a different adapter or scale means reloading, since mflux bakes it."""
        if self._model is not None and self._loaded_lora == lora:
            return
        with self._load_lock:
            if self._model is not None and self._loaded_lora == lora:
                return
            if self._model is not None:
                logger.info("%s reloading to change its LoRA adapter", self.name)
                self.release_sync()
            self._slot.take(self)
            try:
                self._model = self._load_model(lora)
                self._loaded_lora = lora
            except ImportError as error:
                self._slot.leave(self)
                raise ProviderError(
                    ErrorKind.NOT_INSTALLED, "Falta el grupo de dependencias `ml` del backend."
                ) from error
            except Exception as error:
                self.release_sync()
                self._slot.leave(self)
                raise self._normalize(error, while_loading=True) from error
            logger.info("%s model loaded (weights at %s)", self.name, self.model_dir)

    def _register_callbacks(
        self, model: Any, cache_limit_gb: float, *, keep_weights: bool = True
    ) -> None:
        """Memory policy of the benchmarks plus our progress bridge.

        mflux's `MemorySaver` caps the MLX buffer cache (the CLI's `--mlx-cache-limit-gb`).
        Resident engines keep the transformer and the text encoder across runs (mflux only
        frees them for single-image CLI runs). `keep_weights=False` is the CLI's `--low-ram`:
        both are freed after the image, so the engine must reload for the next edit.
        """
        from mflux.callbacks.instances.memory_saver import MemorySaver

        model.callbacks.register(
            MemorySaver(
                model=model,
                keep_transformer=keep_weights,
                keep_text_encoder=keep_weights,
                cache_limit_bytes=int(cache_limit_gb * 10**9),
                num_seeds=1,
            )
        )
        model.callbacks.register(self._bridge)
        # The MemorySaver tracks the MLX peak for the log after each edit.
        self._memory_saver = next(
            (cb for cb in model.callbacks.before_loop if hasattr(cb, "peak_memory")), None
        )

    def _run(
        self,
        request: EditRequest,
        progress: ProgressReporter,
        is_cancelled: CancelCheck,
        loop: asyncio.AbstractEventLoop,
    ) -> tuple[bytes, int, int]:
        """Sync, runs in a worker thread. Writes the reference to a temp file for mflux."""
        with tempfile.TemporaryDirectory(prefix="flux-studio-") as tmp:
            reference = Path(tmp) / "referencia.png"
            with Image.open(io.BytesIO(request.image)) as source:
                out_w, out_h = self._output_size(source.width, source.height)
                self._prepare_reference(source, out_w, out_h).save(reference, format="PNG")

            model = self._model
            if model is None:  # pragma: no cover - released between ensure and run
                raise ProviderError(ErrorKind.INFERENCE, "El motor se descargó inesperadamente.")

            reporter = _StepReporter(progress, is_cancelled, loop)
            self._bridge.reporter = reporter
            try:
                generated = self._generate(model, request, reference, out_w, out_h)
            except Cancelled:
                pass  # cancellation surfaces through the check below
            except Exception as error:
                if _is_memory_failure(error):
                    self.release_sync()
                raise self._normalize(error, while_loading=False) from error
            finally:
                self._bridge.reporter = None
                if self._model is not None:
                    self._after_generation(self._model)

            if reporter.cancelled:
                raise Cancelled

            peak = getattr(self._memory_saver, "peak_memory", None)
            if peak is not None:
                logger.info("%s edit done; peak MLX memory: %.2f GB", self.name, peak / 10**9)

            result = ImageOps.exif_transpose(generated.image)
            buffer = io.BytesIO()
            result.convert("RGB").save(buffer, format="PNG")
            return buffer.getvalue(), result.width, result.height

    def _normalize(self, error: Exception, *, while_loading: bool) -> ProviderError:
        if _is_memory_failure(error):
            phase = "cargar el modelo" if while_loading else "generar la imagen"
            logger.error("%s out of memory while trying to %s", self.name, phase, exc_info=error)
            return ProviderError(
                ErrorKind.OUT_OF_MEMORY, f"No hubo memoria suficiente para {phase}."
            )
        logger.error("%s inference failed", self.name, exc_info=error)
        return ProviderError(
            ErrorKind.INFERENCE, f"El motor {self.profile_label} falló inesperadamente."
        )


def lora_kwargs(lora: LoraSpec | None) -> dict[str, Any]:
    """Constructor arguments that make an mflux variant bake `lora` into its weights."""
    if lora is None:
        return {}
    return {"lora_paths": [str(lora.path)], "lora_scales": [lora.scale]}


def _is_memory_failure(error: Exception) -> bool:
    text = str(error).lower()
    return isinstance(error, MemoryError) or any(marker in text for marker in _MEMORY_MARKERS)


class _StepBridge:
    """Registered once at load; delegates the in-loop hook to the current run's reporter.

    mflux's `CallbackRegistry` has no unregister, so a single bridge avoids callbacks
    accumulating across edits.
    """

    def __init__(self) -> None:
        self.reporter: _StepReporter | None = None

    def call_in_loop(
        self,
        *,
        t: int,
        seed: int,
        prompt: str,
        latents: object,
        config: object,
        time_steps: object,
    ) -> None:
        if self.reporter is not None:
            self.reporter.call_in_loop(
                t=t, seed=seed, prompt=prompt, latents=latents, config=config, time_steps=time_steps
            )


class _StepReporter:
    """mflux in-loop callback: progress per step and cancellation, from the worker thread.

    `call_in_loop` runs inside mflux's denoising loop; the async reporter lives on the event
    loop, so each report is scheduled there and awaited to keep the order.
    """

    def __init__(
        self, progress: ProgressReporter, is_cancelled: CancelCheck, loop: asyncio.AbstractEventLoop
    ) -> None:
        self._progress = progress
        self._is_cancelled = is_cancelled
        self._loop = loop
        self._completed = 0
        self.cancelled = False

    def call_in_loop(
        self,
        *,
        t: int,
        seed: int,
        prompt: str,
        latents: object,
        config: object,
        time_steps: object,
    ) -> None:
        del t, seed, prompt, latents, time_steps  # step tracking is ours; `t` is mflux's index
        if self._is_cancelled():
            self.cancelled = True
            raise Cancelled
        self._completed += 1
        total = int(getattr(config, "num_inference_steps", 0)) or self._completed
        asyncio.run_coroutine_threadsafe(
            self._progress.step(self._completed, total), self._loop
        ).result()
