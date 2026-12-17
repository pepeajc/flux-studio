"""Batch of matchup images (B-38): every pair of the chosen teams, rendered in a background
thread into a temporary ZIP, with progress to poll.

Nothing is persisted (ADR 0016): the ZIP lives in the system temp folder until it is downloaded
and discarded, replaced by the next batch, or the app stops. One batch at a time is kept.
"""

import itertools
import logging
import tempfile
import threading
import uuid
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.core.errors import AppError, ConflictError
from app.services.pronosticos.catalog import Team
from app.services.pronosticos.renderer import TextOverlay, matchup_filename, render_matchup

logger = logging.getLogger(__name__)


class BatchStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass(slots=True)
class PronosticoBatch:
    id: str
    total: int
    done: int = 0
    status: BatchStatus = BatchStatus.RUNNING
    error: str | None = None
    zip_path: Path | None = None


def pairs_of(teams: Sequence[Team], *, both_orders: bool = False) -> list[tuple[Team, Team]]:
    """Every pair once (A-B), or in both home/away orders (A-B and B-A) with `both_orders`."""
    if both_orders:
        return list(itertools.permutations(teams, 2))
    return list(itertools.combinations(teams, 2))


class PronosticoBatchManager:
    def __init__(self, temp_dir: Path | None = None) -> None:
        self._temp_dir = temp_dir
        self._lock = threading.Lock()
        self._current: PronosticoBatch | None = None
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None

    def start(
        self,
        teams: Sequence[Team],
        aspect: str,
        split: str,
        logos_dir: Path,
        *,
        gradient: bool = False,
        both_orders: bool = False,
        overlay: TextOverlay | None = None,
    ) -> PronosticoBatch:
        """Starts a batch. Fails with 409 while another one is still running."""
        pairs = pairs_of(teams, both_orders=both_orders)
        with self._lock:
            if self._current is not None and self._current.status is BatchStatus.RUNNING:
                raise ConflictError("Ya hay un lote en marcha.")
            self._discard_locked()
            batch = PronosticoBatch(id=uuid.uuid4().hex, total=len(pairs))
            self._current = batch
            self._cancel = threading.Event()
            cancel = self._cancel
        thread = threading.Thread(
            target=self._run,
            args=(batch, pairs, aspect, split, logos_dir, cancel, gradient, overlay),
            name="pronostico-batch",
            daemon=True,
        )
        self._thread = thread
        thread.start()
        return self._snapshot(batch)

    def get(self, batch_id: str) -> PronosticoBatch | None:
        with self._lock:
            batch = self._current
            return self._snapshot(batch) if batch is not None and batch.id == batch_id else None

    def discard(self, batch_id: str) -> bool:
        """Cancels the batch if it runs and removes its ZIP. False if it does not exist."""
        with self._lock:
            if self._current is None or self._current.id != batch_id:
                return False
            self._cancel.set()
            if self._current.status is BatchStatus.RUNNING:
                return True  # the thread notices, marks it cancelled and drops the file
            self._discard_locked()
            return True

    def close(self) -> None:
        """Stops the running batch and removes any temporary file (app shutdown)."""
        with self._lock:
            self._cancel.set()
            thread = self._thread
        if thread is not None:
            thread.join(timeout=10)
        with self._lock:
            self._discard_locked()

    @staticmethod
    def _snapshot(batch: PronosticoBatch) -> PronosticoBatch:
        return PronosticoBatch(
            id=batch.id,
            total=batch.total,
            done=batch.done,
            status=batch.status,
            error=batch.error,
            zip_path=batch.zip_path,
        )

    def _discard_locked(self) -> None:
        batch, self._current = self._current, None
        if batch is not None and batch.zip_path is not None:
            batch.zip_path.unlink(missing_ok=True)

    def _run(
        self,
        batch: PronosticoBatch,
        pairs: list[tuple[Team, Team]],
        aspect: str,
        split: str,
        logos_dir: Path,
        cancel: threading.Event,
        gradient: bool,
        overlay: TextOverlay | None,
    ) -> None:
        directory = self._temp_dir or Path(tempfile.gettempdir()) / "flux-studio-pronosticos"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{batch.id}.zip"
        status, error = BatchStatus.COMPLETED, None
        try:
            # PNGs are already compressed: storing them keeps the build quick.
            with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
                for left, right in pairs:
                    if cancel.is_set():
                        status = BatchStatus.CANCELLED
                        break
                    png = render_matchup(
                        left,
                        right,
                        aspect,
                        logos_dir,
                        split=split,
                        gradient=gradient,
                        overlay=overlay,
                    )
                    archive.writestr(matchup_filename(left, right, aspect), png)
                    with self._lock:
                        batch.done += 1
        except AppError as exc:
            status, error = BatchStatus.FAILED, exc.message
        except Exception:  # a worker thread must never die silently
            logger.exception("Pronóstico batch failed")
            status, error = BatchStatus.FAILED, "No se pudo generar el lote."
        with self._lock:
            if status is BatchStatus.COMPLETED:
                batch.zip_path = path
            else:
                path.unlink(missing_ok=True)
            batch.status, batch.error = status, error
