"""B-24: build the watercolor txt2img dataset in the app and (optionally) launch its training.

Images come from `b24_style.py` (models/benchmarks/b24/illustrations/). The adapter is trained
on Klein Base (the trainable base) and later tried on FAST, the distilled model.

Usage (backend running):
    backend/.venv/bin/python scripts/b24_build_lora.py            # create the dataset only
    backend/.venv/bin/python scripts/b24_build_lora.py --train    # ...and queue the training
"""

import argparse
import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "models/benchmarks/b24"
API = "http://127.0.0.1:8000/api/v1"
DATASET_NAME = "Acuarela baloncesto (B-24)"
CAPTION = (
    "A watercolor illustration of a basketball game: players in action on the court, soft "
    "translucent washes, loose brush strokes and visible paper texture."
)
BASE = "flux2-klein-base-4b"
EPOCHS = 10  # 27 images x 10 epochs = 270 steps
MAX_RESOLUTION = 512


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", action="store_true")
    parser.add_argument("--dataset-id", help="reuse an existing dataset (with --train)")
    args = parser.parse_args()

    with httpx.Client(base_url=API, timeout=120) as client:
        if args.dataset_id:
            dataset_id = args.dataset_id
        else:
            dataset_id = (
                client.post("/datasets", json={"name": DATASET_NAME, "mode": "txt2img"})
                .raise_for_status()
                .json()["id"]
            )
            print(f"dataset {dataset_id}")
            for image in sorted((BENCH / "illustrations").glob("*.png")):
                client.post(
                    f"/datasets/{dataset_id}/items",
                    files={"image": (image.name, image.read_bytes(), "image/png")},
                    data={"caption": CAPTION},
                ).raise_for_status()
                print(f"  item {image.stem} ok")
        if args.train:
            run = (
                client.post(
                    "/trainings",
                    json={
                        "dataset_id": dataset_id,
                        "base_model": BASE,
                        "num_epochs": EPOCHS,
                        "max_resolution": MAX_RESOLUTION,
                    },
                )
                .raise_for_status()
                .json()
            )
            (BENCH / "lora-run.json").write_text(json.dumps(run, indent=2, ensure_ascii=False))
            print(f"training run {run.get('id')} queued")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
