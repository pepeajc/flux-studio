"""Cloud provider spike: FLUX.2 [klein] 4B on Cloudflare Workers AI.

Measures one edit end to end (latency, output size) and saves the result for visual comparison.
It does not touch the app: no imports from `app`, no database, no storage. The API contract is
the one published by Cloudflare (changelog 2026-01-15):

- `POST https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/run/{model}`
- multipart form fields: `prompt`, `width`, `height`, `seed`, `guidance` and up to four
  reference images named `input_image_0` .. `input_image_3` (each **smaller than 512x512**).
- JSON response with a base64 JPEG in `result.image`.

Credentials come from the environment (never from Git):

    CLOUDFLARE_ACCOUNT_ID=...
    CLOUDFLARE_API_TOKEN=...

`--env-file` loads them from a simple KEY=VALUE file (default: the first of `repo/.env.local`,
`repo/local.env`, `repo/env.local` or `repo/backend/.env` that exists). Variables already
exported win.

Usage (from `backend/`, which has Pillow installed by `make setup`):

    CLOUDFLARE_ACCOUNT_ID=... CLOUDFLARE_API_TOKEN=... \
        uv run ../scripts/cloudflare_spike.py \
        --image ~/foto.jpg --prompt "put the dog on a beach at sunset" --out /tmp/spike

    # text-to-image only
    uv run ../scripts/cloudflare_spike.py --prompt "a red fox in the snow" --out /tmp/spike

    # see the plan without calling the API
    uv run ../scripts/cloudflare_spike.py --prompt "..." --image ~/foto.jpg --dry-run

Notes:

- Free plan: 10,000 neurons per day (reset at 00:00 UTC, no card). The API response does not
  report the neurons spent; check the Workers AI dashboard. The estimate printed here uses
  FLUX.1 [schnell]'s published formula (4.8 neurons per 512x512 tile + 9.6 per step per tile).
  Klein is billed per input/output unit, so treat it as an order of magnitude, not an exact bill.
- Cloudflare requires reference images smaller than 512x512, so they are downscaled before
  sending. Output can be up to 1920x1920; `steps` is fixed at 4 and is not sent.
- BFL and ModelScope are not implemented: BFL's request format is still to be verified and
  ModelScope is asynchronous (POST + task polling). Add them behind a `--provider` flag when
  the formats are confirmed against their official docs.
"""

import argparse
import base64
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

DEFAULT_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
SUPPORTED_MODELS = (
    "@cf/black-forest-labs/flux-2-klein-4b",
    "@cf/black-forest-labs/flux-2-klein-9b",
    "@cf/black-forest-labs/flux-2-dev",
)
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "models" / "benchmarks" / "cloudflare-spike"
# First existing file wins; exported variables always take precedence over file values.
DEFAULT_ENV_FILES = (
    ROOT / ".env.local",
    ROOT / "local.env",
    ROOT / "env.local",
    ROOT / "backend" / ".env",
)
ACCOUNT_URL = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
# Seconds; editing can take a few seconds even on Cloudflare.
DEFAULT_TIMEOUT = 180
# Cloudflare rejects references of 512x512 or more; stay one pixel below.
REFERENCE_MAX_SIDE = 511
FIXED_STEPS = 4


@dataclass
class Run:
    index: int
    latency_seconds: float
    output: str
    width: int
    height: int
    seed: int
    estimated_neurons: float


def estimate_neurons(width: int, height: int) -> float:
    """Order-of-magnitude cost from FLUX.1 [schnell]'s published per-tile formula."""
    tiles = math.ceil(width / 512) * math.ceil(height / 512)
    return tiles * (4.8 + 9.6 * FIXED_STEPS)


def images_per_day(neurons: float) -> float:
    """How many images like this one the 10,000 daily neurons would cover (roughly)."""
    return 10_000 / neurons if neurons else 0.0


def resolve_env_file(explicit: Path | None) -> Path | None:
    if explicit is not None:
        if not explicit.is_file():
            raise SystemExit(f"Env file not found: {explicit}")
        return explicit
    return next((path for path in DEFAULT_ENV_FILES if path.is_file()), None)


def load_env_file(path: Path) -> int:
    """Loads simple KEY=VALUE lines without overriding exported variables.

    Returns how many variables were set. Values are never logged.
    """
    loaded = 0
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line.removeprefix("export ").strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded


def prepare_reference(path: Path) -> tuple[bytes, str, tuple[int, int], tuple[int, int]]:
    """Loads a reference image and shrinks it below Cloudflare's 512x512 limit."""
    try:
        from PIL import Image, ImageOps
    except ImportError as error:
        raise SystemExit(
            "Pillow is required for --image. Run this from `backend/` after `make setup`."
        ) from error

    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            original = image.size
            image.thumbnail((REFERENCE_MAX_SIDE, REFERENCE_MAX_SIDE), Image.Resampling.LANCZOS)
            sent = image.size
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
    except OSError as error:  # Pillow's UnidentifiedImageError is an OSError too.
        raise SystemExit(f"Could not read the reference image {path}: {error}") from error
    return buffer.getvalue(), "image/png", original, sent


def encode_multipart(
    fields: dict[str, str], files: dict[str, tuple[str, bytes, str]]
) -> tuple[bytes, str]:
    boundary = f"----fluxstudio{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        chunks.append(f"{value}\r\n".encode())
    for name, (filename, content, content_type) in files.items():
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode()
        )
        chunks.append(f"Content-Type: {content_type}\r\n\r\n".encode())
        chunks.append(content + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def call_api(
    account_id: str,
    token: str,
    model: str,
    body: bytes,
    content_type: str,
    timeout: int,
) -> dict[str, object]:
    url = ACCOUNT_URL.format(account_id=account_id, model=model)
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": content_type,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        raise SystemExit(f"HTTP {error.code} from Cloudflare:\n{detail}") from error
    except urllib.error.URLError as error:
        raise SystemExit(f"Could not reach Cloudflare: {error.reason}") from error

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SystemExit(
            f"Cloudflare returned a non-JSON response:\n{raw[:2000]!r}"
        ) from error

    if payload.get("success") is False:
        raise SystemExit(f"Cloudflare reported an error:\n{json.dumps(payload, indent=2)}")
    return payload


def extract_image(payload: dict[str, object]) -> str:
    """Accepts both `{"result": {"image": ...}}` and a top-level `image`."""
    result = payload.get("result")
    if isinstance(result, dict) and isinstance(result.get("image"), str):
        return result["image"]
    if isinstance(payload.get("image"), str):
        return payload["image"]
    raise SystemExit(f"Unexpected response shape:\n{json.dumps(payload, indent=2)[:2000]}")


def save_output(image_b64: str, out_dir: Path, stem: str) -> str:
    raw = base64.b64decode(image_b64)
    jpeg = out_dir / f"{stem}.jpg"
    jpeg.write_bytes(raw)
    try:
        from PIL import Image
    except ImportError:
        return str(jpeg)
    with Image.open(io.BytesIO(raw)) as image:
        png = out_dir / f"{stem}.png"
        image.convert("RGB").save(png, format="PNG")
        return str(png)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Spike: one edit with FLUX.2 Klein on Cloudflare Workers AI.",
        epilog=(
            "Credentials: CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in the environment. "
            "Run from backend/ so Pillow is available. See the module docstring for limits."
        ),
    )
    parser.add_argument(
        "--prompt", required=True, help="Instruction or description (English works best)."
    )
    parser.add_argument(
        "--image", type=Path, help="Reference image (edit mode); shrunk below 512x512."
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--model", default=DEFAULT_MODEL, choices=SUPPORTED_MODELS)
    parser.add_argument("--width", type=int, default=1024)
    parser.add_argument("--height", type=int, default=768)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--guidance", type=float, default=1.0)
    parser.add_argument("--repeat", type=int, default=1, help="Run the same request N times.")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument(
        "--env-file", type=Path, help="KEY=VALUE file with the credentials (auto-detected)."
    )
    parser.add_argument("--dry-run", action="store_true", help="Print the plan without calling.")
    args = parser.parse_args()

    if not 256 <= args.width <= 1920 or not 256 <= args.height <= 1920:
        parser.error("Cloudflare accepts width/height between 256 and 1920.")
    if args.repeat < 1:
        parser.error("--repeat must be >= 1.")
    if args.image is not None and not args.image.is_file():
        parser.error(f"Reference image not found: {args.image}")

    neurons = estimate_neurons(args.width, args.height)
    print(f"model     {args.model}")
    print(f"output    {args.width}x{args.height} · seed {args.seed} · guidance {args.guidance}")
    print(f"cost      ~{neurons:.1f} neurons/edit (order of magnitude); free plan: 10,000/day")
    print(f"          ~{images_per_day(neurons):.0f} edits/day at this size")
    if args.image is not None:
        print(f"reference {args.image} (will be shrunk below 512x512)")
    print(f"runs      {args.repeat}")

    if args.dry_run:
        print("\nDry run: no API call.")
        return 0

    env_file = resolve_env_file(args.env_file)
    if env_file is not None:
        loaded = load_env_file(env_file)
        print(f"\nenv       {env_file} ({loaded} variables loaded)")

    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if not account_id or not token:
        print(
            "\nMissing credentials: set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN.",
            file=sys.stderr,
        )
        return 2

    files: dict[str, tuple[str, bytes, str]] = {}
    reference_info: dict[str, object] | None = None
    if args.image is not None:
        content, content_type, original, sent = prepare_reference(args.image)
        files["input_image_0"] = (args.image.name, content, content_type)
        reference_info = {
            "path": str(args.image),
            "original_size": list(original),
            "sent_size": list(sent),
        }
        print(f"\nreference {original[0]}x{original[1]} -> {sent[0]}x{sent[1]}")

    fields = {
        "prompt": args.prompt,
        "width": str(args.width),
        "height": str(args.height),
        "seed": str(args.seed),
        "guidance": str(args.guidance),
    }
    body, content_type = encode_multipart(fields, files)

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    runs: list[Run] = []
    for index in range(1, args.repeat + 1):
        print(f"\n[{index}/{args.repeat}] calling {args.model} ...", flush=True)
        started = time.perf_counter()
        payload = call_api(account_id, token, args.model, body, content_type, args.timeout)
        latency = time.perf_counter() - started
        stem = f"{stamp}-{index}"
        output = save_output(extract_image(payload), args.out, stem)
        run = Run(
            index=index,
            latency_seconds=round(latency, 2),
            output=output,
            width=args.width,
            height=args.height,
            seed=args.seed,
            estimated_neurons=neurons,
        )
        runs.append(run)
        print(f"    {latency:.2f}s -> {output}")

    metadata = {
        "provider": "cloudflare-workers-ai",
        "model": args.model,
        "prompt": args.prompt,
        "guidance": args.guidance,
        "steps": FIXED_STEPS,
        "references": reference_info,
        "runs": [asdict(run) for run in runs],
    }
    metadata_path = args.out / f"{stamp}-metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n")
    print(f"\nmetadata  {metadata_path}")
    if len(runs) > 1:
        average = sum(run.latency_seconds for run in runs) / len(runs)
        print(f"average   {average:.2f}s over {len(runs)} runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
