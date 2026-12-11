"""B-23: camera-angle edits, Qwen-Image-Edit-2511 + fal multi-angle LoRA + Lightning (mflux).

Research probe outside the app: does a community camera-angle LoRA give "the same play from
another camera" where FAST and QUALITY fail
(docs/research/benchmarks/2026-12-08-b23-angulos-luz.md)?
Reuses mflux's own qwen-edit CLI pieces (parser, loader, low-RAM callbacks) but loads the model
once for every fixture x angle. Weights live in models/ (git-ignored):

    models/Qwen-Image-Edit-2511                      Qwen/Qwen-Image-Edit-2511 @ 6f3ccc0
    models/Qwen-Image-Edit-2511-Multiple-Angles-LoRA fal/... @ e306622 (mflux-keys.safetensors:
                                                     same weights, keys renamed transformer.* ->
                                                     diffusion_model.* so mflux maps them)
    models/Qwen-Image-Edit-2511-Lightning            lightx2v/... @ 107d238 (8-step bf16)

Run with the backend stopped (two resident models fight for unified memory):
    backend/.venv/bin/python scripts/b23_qwen_angles.py [--dry-run]
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
BENCH = MODELS / "benchmarks/b23"
FIXTURES = ["jugada-1.jpg", "jugada-2.jpg"]
SEED = 42
STEPS = 8
GUIDANCE = 1.0  # Lightning is distilled for CFG 1.0.
ANGLE_LORA = MODELS / "Qwen-Image-Edit-2511-Multiple-Angles-LoRA/mflux-keys.safetensors"
LIGHTNING = (
    MODELS
    / "Qwen-Image-Edit-2511-Lightning"
    / "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors"
)
LIGHTNING_SCALE = "1.0"
DEFAULT_ANGLE_SCALE = "0.9"  # fal card: start at 0.9.

# Closest of the LoRA's 96 poses to the user's +-30 degree request (azimuth comes in 45 steps).
# Prompt format: "<sks> [azimuth] [elevation] [distance]".
ANGLES: dict[str, str] = {
    "left45": "<sks> front-left quarter view eye-level shot",
    "right45": "<sks> front-right quarter view eye-level shot",
    "low30": "<sks> front view low-angle shot",
    "high30": "<sks> front view elevated shot",
}
DISTANCES = {"medium": "medium shot", "closeup": "close-up", "wide": "wide shot"}

# Recipe sweep (--sweep): the first batch zoomed out despite "medium shot" and left two edits of
# jugada-2 unchanged. (fixture, angle, distance, angle LoRA scale)
SWEEP: list[tuple[str, str, str, str]] = [
    ("jugada-1.jpg", "left45", "closeup", "0.9"),
    ("jugada-1.jpg", "right45", "closeup", "0.9"),
    ("jugada-2.jpg", "left45", "closeup", "0.9"),
    ("jugada-2.jpg", "left45", "medium", "1.2"),
    ("jugada-2.jpg", "high30", "medium", "1.2"),
    ("jugada-1.jpg", "left45", "closeup", "1.2"),
]


def prompt_for(angle: str, distance: str) -> str:
    return f"{ANGLES[angle]} {DISTANCES[distance]}"


def output_name(fixture: str, angle: str, distance: str, scale: str, quantize: str) -> str:
    stem = Path(fixture).stem
    if (distance, scale) == ("medium", DEFAULT_ANGLE_SCALE):  # first batch's names
        return f"{stem}-{angle}-q{quantize}"
    return f"{stem}-{angle}-{distance}-s{scale}-q{quantize}"


def patch_modulation_mapping() -> None:
    """mflux 0.24's Qwen LoRA mapping skips the adaLN modulation linears (`img_mod.1`,
    `txt_mod.1` in diffusers; `img_mod_linear`/`txt_mod_linear` in mflux), so 240 of the angle
    LoRA's 1680 keys were dropped and the camera did not move. Add them for this process only."""
    from mflux.models.common.lora.mapping.lora_mapping import LoRATarget
    from mflux.models.qwen.weights.qwen_lora_mapping import QwenLoRAMapping

    original = QwenLoRAMapping.get_mapping

    def get_mapping() -> list[LoRATarget]:
        targets = list(original())
        for stream in ("img", "txt"):
            targets.append(
                LoRATarget(
                    model_path=f"transformer_blocks.{{block}}.{stream}_mod_linear",
                    possible_up_patterns=[
                        f"diffusion_model.transformer_blocks.{{block}}.{stream}_mod.1.lora_B.weight"
                    ],
                    possible_down_patterns=[
                        f"diffusion_model.transformer_blocks.{{block}}.{stream}_mod.1.lora_A.weight"
                    ],
                    possible_alpha_patterns=[],
                )
            )
        return targets

    QwenLoRAMapping.get_mapping = staticmethod(get_mapping)  # type: ignore[method-assign]


def run_one(
    fixture: str, angle: str, distance: str, scale: str, quantize: str, out_dir: Path
) -> None:
    """One edit in this process: mflux's low-RAM mode frees the text encoder after a
    generation, so the model cannot be reused for the next one."""
    from mflux.callbacks.callback_manager import CallbackManager
    from mflux.models.qwen.cli.qwen_image_edit_generate import QwenImageEditCommand, build_parser

    patch_modulation_mapping()
    # mflux's parser takes no argv parameter: it reads sys.argv.
    sys.argv = [
        "mflux-generate-qwen-edit",
        "--model", str(MODELS / "Qwen-Image-Edit-2511"),
        "--base-model", "qwen-image-edit-2511",
        "--quantize", quantize,
        "--low-ram",
        "--mlx-cache-limit-gb", "2",
        "--lora-paths", str(LIGHTNING), str(ANGLE_LORA),
        "--lora-scales", LIGHTNING_SCALE, scale,
        "--steps", str(STEPS),
        "--guidance", str(GUIDANCE),
        "--seed", str(SEED),
        "--image-paths", str(BENCH / "fixtures" / fixture),
        "--prompt", prompt_for(angle, distance),
    ]  # fmt: skip
    cli = build_parser().parse_args()
    model = QwenImageEditCommand.load(cli)
    memory_saver = CallbackManager.register_callbacks(
        args=cli, model=model, latent_creator=QwenImageEditCommand.latent_creator
    )
    image = QwenImageEditCommand.generate(model, cli, SEED, prompt_for(angle, distance))
    image.save(path=out_dir / f"{output_name(fixture, angle, distance, scale, quantize)}.png")
    if memory_saver:
        print(memory_saver.memory_stats())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default=str(BENCH / "qwen"))
    parser.add_argument("--quantize", default="4")
    parser.add_argument("--only", help="substring of '<fixture-stem>-<angle>' to run")
    parser.add_argument("--sweep", action="store_true", help="run the recipe sweep (SWEEP)")
    parser.add_argument(
        "--train",
        action="store_true",
        help="one left45 pair per training photo in fixtures/train/ (the LoRA's targets)",
    )
    parser.add_argument("--one", nargs=4, help=argparse.SUPPRESS)  # fixture angle distance scale
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if args.one:
        run_one(*args.one, quantize=args.quantize, out_dir=out_dir)
        return 0

    grid = [(f, a, "medium", DEFAULT_ANGLE_SCALE) for f in FIXTURES for a in ANGLES]
    if args.train:
        train_dir = BENCH / "fixtures" / "train"
        grid = [
            (f"train/{p.name}", "left45", "medium", DEFAULT_ANGLE_SCALE)
            for p in sorted(train_dir.glob("p*.jpg"))
        ]
    plan = [
        v
        for v in (SWEEP if args.sweep else grid)
        if not args.only or args.only in output_name(*v, args.quantize)
    ]
    print(f"B-23 qwen: {len(plan)} edits, q{args.quantize}, {STEPS} steps, seed {SEED}")
    print(f"results in {out_dir}")
    for fixture, angle, distance, scale in plan:
        print(f"  {fixture:14s} scale {scale}  {prompt_for(angle, distance)}")
    if args.dry_run:
        return 0
    weights = (ANGLE_LORA, LIGHTNING, MODELS / "Qwen-Image-Edit-2511")
    missing = [p for p in weights if not p.exists()]
    if missing:
        print(f"Missing weights: {missing}", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[dict] = []
    summary = out_dir / "results.json"
    if summary.exists():
        results = json.loads(summary.read_text())
    for fixture, angle, distance, scale in plan:
        name = output_name(fixture, angle, distance, scale, args.quantize)
        if (out_dir / f"{name}.png").exists():
            print(f"[{name}] already done, skipped", flush=True)
            continue
        print(f"[{name}] {prompt_for(angle, distance)}", flush=True)
        t0 = time.monotonic()
        command = [sys.executable, __file__, "--one", fixture, angle, distance, scale,
                   "--quantize", args.quantize, "--out-dir", str(out_dir)]  # fmt: skip
        code = subprocess.run(command, check=False).returncode
        seconds = round(time.monotonic() - t0, 1)
        status = "completed" if code == 0 else f"exit {code}"
        results.append({"name": name, "fixture": fixture, "angle": angle, "distance": distance,
                        "angle_scale": scale, "prompt": prompt_for(angle, distance),
                        "status": status, "seconds": seconds})  # fmt: skip
        print(f"    -> {name}.png {status} in {seconds} s (load included)", flush=True)
        summary.write_text(json.dumps(results, indent=2))

    print(f"Summary: {summary}")
    return 0 if all(r["status"] == "completed" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
