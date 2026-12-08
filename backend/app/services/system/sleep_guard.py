"""Keeps macOS awake while jobs are running (B-22).

System sleep freezes the whole process: an edit or a training run stops mid-step and resumes on
wake (B-21: an edit stalled for 86 min while the Mac slept on battery). While the job queue has
work, the backend holds an idle-sleep assertion through `caffeinate -i -w <pid>`:

- `-i` prevents idle system sleep (the display may still sleep). It does not stop sleep when the
  lid is closed without an external display and power; nothing in user space can.
- `-w <pid>` ties the assertion to the backend: if the backend dies, caffeinate exits too, so the
  Mac is never left awake by an orphan.
"""

import logging
import os
import shutil
import subprocess
import sys
from typing import Protocol

logger = logging.getLogger(__name__)

CAFFEINATE = "/usr/bin/caffeinate"


class SleepGuard(Protocol):
    """Both calls are idempotent and never raise: losing the guard must not fail a job."""

    def hold(self) -> None: ...

    def release(self) -> None: ...


class NullSleepGuard:
    """No-op: disabled by configuration, not macOS, or caffeinate missing."""

    def hold(self) -> None:
        pass

    def release(self) -> None:
        pass


class CaffeinateSleepGuard:
    def __init__(self, executable: str = CAFFEINATE) -> None:
        self._executable = executable
        self._process: subprocess.Popen[bytes] | None = None

    @property
    def holding(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def hold(self) -> None:
        if self.holding:
            return
        try:
            self._process = subprocess.Popen(
                [self._executable, "-i", "-w", str(os.getpid())],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            logger.warning("Could not start caffeinate; the Mac may sleep during jobs")
            self._process = None

    def release(self) -> None:
        process, self._process = self._process, None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def make_sleep_guard(enabled: bool) -> SleepGuard:
    if enabled and sys.platform == "darwin" and shutil.which(CAFFEINATE):
        return CaffeinateSleepGuard()
    return NullSleepGuard()
