"""FLUX.2 Klein 4B provider — the FAST engine (phase 4), mflux/MLX on Apple Silicon.

The `ml` dependency group (mflux, mlx, torch) is optional, so mflux is imported lazily inside
the worker thread and a missing group or weights is reported as `not_installed`, never as a
crash. The model loads on the first edit (with a lock so two jobs cannot load at once) and
stays resident until `release()`, with the benchmark-recommended memory setup:

- `MemorySaver` from mflux evicts the text encoder before denoising and caps the MLX buffer
  cache (the `--low-ram` + `--mlx-cache-limit-gb 2` behaviour of the CLI).
- A custom in-loop callback reports per-step progress through the (async) progress reporter
  and aborts the run when the job was cancelled.

Normalized failures (ErrorKind):
- `not_installed`: ml group not importable or weights missing.
- `out_of_memory`: allocation failure while loading or running; the model is released.
- `invalid_input`: parameters this distilled engine does not accept (steps != 4).
- `inference`: anything else.

Engine facts: docs/research/klein.md and docs/research/benchmarks/2026-12-04-klein4b.md.
"""

import asyncio
import gc
import importlib.util
import io
import logging
import tempfile
import threading
from pathlib import Path
from typing import Any, Protocol, cast

from PIL import Image, ImageOps

from app.core.config import Settings
from app.domain.jobs import ErrorKind, GenerationParameters
from app.services.inference.base import (
    CancelCheck,
    Cancelled,
    EditRequest,
    EditResult,
    ProgressReporter,
    ProviderError,
)

logger = logging.getLogger(__name__)

DISTILLED_STEPS = 4
GUIDANCE = 1.0
# Klein generates in multiples of 16 and up to 4 MP (help.bfl.ai; benchmark §Conclusión).
OUTPUT_MULTIPLE = 16
OUTPUT_MIN_SIDE = 64
OUTPUT_MAX_PIXELS = 4_000_000
# Allocation failures look like this in MLX/Metal; anything else is a plain inference error.
_MEMORY_MARKERS = ("memory", "allocat")

WEIGHTS_MARKER = "flux-2-klein-4b.safetensors"


class _MfluxModel(Protocol):
    """Just enough of mflux's `Flux2KleinEdit` for this provider (mflux ships no stubs)."""

    callbacks: Any

    def generate_image(self, **kwargs: Any) -> Any: ...


def _ml_available() -> bool:
    return importlib.util.find_spec("mflux") is not None


def output_size(width: int, height: int) -> tuple[int, int]:
    """Follows the input aspect, snapped to multiples of 16 and capped at 4 MP."""
    if width * height > OUTPUT_MAX_PIXELS:
        factor = (OUTPUT_MAX_PIXELS / (width * height)) ** 0.5
        width, height = int(width * factor), int(height * factor)
    snapped_w = max(OUTPUT_MIN_SIDE, round(width / OUTPUT_MULTIPLE) * OUTPUT_MULTIPLE)
    snapped_h = max(OUTPUT_MIN_SIDE, round(height / OUTPUT_MULTIPLE) * OUTPUT_MULTIPLE)
    while snapped_w * snapped_h > OUTPUT_MAX_PIXELS:  # snapping can overshoot on long formats
        if snapped_w >= snapped_h:
            snapped_w -= OUTPUT_MULTIPLE
        else:
            snapped_h -= OUTPUT_MULTIPLE
    return snapped_w, snapped_h


class KleinProvider:
    id = "flux2-klein-4b"
    name = "FLUX.2 Klein 4B"
    simulated = False

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model: _MfluxModel | None = None
        self._bridge = _StepBridge()
        self._memory_saver: Any | None = None
        # Reentrant: `_ensure_model` holds it while releasing after a failed load.
        self._load_lock = threading.RLock()

    # ------------------------------------------------------------------ state

    @property
    def is_installed(self) -> bool:
        """Cheap check (no heavy import): enabled, ml group importable and weights present."""
        if not self._settings.klein_provider_enabled:
            return False
        return _ml_available() and (self._settings.klein_model_dir / WEIGHTS_MARKER).is_file()

    async def release(self) -> None:
        """Frees the loaded model (shutdown and after memory failures)."""
        await asyncio.to_thread(self._release_sync)

    def _release_sync(self) -> None:
        with self._load_lock:
            if self._model is None:
                return
            self._model = None
            gc.collect()
            try:
                import mlx.core as mx

                mx.clear_cache()
            except ImportError:  # pragma: no cover - ml group present if a model was loaded
                pass
            logger.info("Klein model released")

    # ------------------------------------------------------------------- edit

    async def edit(
        self, request: EditRequest, progress: ProgressReporter, is_cancelled: CancelCheck
    ) -> EditResult:
        if is_cancelled():
            raise Cancelled
        if not self.is_installed:
            raise ProviderError(
                ErrorKind.NOT_INSTALLED,
                "El motor FAST no está instalado: faltan las dependencias de ML o los pesos.",
            )
        _validate_parameters(request.parameters)

        await progress.loading_model()
        await asyncio.to_thread(self._ensure_model)
        png, width, height = await asyncio.to_thread(
            self._run, request, progress, is_cancelled, asyncio.get_running_loop()
        )
        return EditResult(image_png=png, width=width, height=height)

    # ------------------------------------------------------------ worker side

    def _ensure_model(self) -> None:
        """Lazy load, thread-safe. Keeps the model resident across edits."""
        if self._model is not None:
            return
        with self._load_lock:
            if self._model is not None:
                return
            try:
                self._model = self._load_model()
            except ImportError as error:
                raise ProviderError(
                    ErrorKind.NOT_INSTALLED, "Falta el grupo de dependencias `ml` del backend."
                ) from error
            except Exception as error:
                self._release_sync()
                raise _normalize(error, while_loading=True) from error
            logger.info("Klein model loaded (weights at %s)", self._settings.klein_model_dir)

    def _load_model(self) -> _MfluxModel:
        from mflux.callbacks.instances.memory_saver import MemorySaver
        from mflux.models.common.config import ModelConfig
        from mflux.models.flux2.variants import Flux2KleinEdit

        model = Flux2KleinEdit(  # mflux is untyped; the instance is used as _MfluxModel
            quantize=self._settings.klein_quantize,
            model_path=str(self._settings.klein_model_dir),
            model_config=ModelConfig.flux2_klein_4b(),
            small_text_encoder=self._settings.klein_small_text_encoder,
        )
        # The CLI's --low-ram: evict the text encoder before denoising and cap the MLX cache.
        # Our model stays resident across edits (keep_transformer), and Flux2 re-encodes the
        # prompt on every call, so the text encoder must survive too (mflux only frees it for
        # single-image CLI runs). Peak stays ~9-12 GB with the small text encoder.
        model.callbacks.register(
            MemorySaver(
                model=model,
                keep_transformer=True,
                keep_text_encoder=True,
                cache_limit_bytes=int(self._settings.klein_mlx_cache_limit_gb * 10**9),
                num_seeds=1,
            )
        )
        model.callbacks.register(self._bridge)
        # The MemorySaver tracks the MLX peak for the benchmark log after each edit.
        self._memory_saver = next(
            (cb for cb in model.callbacks.before_loop if hasattr(cb, "peak_memory")), None
        )
        return cast(_MfluxModel, model)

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
            reference.write_bytes(request.image)
            with Image.open(io.BytesIO(request.image)) as source:
                out_w, out_h = output_size(source.width, source.height)

            model = self._model
            if model is None:  # pragma: no cover - released between ensure and run
                raise ProviderError(ErrorKind.INFERENCE, "El motor se descargó inesperadamente.")

            reporter = _StepReporter(progress, is_cancelled, loop)
            self._bridge.reporter = reporter
            try:
                generated = model.generate_image(
                    seed=request.seed,
                    prompt=request.prompt,
                    num_inference_steps=DISTILLED_STEPS,
                    height=out_h,
                    width=out_w,
                    guidance=GUIDANCE,
                    image_paths=[str(reference)],
                )
            except Cancelled:
                pass  # cancellation surfaces through the check below
            except Exception as error:
                if _is_memory_failure(error):
                    asyncio.run_coroutine_threadsafe(self.release(), loop).result()
                raise _normalize(error, while_loading=False) from error
            finally:
                self._bridge.reporter = None

            if reporter.cancelled:
                raise Cancelled

            peak = getattr(self._memory_saver, "peak_memory", None)
            if peak is not None:
                logger.info("Klein edit done; peak MLX memory: %.2f GB", peak / 10**9)

            result = generated.image
            result = ImageOps.exif_transpose(result)
            buffer = io.BytesIO()
            result.convert("RGB").save(buffer, format="PNG")
            return buffer.getvalue(), result.width, result.height


def _validate_parameters(parameters: GenerationParameters) -> None:
    """The distilled engine runs 4 fixed steps; anything else would quietly produce garbage."""
    if parameters.steps != DISTILLED_STEPS:
        raise ProviderError(
            ErrorKind.INVALID_INPUT,
            f"El motor FAST destilado edita con {DISTILLED_STEPS} pasos fijos.",
        )


def _is_memory_failure(error: Exception) -> bool:
    text = str(error).lower()
    return isinstance(error, MemoryError) or any(marker in text for marker in _MEMORY_MARKERS)


def _normalize(error: Exception, *, while_loading: bool) -> ProviderError:
    if _is_memory_failure(error):
        phase = "cargar el modelo" if while_loading else "generar la imagen"
        logger.error("Klein out of memory while trying to %s", phase, exc_info=error)
        return ProviderError(ErrorKind.OUT_OF_MEMORY, f"No hubo memoria suficiente para {phase}.")
    logger.error("Klein inference failed", exc_info=error)
    return ProviderError(ErrorKind.INFERENCE, "El motor FAST falló inesperadamente.")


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
        total = getattr(config, "num_inference_steps", DISTILLED_STEPS)
        asyncio.run_coroutine_threadsafe(
            self._progress.step(self._completed, total), self._loop
        ).result()
