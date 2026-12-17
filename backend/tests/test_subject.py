"""Main-subject mask for the colour effect: caching and the cases where there is nobody."""

import io

import pytest
from PIL import Image

from app.services.effects import subject
from tests.images import image_bytes


@pytest.fixture(autouse=True)
def _clean_cache() -> None:
    subject._cache.clear()


def test_the_mask_of_the_same_photo_is_computed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    mask = Image.new("L", (4, 4), 255)

    def fake(data: bytes) -> Image.Image:
        calls.append(len(data))
        return mask

    monkeypatch.setattr(subject, "_segment", fake)
    data = image_bytes()

    assert subject.main_subject_mask(data) is mask
    assert subject.main_subject_mask(data) is mask
    assert len(calls) == 1


def test_the_cache_keeps_only_the_latest_photos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subject, "_segment", lambda data: None)
    for shade in range(subject.CACHE_SIZE + 3):
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), (shade, 0, 0)).save(buffer, format="PNG")
        subject.main_subject_mask(buffer.getvalue())

    assert len(subject._cache) == subject.CACHE_SIZE


def test_a_segmentation_failure_means_no_mask(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(data: bytes) -> Image.Image:
        raise RuntimeError("Vision falló")

    monkeypatch.setattr(subject, "_segment", boom)

    assert subject.main_subject_mask(image_bytes()) is None


def test_a_photo_with_nobody_has_no_mask() -> None:
    buffer = io.BytesIO()
    Image.new("RGB", (160, 120), (200, 200, 200)).save(buffer, format="PNG")

    # A flat grey picture has no subject (and without Vision there is none either).
    assert subject.main_subject_mask(buffer.getvalue()) is None
