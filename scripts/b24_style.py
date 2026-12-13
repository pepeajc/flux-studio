"""B-24: does a LoRA trained on Klein Base transfer to FAST (the distilled model)?

Step 1 (this script): turn local photos into watercolor illustrations with QUALITY, so there is
a dataset with one unmistakable visual effect. Run the backend first (`make start`). Fixtures
live in models/benchmarks/b24/fixtures/ (git-ignored: third-party photos used only locally).

Usage:
    uv run scripts/b24_style.py                 # every fixture not yet illustrated
    uv run scripts/b24_style.py --only s01,s02  # just these
"""

import argparse
import json
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "models/benchmarks/b24"
FIXTURES = BENCH / "fixtures"
OUT = BENCH / "illustrations"
API = "http://127.0.0.1:8000/api/v1"
SEED = 42
PROMPT = (
    "Redraw this photograph as a hand-painted watercolor illustration: soft translucent "
    "washes, visible paper texture, loose brush strokes, bleeding pigment edges and a muted "
    "pastel palette. Keep the same players, poses, jerseys, ball and composition."
)


def wait_job(client: httpx.Client, job_id: str) -> dict:
    while True:
        job = client.get(f"/jobs/{job_id}").raise_for_status().json()
        if job["status"] in ("completed", "failed", "cancelled"):
            return job
        time.sleep(3)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="comma-separated fixture stems, e.g. s01,s02")
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    only = {s.strip() for s in args.only.split(",")} if args.only else None
    sources = sorted(p for p in FIXTURES.iterdir() if only is None or p.stem in only)
    results = []
    with httpx.Client(base_url=API, timeout=60) as client:
        for source in sources:
            target = OUT / f"{source.stem}.png"
            if target.exists():
                continue
            started = time.monotonic()
            print(f"[{source.name}]", flush=True)
            generation = (
                client.post(
                    "/generations",
                    files={"image": (source.name, source.read_bytes())},
                    data={
                        "prompt": PROMPT,
                        "model_preference": "quality",
                        "parameters": json.dumps({"seed": SEED, "steps": 16}),
                    },
                )
                .raise_for_status()
                .json()
            )
            job = wait_job(client, generation["job"]["id"])
            if job["status"] != "completed":
                print(f"    {job['status']}: {job.get('error')}", flush=True)
                results.append({"fixture": source.name, "status": job["status"]})
                continue
            detail = client.get(f"/history/{generation['id']}").raise_for_status().json()
            download = client.get(
                f"/assets/{detail['output']['id']}", params={"download": "true"}
            )
            target.write_bytes(download.raise_for_status().content)
            seconds = round(time.monotonic() - started, 1)
            print(f"    ok {seconds}s", flush=True)
            results.append({"fixture": source.name, "status": "completed", "seconds": seconds})
            (OUT / "results.json").write_text(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
