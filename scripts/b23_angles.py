"""B-23 baseline: can FAST and QUALITY re-shoot a photo from a camera ~30 degrees away, no LoRA?

Before training an angle LoRA we measure what the engines already do. Each fixture is edited
with 4 camera moves (orbit left/right, higher, lower) x 2 phrasings (explicit degrees vs
descriptive) x 2 engines, same seed, light left as in the original. Run the backend first
(`make start` or `make dev`). Fixtures live in models/benchmarks/b23/fixtures/ (git-ignored:
they are third-party photos used only locally).

Usage:
    uv run scripts/b23_angles.py                 # everything, FAST first, then QUALITY
    uv run scripts/b23_angles.py --only fast     # one engine only
    uv run scripts/b23_angles.py --view left     # views whose id contains "left"
    uv run scripts/b23_angles.py --dry-run       # show the plan without editing
    uv run scripts/b23_angles.py --suite light   # light-only presets, camera unchanged
"""

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "models/benchmarks/b23"
DEFAULT_URL = "http://127.0.0.1:8000"
API = "/api/v1"
SEED = 42
POLL_SECONDS = 3.0

FIXTURES = ["jugada-1.jpg", "jugada-2.jpg"]

KEEP = (
    "Keep the same players, faces, jerseys, numbers, body poses, ball position and arena "
    "lighting; only the camera viewpoint changes. Sharp, photorealistic sports photograph."
)

# view id -> (degrees phrasing, descriptive phrasing). English: neither engine upsamples prompts.
VIEWS: dict[str, tuple[str, str]] = {
    "left": (
        "Rotate the camera 30 degrees to the left, orbiting around the players, and show the "
        "exact same moment of the play from that new angle.",
        "Show the exact same moment of the play from a camera that has moved a little to the "
        "left, circling around the players, so they are seen from a slightly different side.",
    ),
    "right": (
        "Rotate the camera 30 degrees to the right, orbiting around the players, and show the "
        "exact same moment of the play from that new angle.",
        "Show the exact same moment of the play from a camera that has moved a little to the "
        "right, circling around the players, so they are seen from a slightly different side.",
    ),
    "high": (
        "Raise the camera 30 degrees higher, looking down at the players, and show the exact "
        "same moment of the play from that new angle.",
        "Show the exact same moment of the play from a higher camera position, looking down "
        "at the players and the court from above.",
    ),
    "low": (
        "Lower the camera 30 degrees, close to the floor and looking up at the players, and "
        "show the exact same moment of the play from that new angle.",
        "Show the exact same moment of the play from a low camera near the court floor, "
        "looking up at the players.",
    ),
}
PHRASINGS = ("deg", "desc")

# Light-only suite (camera unchanged): light id -> prompt.
KEEP_CAMERA = (
    "Keep the exact same camera angle, framing, players, faces, jerseys, numbers, poses and "
    "ball position; only the lighting changes. Sharp, photorealistic sports photograph."
)
LIGHTS: dict[str, str] = {
    "neon": "Relight the scene with vivid orange and blue neon lighting: orange neon light "
    "from one side and blue neon light from the other, colored rim light on the players and "
    "neon reflections on the glossy court floor.",
    "spot": "Relight the scene as a dark arena with the crowd in shadow and strong white "
    "spotlights from above focused on the players, dramatic contrast.",
    "sunset": "Relight the scene with warm golden sunset light streaming in low from the side, "
    "long soft shadows across the court and a warm orange glow on the players.",
    "cold": "Relight the scene with cold, cinematic blue-teal lighting, deep shadows and a "
    "moody film look.",
}
ENGINES: dict[str, int] = {"fast": 4, "quality": 16}  # distilled steps per engine.


def cases(suite: str, view_filter: str | None) -> list[tuple[str, str, str, str]]:
    """(fixture, view, phrasing, prompt) in a stable order. In the light suite, view = light."""
    out = []
    if suite == "light":
        for fixture in FIXTURES:
            for light, text in LIGHTS.items():
                if not view_filter or view_filter in light:
                    out.append((fixture, light, "light", f"{text} {KEEP_CAMERA}"))
        return out
    for fixture in FIXTURES:
        for view, phrasings in VIEWS.items():
            if view_filter and view_filter not in view:
                continue
            for phrasing, text in zip(PHRASINGS, phrasings, strict=True):
                out.append((fixture, view, phrasing, f"{text} {KEEP}"))
    return out


def wait_job(client: httpx.Client, job_id: str) -> dict:
    started = time.monotonic()
    last = ""
    while True:
        job = client.get(f"{API}/jobs/{job_id}").raise_for_status().json()
        state = f"{job['status']} {job['step']}/{job['total_steps'] or '?'}"
        if state != last and job["status"] in ("running", "queued", "saving"):
            print(f"    {state}", flush=True)
            last = state
        if job["status"] in ("completed", "failed", "cancelled"):
            job["wall_seconds"] = time.monotonic() - started
            return job
        time.sleep(POLL_SECONDS)


def run_edit(
    client: httpx.Client,
    fixture: str,
    view: str,
    phrasing: str,
    prompt: str,
    engine: str,
    out_dir: Path,
) -> dict:
    name = f"{Path(fixture).stem}-{view}-{phrasing}-{engine}"
    source = BENCH / "fixtures" / fixture
    generation = (
        client.post(
            f"{API}/generations",
            files={"image": (source.name, source.read_bytes(), "image/jpeg")},
            data={
                "prompt": prompt,
                "model_preference": engine,
                "parameters": json.dumps({"seed": SEED, "steps": ENGINES[engine]}),
            },
        )
        .raise_for_status()
        .json()
    )
    job = wait_job(client, generation["job"]["id"])
    base = {"name": name, "fixture": fixture, "view": view, "phrasing": phrasing, "engine": engine}
    if job["status"] != "completed":
        return {**base, "status": job["status"], **(job.get("error") or {})}

    detail = client.get(f"{API}/history/{generation['id']}").raise_for_status().json()
    download = client.get(f"{API}/assets/{detail['output']['id']}", params={"download": "true"})
    path = out_dir / f"{name}.png"
    path.write_bytes(download.raise_for_status().content)
    return {
        **base,
        "status": "completed",
        "output": path.name,
        "engine_id": detail.get("engine", {}).get("id"),
        "duration_ms": detail.get("duration_ms"),
        "wall_seconds": round(job["wall_seconds"], 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--suite", choices=("angle", "light"), default="angle")
    parser.add_argument("--out-dir", help="default: models/benchmarks/b23/<suite>")
    parser.add_argument("--only", choices=sorted(ENGINES), help="run a single engine")
    parser.add_argument("--view", help="substring match on the view (or light) id")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    default_dir = "baseline" if args.suite == "angle" else "light"
    out_dir = Path(args.out_dir) if args.out_dir else BENCH / default_dir
    engines = [args.only] if args.only else list(ENGINES)
    plan = cases(args.suite, args.view)
    print(f"B-23 {args.suite}: {len(plan) * len(engines)} edits, seed {SEED}, results in {out_dir}")
    if args.dry_run:
        for engine in engines:
            for fixture, view, phrasing, prompt in plan:
                print(f"  {engine:8s} {fixture:14s} {view:6s} {phrasing:5s} {prompt[:70]}…")
        return 0

    missing = [f for f in FIXTURES if not (BENCH / "fixtures" / f).is_file()]
    if missing:
        print(f"Missing fixtures: {missing}", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = out_dir / "results.json"
    results: list[dict] = []
    with httpx.Client(base_url=args.url, timeout=60) as client:
        print(f"backend ok: {client.get(f'{API}/health').raise_for_status().json()}\n")
        # Engine-major order: one model load per engine, and FAST results arrive early.
        for engine in engines:
            for fixture, view, phrasing, prompt in plan:
                print(f"[{engine} / {fixture} / {view} / {phrasing}]", flush=True)
                try:
                    result = run_edit(client, fixture, view, phrasing, prompt, engine, out_dir)
                except httpx.HTTPError as error:
                    result = {
                        "fixture": fixture,
                        "view": view,
                        "phrasing": phrasing,
                        "engine": engine,
                        "status": f"http error: {error}",
                    }
                print(f"    -> {result}\n", flush=True)
                results.append(result)
                summary.write_text(json.dumps(results, indent=2))  # partial results survive

    print(f"Summary: {summary}")
    failed = [r for r in results if r["status"] != "completed"]
    if failed:
        print(f"FAILED: {len(failed)} of {len(results)} edits", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
