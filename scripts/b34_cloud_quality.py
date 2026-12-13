"""B-34: compare the cloud FAST engine (Cloudflare) with local FAST on real photos.

The two engines run the same distilled FLUX.2 Klein 4B recipe (4 steps, guidance 1.0) on the
same image, instruction, seed and working size. The script only collects results: quality is
judged visually (identity, text, composition, artifacts). It drives the running app through its
API, so the backend decides which engines exist.

Usage (copy the example and edit the three paths/prompts):

    cp scripts/b34_cases.example.json /tmp/b34-cases.json
    cd backend
    uv run ../scripts/b34_cloud_quality.py --cases /tmp/b34-cases.json

The app must be running (`make dev` or `make start`) with Cloudflare credentials configured
(docs/development.md). Local FAST is optional: on a machine without the `ml` group and the
weights it is reported as unavailable and only the cloud engine runs.

Outputs (ignored by Git): `models/benchmarks/b34-cloud-quality/` with one PNG per case/engine,
`results.json` and a `report.md` skeleton to fill in.
"""

import argparse
import json
import mimetypes
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_URL = "http://127.0.0.1:8000"
API = "/api/v1"
DEFAULT_OUT = ROOT / "models/benchmarks/b34-cloud-quality"
CLOUD_MODEL = "flux2-klein-4b-cloudflare"
LOCAL_FAST_MODEL = "flux2-klein-4b"
SEED = 42
WORKING_SIDE = 1024
POLL_SECONDS = 2.0


@dataclass(frozen=True)
class Case:
    id: str
    image: Path
    prompt: str


def load_cases(path: Path) -> list[Case]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise SystemExit("El archivo de casos debe ser una lista JSON no vacía.")
    cases: list[Case] = []
    seen: set[str] = set()
    for entry in data:
        if not isinstance(entry, dict):
            raise SystemExit("Cada caso debe ser un objeto con id, image y prompt.")
        try:
            case_id = str(entry["id"]).strip()
            image = Path(str(entry["image"])).expanduser()
            prompt = str(entry["prompt"]).strip()
        except KeyError as error:
            raise SystemExit(f"Falta la clave {error} en un caso.") from error
        if not case_id or case_id in seen:
            raise SystemExit(f"Id de caso vacío o duplicado: {case_id!r}")
        if not image.is_file():
            raise SystemExit(f"No existe la imagen del caso {case_id}: {image}")
        if not prompt:
            raise SystemExit(f"El caso {case_id} no tiene instrucción.")
        seen.add(case_id)
        cases.append(Case(id=case_id, image=image, prompt=prompt))
    return cases


def models_by_id(client: httpx.Client) -> dict[str, dict]:
    response = client.get(f"{API}/models")
    response.raise_for_status()
    return {model["id"]: model for model in response.json()["models"]}


def is_usable(model: dict | None) -> bool:
    return bool(model) and model["runtime"]["status"] in ("available", "loaded")


def wait_job(client: httpx.Client, job_id: str, timeout: float) -> dict:
    deadline = time.monotonic() + timeout
    last = ""
    while time.monotonic() < deadline:
        job = client.get(f"{API}/jobs/{job_id}").raise_for_status().json()
        state = f"{job['status']} {job['step']}/{job['total_steps'] or '?'}"
        if state != last:
            print(f"    {state}", flush=True)
            last = state
        if job["status"] in ("completed", "failed", "cancelled"):
            return job
        time.sleep(POLL_SECONDS)
    raise SystemExit(f"El trabajo {job_id} no terminó en {timeout:.0f} s.")


def run_edit(
    client: httpx.Client,
    case: Case,
    engine: str,
    out_dir: Path,
    *,
    seed: int,
    working_side: int,
) -> dict:
    content_type = mimetypes.guess_type(case.image.name)[0] or "application/octet-stream"
    response = client.post(
        f"{API}/generations",
        files={"image": (case.image.name, case.image.read_bytes(), content_type)},
        data={
            "prompt": case.prompt,
            "model_preference": engine,
            "parameters": json.dumps({"seed": seed, "steps": 4, "guidance": 1.0}),
            "max_input_side": str(working_side),
        },
    )
    response.raise_for_status()
    created = response.json()
    started = time.monotonic()
    job = wait_job(client, created["job"]["id"], timeout=900)
    if job["status"] != "completed":
        return {
            "case": case.id,
            "engine": engine,
            "status": job["status"],
            "error": job.get("error"),
        }

    detail = client.get(f"{API}/history/{created['id']}").raise_for_status().json()
    output = detail.get("output")
    if not output:
        return {"case": case.id, "engine": engine, "status": "failed", "error": "sin salida"}
    download = client.get(f"{API}/assets/{output['id']}")
    download.raise_for_status()
    path = out_dir / f"{case.id}-{engine}.png"
    path.write_bytes(download.content)
    return {
        "case": case.id,
        "engine": engine,
        "status": "completed",
        "output": path.name,
        "width": output["width"],
        "height": output["height"],
        "duration_ms": detail.get("duration_ms"),
        "wall_seconds": round(time.monotonic() - started, 1),
        "engine_name": (detail.get("engine") or {}).get("name"),
    }


def write_report(results: list[dict], cases: list[Case], out_dir: Path, seed: int, side: int) -> None:
    lines = [
        "# B-34 — Calidad del motor en la nube frente a FAST local",
        "",
        f"- Semilla: {seed} · tamaño de trabajo: {side} px · 4 pasos · guidance 1,0.",
        "- Motor nube: FLUX.2 Klein 4B en Cloudflare Workers AI (B-32, ADR 0015).",
        "- Motor local: FLUX.2 Klein 4B con mflux/MLX (FAST).",
        "",
        "## Resultados",
        "",
        "| Caso | Motor | Estado | Tiempo | Salida | Archivo | Valoración (1–5) |",
        "|---|---|---|---|---|---|---|",
    ]
    for result in results:
        size = (
            f"{result['width']}×{result['height']}"
            if result.get("width") and result.get("height")
            else "—"
        )
        wall = f"{result['wall_seconds']} s" if result.get("wall_seconds") is not None else "—"
        status = str(result["status"])
        error = result.get("error")
        if isinstance(error, dict) and error.get("kind"):
            status = f"{status}: {error['kind']}"
        lines.append(
            f"| {result['case']} | {result['engine']} | {status} | {wall} | "
            f"{size} | {result.get('output', '—')} | |"
        )
    failures = [result for result in results if result["status"] != "completed"]
    if failures:
        lines += ["", "### Fallos", ""]
        for result in failures:
            error = result.get("error")
            if isinstance(error, dict):
                error = f"{error.get('kind')}: {error.get('message')}"
            lines.append(f"- **{result['case']} / {result['engine']}**: {error}")
    lines += [
        "",
        "## Criterios de valoración",
        "",
        "1. **Identidad**: la cara, el peinado y la expresión se conservan (retrato).",
        "2. **Texto**: las letras son legibles y correctas (texto).",
        "3. **Composición**: no se reencuadra ni se inventa la escena (producto/escena).",
        "4. **Artefactos**: manos, bordes, reflejos y texturas sin defectos evidentes.",
        "",
        "## Casos",
        "",
    ]
    for case in cases:
        lines.append(f"- **{case.id}**: `{case.image}` — {case.prompt}")
    lines += [
        "",
        "> Rellena la columna «Valoración» al revisar las imágenes. La nube reduce la referencia",
        "> a menos de 512 px (B-32); valora si eso afecta al detalle fino.",
        "",
    ]
    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--engines", default="cloud,fast")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--working-side", type=int, default=WORKING_SIDE)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    cases = load_cases(args.cases)
    requested = [engine.strip() for engine in args.engines.split(",") if engine.strip()]
    unknown = set(requested) - {"cloud", "fast"}
    if unknown:
        parser.error(f"Motores no válidos: {sorted(unknown)}")

    print(f"Casos: {len(cases)} · motores: {', '.join(requested)}")
    for case in cases:
        print(f"  {case.id}: {case.image}")
    if args.dry_run:
        print("\nDry run: no se llama a la API.")
        return 0

    args.out_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    with httpx.Client(base_url=args.url, timeout=120) as client:
        try:
            models = models_by_id(client)
        except httpx.HTTPError as error:
            print(f"No se pudo consultar la API en {args.url}: {error}", file=sys.stderr)
            return 2
        cloud_ok = is_usable(models.get(CLOUD_MODEL))
        fast_ok = is_usable(models.get(LOCAL_FAST_MODEL))
        if "cloud" in requested and not cloud_ok:
            print(
                "El motor en la nube no está disponible: revisa las credenciales de Cloudflare "
                "(docs/development.md).",
                file=sys.stderr,
            )
            return 2
        if "fast" in requested and not fast_ok:
            print(
                "FAST local no está instalado en este equipo; se omite. "
                "(La comparación completa necesita mflux/MLX y los pesos.)",
                file=sys.stderr,
            )
        runnable = [
            engine
            for engine in requested
            if (engine == "cloud" and cloud_ok) or (engine == "fast" and fast_ok)
        ]
        if not runnable:
            print("No hay ningún motor ejecutable.", file=sys.stderr)
            return 2

        for case in cases:
            for engine in runnable:
                print(f"[{case.id} / {engine}]", flush=True)
                try:
                    result = run_edit(
                        client,
                        case,
                        engine,
                        args.out_dir,
                        seed=args.seed,
                        working_side=args.working_side,
                    )
                except httpx.HTTPError as error:
                    result = {"case": case.id, "engine": engine, "status": f"http error: {error}"}
                print(f"    -> {result}\n", flush=True)
                results.append(result)

    (args.out_dir / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_report(results, cases, args.out_dir, args.seed, args.working_side)
    failed = [result for result in results if result["status"] != "completed"]
    print(f"Resultados: {args.out_dir / 'results.json'}")
    print(f"Informe:    {args.out_dir / 'report.md'}")
    if failed:
        print(f"Fallaron {len(failed)} de {len(results)} ediciones.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
