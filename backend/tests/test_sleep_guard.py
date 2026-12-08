import os
import shutil
import sys
import time
from pathlib import Path

import pytest

from app.services.system.sleep_guard import (
    CaffeinateSleepGuard,
    NullSleepGuard,
    make_sleep_guard,
)


@pytest.fixture
def fake_caffeinate(tmp_path: Path) -> Path:
    """Stand-in for /usr/bin/caffeinate: records its arguments and stays alive."""
    script = tmp_path / "caffeinate"
    args_file = tmp_path / "args.txt"
    script.write_text(f'#!/bin/sh\necho "$@" > "{args_file}"\nexec sleep 30\n')
    script.chmod(0o755)
    return script


def test_hold_starts_caffeinate_tied_to_the_backend(fake_caffeinate: Path) -> None:
    guard = CaffeinateSleepGuard(str(fake_caffeinate))

    guard.hold()
    try:
        assert guard.holding
        args_file = fake_caffeinate.parent / "args.txt"
        for _ in range(100):
            if args_file.exists() and args_file.read_text().strip():
                break
            time.sleep(0.01)
        assert args_file.read_text().split() == ["-i", "-w", str(os.getpid())]
    finally:
        guard.release()

    assert not guard.holding


def test_hold_is_idempotent(fake_caffeinate: Path) -> None:
    guard = CaffeinateSleepGuard(str(fake_caffeinate))

    guard.hold()
    first = guard._process
    guard.hold()
    try:
        assert guard._process is first
    finally:
        guard.release()


def test_release_without_hold_is_a_no_op(fake_caffeinate: Path) -> None:
    guard = CaffeinateSleepGuard(str(fake_caffeinate))

    guard.release()
    guard.release()

    assert not guard.holding


def test_a_missing_executable_never_raises(tmp_path: Path) -> None:
    guard = CaffeinateSleepGuard(str(tmp_path / "missing"))

    guard.hold()
    guard.release()

    assert not guard.holding


def test_make_sleep_guard_respects_the_setting() -> None:
    assert isinstance(make_sleep_guard(False), NullSleepGuard)


def test_make_sleep_guard_is_a_no_op_off_macos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")

    assert isinstance(make_sleep_guard(True), NullSleepGuard)


def test_make_sleep_guard_uses_caffeinate_on_macos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(shutil, "which", lambda _: "/usr/bin/caffeinate")

    assert isinstance(make_sleep_guard(True), CaffeinateSleepGuard)
