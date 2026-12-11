"""B-23: build the camera-angle dataset in the app and launch its LoRA training.

Input pairs come from `b23_qwen_angles.py --train` (Qwen-Image-Edit-2511 + fal angle LoRA):
    models/benchmarks/b23/fixtures/train/pNN.jpg     source photo  -> dataset CONTEXT
    models/benchmarks/b23/pairs/pNN-left45-q4.png    same play, camera 45 deg left -> TARGET

Goes through the running backend (`make start`), so the dataset and the run are the same ones
the LoRA Studio creates and the adapter is registered with its base and revision.

Usage (backend running, Qwen generation finished):
    backend/.venv/bin/python scripts/b23_build_lora.py --keep p01,p02,...   # review first
    backend/.venv/bin/python scripts/b23_build_lora.py --all               # every pair
    --dry-run  prints the plan and checks that every pair exists
"""

import argparse
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "models/benchmarks/b23"
SOURCES = BENCH / "fixtures/train"
PAIRS = BENCH / "pairs"
API = "http://127.0.0.1:8000/api/v1"

DATASET_NAME = "Ángulo +45° izquierda (Qwen, B-23)"
CAPTION = (
    "Show the same moment of the basketball play from a camera moved 45 degrees to the left, "
    "eye-level, medium shot. Keep the same players, poses, jerseys, ball and arena lighting."
)
BASE = "flux2-klein-base-4b"  # the only trainable edit base (ADR 0011)
# 11 pairs x 27 epochs = ~300 steps, the recipe measured on the M4 (~2.5 h at 512 px).
EPOCHS = 27
MAX_RESOLUTION = 512


def pair_for(stem: str) -> Path:
    return PAIRS / f"{stem}-left45-q4.png"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--keep", help="comma-separated ids to use, e.g. p01,p02")
    group.add_argument("--all", action="store_true", help="every pair in the pairs folder")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--url", default=API)
    args = parser.parse_args()

    stems = sorted(p.name[:3] for p in SOURCES.glob("p*.jpg"))
    chosen = stems if args.all else [s.strip() for s in args.keep.split(",") if s.strip()]
    unknown = [s for s in chosen if s not in stems]
    if unknown:
        print(f"Unknown ids: {unknown}", file=sys.stderr)
        return 2
    missing = [s for s in chosen if not pair_for(s).exists()]
    print(f"{len(chosen)} items, {EPOCHS} epochs = {len(chosen) * EPOCHS} steps, base {BASE}")
    print(f"caption: {CAPTION}")
    if missing:
        print(f"Missing pairs: {missing}", file=sys.stderr)
        return 2
    if args.dry_run:
        print("ok:", ", ".join(chosen))
        return 0

    with httpx.Client(base_url=args.url, timeout=120) as client:
        dataset = (
            client.post("/datasets", json={"name": DATASET_NAME, "mode": "edit"})
            .raise_for_status()
            .json()
        )
        print(f"dataset {dataset['id']}")
        for stem in chosen:
            source = SOURCES / f"{stem}.jpg"
            target = pair_for(stem)
            response = client.post(
                f"/datasets/{dataset['id']}/items",
                files={
                    "image": (target.name, target.read_bytes(), "image/png"),
                    "context": (source.name, source.read_bytes(), "image/jpeg"),
                },
                data={"caption": CAPTION},
            )
            response.raise_for_status()
            print(f"  item {stem} ok")

        run = (
            client.post(
                "/trainings",
                json={
                    "dataset_id": dataset["id"],
                    "base_model": BASE,
                    "num_epochs": EPOCHS,
                    "max_resolution": MAX_RESOLUTION,
                },
            )
            .raise_for_status()
            .json()
        )
        record = BENCH / "lora-angle-run.json"
        record.write_text(json.dumps(run, indent=2, ensure_ascii=False))
        print(f"training run {run.get('id')} queued (job {run.get('job', {}).get('id')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
