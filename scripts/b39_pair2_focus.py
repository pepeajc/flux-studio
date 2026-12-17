"""B-39: why the palette of pair 2 (indigo) stays at ~15.8 against the hand-retouched photo.

Measures, on the user's original/retouched pairs, (1) the best a gradient map plus blend can do
(a free 256-entry gradient per blend opacity) and (2) what a spotlight on top of the current
palette gets. Run from `backend/` so the app is importable:

    uv run python ../scripts/b39_pair2_focus.py ~/Desktop/baloncesto/retocadas

Photos are read at 310 px wide to keep the search quick; errors are mean absolute differences
over 255. Nothing is written.
"""

import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from app.services.effects.gradient_map import Focus, apply_gradient_map, find_palette

PALETTES = {
    1: "ambar",
    2: "indigo",
    3: "magenta",
    4: "violeta-oro",
    5: "naranja-azul",
    6: "azul-oro",
}
WIDTH = 310


def load(folder: Path, index: int) -> tuple[Image.Image, np.ndarray]:
    original = ImageOps.exif_transpose(Image.open(folder / f"original-{index}.jpg")).convert("RGB")
    edited = ImageOps.exif_transpose(Image.open(folder / f"retocada-{index}.jpg")).convert("RGB")
    size = (WIDTH, round(original.height * WIDTH / original.width))
    return original.resize(size), np.asarray(edited.resize(size)).astype(float)


def error(original: Image.Image, target: np.ndarray, palette_id: str, foci: list[Focus]) -> float:
    palette = find_palette(palette_id)
    assert palette is not None
    buffer = io.BytesIO()
    original.save(buffer, "PNG")
    png = apply_gradient_map(buffer.getvalue(), palette.stops, palette.intensity, foci)
    out = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(float)
    return float(abs(out - target).mean())


def best_free_gradient(original: Image.Image, target: np.ndarray) -> tuple[float, float]:
    """Lower bound of any gradient map blended over the photo: (error, blend opacity)."""
    photo = np.asarray(original).astype(float)
    level = np.asarray(original.convert("L")).astype(int)
    best = (float("inf"), 0.0)
    for opacity in np.arange(0.3, 1.01, 0.05):
        wanted = (target - (1 - opacity) * photo) / opacity
        gradient = np.zeros((256, 3))
        for value in range(256):
            mask = level == value
            if mask.any():
                gradient[value] = wanted[mask].mean(0)
        predicted = (1 - opacity) * photo + opacity * np.clip(gradient[level], 0, 255)
        best = min(best, (float(abs(predicted - target).mean()), float(opacity)))
    return best


def main(folder: Path) -> None:
    for index, palette_id in PALETTES.items():
        original, target = load(folder, index)
        print(f"pair {index} ({palette_id}): palette {error(original, target, palette_id, []):.2f}")
        floor, opacity = best_free_gradient(original, target)
        print(f"   best free gradient: {floor:.2f} at opacity {opacity:.2f}")
    original, target = load(folder, 2)
    results = sorted(
        (error(original, target, "indigo", [Focus(x, y, size, strength)]), x, y, size, strength)
        for x in (0.40, 0.44, 0.48, 0.52)
        for y in (0.12, 0.18, 0.24, 0.30)
        for size in (0.08, 0.11, 0.14, 0.17, 0.2)
        for strength in (0.67, 0.85, 1.0)
    )
    print("pair 2 with one spotlight (error, x, y, size, strength):", results[:3])


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
