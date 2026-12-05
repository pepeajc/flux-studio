"""B-14: demanding quality tests, FAST vs QUALITY, through the real API.

Generates the 5 protocol cases (docs/research/benchmarks/2026-12-05-b14-calidad.md) with both
engines at the same seed, saving the pairs of results for visual comparison. Run the backend
first (`make dev` or `cd backend && uv run python -m app`).

Usage:
    uv run scripts/b14_quality.py                # all cases, both engines, sequentially
    uv run scripts/b14_quality.py --only fast    # one engine only
    uv run scripts/b14_quality.py --case texto   # cases whose id contains "texto"
    uv run scripts/b14_quality.py --dry-run      # show the plan without editing
"""

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_URL = "http://127.0.0.1:8000"
API = "/api/v1"
SEED = 42
POLL_SECONDS = 3.0

# id, fixture, prompt (English, descriptive: neither engine has a prompt upsampler).
CASES: list[tuple[str, str, str]] = [
    (
        "texto-legible",
        "models/benchmarks/fox-t2i-1024-seed42.png",
        "Add a large wooden street sign in the snowy foreground that clearly reads "
        "'FLUX STUDIO' in big white painted letters, keep everything else in the scene "
        "exactly the same.",
    ),
    (
        "estilo-global",
        "models/benchmarks/fox-t2i-1024-seed42.png",
        "Re-render this entire scene as a hand-painted watercolor illustration with visible "
        "paper texture and loose brush strokes, keeping the composition and the subject.",
    ),
    (
        "varios-cambios",
        "models/benchmarks/fox-t2i-1024-seed42.png",
        "Change the season to summer with green grass instead of snow, replace the sky with "
        "a clear blue sky and a few white clouds, and put a small red rubber ball on the "
        "ground next to the fox.",
    ),
    (
        "persona",
        "models/benchmarks/portrait-t2i-1024-seed42.png",
        "Change her t-shirt into a yellow raincoat, keep her face, hairstyle and expression "
        "exactly the same.",
    ),
    (
        "ambiguo",
        "models/benchmarks/fox-t2i-1024-seed42.png",
        "Make it magical.",
    ),
]

ENGINES: dict[str, int] = {"fast": 4, "quality": 16}  # distilled steps per engine.


def plan(out_dir: Path) -> None:
    print(f"B-14: {len(CASES) * len(ENGINES)} edits ({len(CASES)} cases x {len(ENGINES)})")
    print(f"seed {SEED} · results in {out_dir}\n")
    for case_id, fixture, _ in CASES:
        for engine in ENGINES:
            print(f"  {case_id:14s} {engine:8s} <- {fixture}")


def wait_job(client: httpx.Client, job_id: str) -> dict:
    started = time.monotonic()
    last = ""
    while True:
        response = client.get(f"{API}/jobs/{job_id}")
        response.raise_for_status()
        job = response.json()
        state = f"{job['status']} {job['step']}/{job['total_steps'] or '?'}"
        if state != last and job["status"] in ("running", "queued", "saving"):
            print(f"    {state}", flush=True)
            last = state
        if job["status"] in ("completed", "failed", "cancelled"):
            job["wall_seconds"] = time.monotonic() - started
            return job
        time.sleep(POLL_SECONDS)


def run_edit(
    client: httpx.Client, case_id: str, fixture: Path, prompt: str, engine: str, out_dir: Path
) -> dict:
    response = client.post(
        f"{API}/generations",
        files={"image": (fixture.name, fixture.read_bytes(), "image/png")},
        data={
            "prompt": prompt,
            "model_preference": engine,
            "parameters": json.dumps({"seed": SEED, "steps": ENGINES[engine]}),
        },
    )
    response.raise_for_status()
    generation = response.json()
    job_id = generation["job"]["id"]

    job = wait_job(client, job_id)
    if job["status"] != "completed":
        error = job.get("error") or {}
        return {"case": case_id, "engine": engine, "status": job["status"], **error}

    detail = client.get(f"{API}/history/{generation['id']}").raise_for_status().json()
    output_id = detail["output"]["id"]
    download = client.get(f"{API}/assets/{output_id}", params={"download": "true"})
    download.raise_for_status()
    path = out_dir / f"{case_id}-{engine}.png"
    path.write_bytes(download.content)
    return {
        "case": case_id,
        "engine": engine,
        "status": "completed",
        "output": path.name,
        "duration_ms": detail.get("duration_ms"),
        "engine_id": detail.get("engine", {}).get("id"),
        "wall_seconds": round(job["wall_seconds"], 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out-dir", default=str(ROOT / "models/benchmarks/b14"))
    parser.add_argument("--only", choices=sorted(ENGINES), help="run a single engine")
    parser.add_argument("--case", help="substring match on the case id")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    engines = [args.only] if args.only else list(ENGINES)
    cases = [c for c in CASES if not args.case or args.case in c[0]]

    if args.dry_run:
        plan(out_dir)
        return 0

    missing = [fixture for _, fixture, _ in cases if not (ROOT / fixture).is_file()]
    if missing:
        print(f"Missing fixtures: {missing}", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)

    results: list[dict] = []
    with httpx.Client(base_url=args.url, timeout=60) as client:
        health = client.get(f"{API}/health").raise_for_status().json()
        print(f"backend ok: {health}\n")
        for case_id, fixture, prompt in cases:
            for engine in engines:
                print(f"[{case_id} / {engine}]", flush=True)
                try:
                    result = run_edit(client, case_id, ROOT / fixture, prompt, engine, out_dir)
                except httpx.HTTPError as error:
                    result = {"case": case_id, "engine": engine, "status": f"http error: {error}"}
                print(f"    -> {result}\n", flush=True)
                results.append(result)

    summary = out_dir / "results.json"
    summary.write_text(json.dumps(results, indent=2))
    print(f"Summary: {summary}")
    failed = [r for r in results if r["status"] != "completed"]
    if failed:
        print(f"FAILED: {len(failed)} of {len(results)} edits", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
