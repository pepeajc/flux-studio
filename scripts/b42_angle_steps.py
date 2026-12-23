"""B-42: intermediate camera angles (15/30 degrees) and a faster angle recipe, outside the app.

The fal LoRA only knows azimuths every 45 degrees. Two ways to reach the ones in between
(deg, blend; neither works, see annex 4 of the B-23 report) and more trained poses (pose):

- deg:   write the degrees in the prompt instead of the trained azimuth descriptor.
- pose:  other poses the LoRA was trained on (no intermediate angle).
- blend: mix the noise predicted for the two neighbouring trained poses (front view and
         front-left quarter view). mflux already predicts two noises per step, so the front view
         goes in as `negative_prompt` and `guidance` is the weight of the 45 degree pose.

Speed: with guidance 1.0 the negative prediction cancels out
(neg + 1.0 * (pos - neg) == pos), but mflux still computes it. `control` repeats the B-23
benchmark image without it, to compare pixels and time.

Same recipe as app/services/inference/qwen_angles.py. One process per image (low RAM frees the
weights). Finished images are skipped, so an interrupted run can be repeated. Do not run app
edits meanwhile:
    caffeinate -i backend/.venv/bin/python scripts/b42_angle_steps.py [--dry-run]
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
BENCH = ROOT / "models/benchmarks"
FIXTURE = BENCH / "b23/fixtures/jugada-1.jpg"
REFERENCE = BENCH / "b23/qwen/jugada-1-left45-q4.png"  # both predictions, 777.7 s
OUT = BENCH / "b42"
SEED = 42
MIN_BATTERY = 20

LEFT45 = "<sks> front-left quarter view eye-level shot medium shot"
FRONT = "<sks> front view eye-level shot medium shot"


class Case(NamedTuple):
    prompt: str
    blend: float | None = None  # weight of `prompt` against FRONT; None = single prediction


CASES: dict[str, Case] = {
    "control-left45": Case(LEFT45),
    "deg-left30": Case("<sks> front-left 30 degree view eye-level shot medium shot"),
    "deg-left15": Case("<sks> front-left 15 degree view eye-level shot medium shot"),
    "blend-left30": Case(LEFT45, blend=30 / 45),
    "blend-left15": Case(LEFT45, blend=15 / 45),
    # Trained poses the app does not offer yet.
    "pose-left45-low30": Case("<sks> front-left quarter view low-angle shot medium shot"),
    "pose-right45-low30": Case("<sks> front-right quarter view low-angle shot medium shot"),
    "pose-left45-high30": Case("<sks> front-left quarter view elevated shot medium shot"),
    "pose-right45-high30": Case("<sks> front-right quarter view elevated shot medium shot"),
    "pose-high60": Case("<sks> front view high-angle shot medium shot"),
}


def run_one(name: str) -> None:
    import mlx.core as mx
    from mflux.callbacks.instances.memory_saver import MemorySaver
    from mflux.models.common.config import ModelConfig
    from mflux.models.qwen.variants.edit.qwen_image_edit import QwenImageEdit
    from mflux.models.qwen.variants.txt2img.qwen_image import QwenImage
    from PIL import Image

    from app.core.config import Settings
    from app.services.inference.qwen_angles import (
        LIGHTNING_SCALE,
        STEPS,
        output_size,
        patch_modulation_mapping,
    )

    case = CASES[name]
    settings = Settings(_env_file=None)
    patch_modulation_mapping()
    if case.blend is None:
        # MLX is lazy: a negative prediction nobody reads is never evaluated.
        QwenImage.compute_guided_noise = staticmethod(lambda noise, _negative, _guidance: noise)

    def under_root(path: Path) -> str:
        return str(path if path.is_absolute() else (ROOT / "backend" / path).resolve())

    model = QwenImageEdit(
        model_config=ModelConfig.qwen_image_edit_2511(),
        quantize=settings.qwen_angles_quantize,
        model_path=under_root(settings.qwen_angles_model_dir),
        lora_paths=[
            under_root(settings.qwen_angles_lightning_path),
            under_root(settings.qwen_angles_lora_path),
        ],
        lora_scales=[LIGHTNING_SCALE, settings.qwen_angles_lora_scale],
    )
    model.callbacks.register(
        MemorySaver(
            model=model,
            keep_transformer=False,
            keep_text_encoder=False,
            cache_limit_bytes=int(settings.qwen_angles_mlx_cache_limit_gb * 10**9),
            num_seeds=1,
        )
    )
    with Image.open(FIXTURE) as source:
        width, height = output_size(*source.size)
    image = model.generate_image(
        seed=SEED,
        prompt=case.prompt,
        image_paths=[str(FIXTURE)],
        num_inference_steps=STEPS,
        height=height,
        width=width,
        guidance=1.0 if case.blend is None else case.blend,
        scheduler="linear",
        negative_prompt="" if case.blend is None else FRONT,
    )
    image.image.convert("RGB").save(OUT / f"{name}.png")
    print(f"peak MLX {mx.get_peak_memory() / 10**9:.1f} GB", flush=True)


def battery_low() -> bool:
    text = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
    level = re.search(r"(\d+)%", text)
    return "Battery Power" in text and level is not None and int(level[1]) < MIN_BATTERY


def pixel_difference(first: Path, second: Path) -> float:
    """Mean absolute difference per channel, 0-255."""
    from PIL import Image, ImageChops, ImageStat

    with Image.open(first) as a, Image.open(second) as b:
        difference = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    return round(sum(ImageStat.Stat(difference).mean) / 3, 3)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--one", choices=CASES, help=argparse.SUPPRESS)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.one:
        run_one(args.one)
        return 0
    if args.dry_run:
        for name, case in CASES.items():
            print(name, case)
        return 0

    OUT.mkdir(parents=True, exist_ok=True)
    summary = OUT / "results.json"
    results = json.loads(summary.read_text()) if summary.exists() else {}
    for name in CASES:
        target = OUT / f"{name}.png"
        if target.exists():
            print(f"[{name}] already done", flush=True)
            continue
        if battery_low():
            print(f"Stopped: battery under {MIN_BATTERY}%. Plug in and run again.", flush=True)
            return 3
        print(f"[{name}] started", flush=True)
        start = time.monotonic()
        code = subprocess.run([sys.executable, __file__, "--one", name]).returncode
        seconds = round(time.monotonic() - start, 1)
        results[name] = {"exit": code, "seconds": seconds, **CASES[name]._asdict()}
        if code == 0 and name.startswith("control"):
            results[name]["difference_vs_b23"] = pixel_difference(target, REFERENCE)
        summary.write_text(json.dumps(results, indent=2))
        print(f"[{name}] {results[name]}", flush=True)
        if code != 0:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
