"""Subprocess entry for training jobs: runs mflux's `TrainingRunner` with a progress protocol.

The API process starts this module with `python -m app.services.training_runner --config …`.
Keeping mflux/MLX out of the API process isolates training failures (an allocation crash or
Metal abort only kills this process) and frees every byte of model memory when it exits.

stdout protocol: one JSON object per line, nothing else on stdout.

- {"type": "progress", "step": N, "total": M}   after every training step
- {"type": "done", "checkpoint": PATH, "step": N}            on completion (exit 0)
- {"type": "cancelled", "checkpoint": PATH, "step": N}       cancelled (exit 3); mflux saved a
                                               resumable checkpoint before stopping
- {"type": "error", "kind": KIND, "message": MSG}            on failure (exit 1), with KIND one
                                               of out_of_memory | invalid_input | inference

Cancellation: SIGTERM/SIGINT set a flag; the patched tqdm raises mflux's StopTrainingException
at the next step boundary, which makes mflux save a checkpoint before exiting.

Only standard library and mflux imports here: this runs in the subprocess with no app context.
"""

import argparse
import json
import signal
import sys
from pathlib import Path

_CANCEL_REQUESTED = False

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_BAD_USAGE = 2
EXIT_CANCELLED = 3

# Allocation failures look like this in MLX/Metal; anything else is a plain inference error.
_MEMORY_MARKERS = ("memory", "allocat")


def _emit(payload: dict[str, object]) -> None:
    print(json.dumps(payload, separators=(",", ":")), flush=True)


def _request_cancel(signum: int, frame: object) -> None:
    del signum, frame
    global _CANCEL_REQUESTED
    _CANCEL_REQUESTED = True


def _is_memory_failure(error: BaseException) -> bool:
    text = str(error).lower()
    return isinstance(error, MemoryError) or any(marker in text for marker in _MEMORY_MARKERS)


def _classify(error: BaseException) -> str:
    if _is_memory_failure(error):
        return "out_of_memory"
    if isinstance(error, ValueError):
        return "invalid_input"
    return "inference"


def _candidate_output_dirs(output_path: Path) -> list[Path]:
    """mflux appends a timestamp to the configured output_path on fresh runs
    (`<output_path>_YYYYMMDD_HHMMSS`); a resume reuses the directory as-is. So the
    checkpoints can live in the configured dir or in one of its suffixed siblings."""
    dirs = [output_path]
    if output_path.parent.is_dir():
        dirs.extend(sorted(output_path.parent.glob(output_path.name + "_*")))
    return dirs


def _latest_checkpoint(output_path: Path) -> tuple[int, Path] | None:
    """The checkpoint with the highest step number across the candidate output dirs."""
    best: tuple[int, Path] | None = None
    for base in _candidate_output_dirs(output_path):
        checkpoints = base / "checkpoints"
        if not checkpoints.is_dir():
            continue
        for entry in checkpoints.glob("*_checkpoint.zip"):
            stem = entry.name.split("_", 1)[0]
            if stem.isdigit():
                step = int(stem)
                if best is None or step > best[0]:
                    best = (step, entry)
    return best


def _output_path_from_config(config_path: Path) -> Path:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    return Path(str(config["checkpoint"]["output_path"]))


def _output_path_from_resume(resume_path: Path) -> Path:
    # Resume checkpoints live at <output_path>/checkpoints/NNNNNNN_checkpoint.zip.
    return resume_path.parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Flux Studio training subprocess (mflux-train).")
    parser.add_argument("--config", type=Path, help="Training config JSON.")
    parser.add_argument("--resume", type=Path, help="Checkpoint zip to resume from.")
    args = parser.parse_args(argv)
    if bool(args.config) == bool(args.resume):
        parser.error("Provide exactly one of --config or --resume.")
        return EXIT_BAD_USAGE

    signal.signal(signal.SIGTERM, _request_cancel)
    signal.signal(signal.SIGINT, _request_cancel)

    # Patch the trainer's tqdm so every loop iteration reports progress and honors the cancel
    # flag. mflux builds its own tqdm over the training iterator; this is the only hook.
    from mflux.models.common.training import trainer as trainer_module
    from mflux.models.common.training.runner import TrainingRunner
    from mflux.utils.exceptions import StopTrainingException
    from tqdm import tqdm

    class ProgressTqdm(tqdm):  # type: ignore[type-arg]
        def update(self, n: float | int | None = 1) -> bool:
            if _CANCEL_REQUESTED:
                raise StopTrainingException
            result: bool = bool(super().update(n))
            _emit({"type": "progress", "step": self.n, "total": self.total})
            return result

    trainer_module.tqdm = ProgressTqdm

    config_path = Path(args.config) if args.config is not None else None
    resume_path = Path(args.resume) if args.resume is not None else None
    if config_path is not None and not config_path.is_file():
        _emit({"type": "error", "kind": "invalid_input", "message": "Config file not found."})
        return EXIT_BAD_USAGE
    if resume_path is not None and not resume_path.is_file():
        _emit({"type": "error", "kind": "invalid_input", "message": "Checkpoint not found."})
        return EXIT_BAD_USAGE
    output_path = (
        _output_path_from_config(config_path)
        if config_path is not None
        else _output_path_from_resume(resume_path)  # type: ignore[arg-type]
    )

    try:
        TrainingRunner.train(
            config_path=str(config_path) if config_path is not None else None,
            resume_path=str(resume_path) if resume_path is not None else None,
        )
    except StopTrainingException:
        checkpoint = _latest_checkpoint(output_path)
        _emit(
            {
                "type": "cancelled",
                "checkpoint": str(checkpoint[1]) if checkpoint else None,
                "step": checkpoint[0] if checkpoint else None,
            }
        )
        return EXIT_CANCELLED
    except Exception as error:
        _emit({"type": "error", "kind": _classify(error), "message": str(error)})
        return EXIT_ERROR
    checkpoint = _latest_checkpoint(output_path)
    _emit(
        {
            "type": "done",
            "checkpoint": str(checkpoint[1]) if checkpoint else None,
            "step": checkpoint[0] if checkpoint else None,
        }
    )
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
