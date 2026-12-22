# AGENTS.md — backend

Reglas específicas del backend. Las generales están en [../AGENTS.md](../AGENTS.md).

## Stack

Python 3.13 (fijado en `.python-version`) · uv · FastAPI · Pydantic v2 + pydantic-settings · Uvicorn · pytest · Ruff · mypy (strict).

## Comandos (desde `backend/`)

| Comando | Uso |
|---|---|
| `uv sync` | Crea/actualiza `.venv` desde `uv.lock` |
| `uv run python -m app` | Arranca la API con host/puerto de la configuración (reload en development) |
| `uv run pytest` | Tests |
| `uv run ruff check --fix . && uv run ruff format .` | Lint + formato |
| `uv run mypy app tests` | Tipos |
| `uv add <pkg>` / `uv add --dev <pkg>` | Añadir dependencias (nunca `pip install`) |

## Estructura actual

```text
app/
  __init__.py      __version__
  __main__.py      arranque con uvicorn
  frontend.py      sirve frontend/dist en `make start` (ADR 0012)
  main.py          create_app(settings): construye servicios (sin I/O); lifespan: dirs, migraciones,
                   política de reinicio, worker
  core/            config.py (Settings), errors.py (AppError → {"error": {kind, message}})
  api/deps.py      dependencias: SettingsDep, DatabaseDep, FileStoreDep, ProvidersDep, JobManagerDep
  api/v1/          routers finos: health, system, models, generations, jobs (SSE), history, assets,
                   maintenance, datasets, trainings, loras, pronosticos, effects,
                   presets, batches
  schemas/         contratos Pydantic (health, system, models, jobs, maintenance, datasets)
                   + error_responses()
  domain/          entidades y enums sin framework (models.py, jobs.py, datasets.py, batches.py)
  db/              database.py (sqlite3, migraciones en user_version), repositories.py (funciones sync)
  services/
    storage/       files.py (FileStore, safe_stem), images.py (Pillow: validar, miniaturas)
    inference/     base.py (EditProvider, LoraSpec, ProviderError, Cancelled), mock.py, registry.py,
                   mflux_engine.py, klein.py (FAST), flux3.py (QUALITY), klein_base.py (solo LoRA),
                   qwen_angles.py (cambio de ángulo, ADR 0013)
    jobs/          manager.py (cola, worker, SSE fan-out, cancelación, reinicio)
    generations.py crear y leer ediciones
    datasets.py    gestor de datasets + export al layout de mflux
    training.py    TrainingRun (subproceso mflux-train) · loras.py: adaptadores para el editor
    presets.py / batches.py  presets y lotes para ContentCreator (B-40): BatchItemWork en la cola
    maintenance.py limpieza de storage (respeta lo referenciado por datasets y lotes)
    system/        resources.py (RAM, chip), sleep_guard.py (caffeinate mientras hay trabajos)
    models/
    pronosticos/   catalog.py (equipos y colores) y renderer.py (Pillow, sin persistencia)
tests/             conftest.py (make_settings, settings, client), images.py, test_*.py
```

## Reglas

- **`create_app(settings)` es la factoría.** Los endpoints obtienen la configuración con `SettingsDep` (de `app.state`), nunca llamando a `get_settings()` directamente; así los tests inyectan `Settings(_env_file=None, …)` sin depender del `.env` local.
- **Todo endpoint** declara `response_model` con un schema de `app/schemas/` y tiene tests. Los schemas son contrato: el OpenAPI que publican alimenta los tipos TS generados (`make api-types`, ADR 0008); `tests/test_openapi.py` verifica que nada se queda fuera.
- **Capas:** router fino → servicio (`app/services/`) → dominio (`app/domain/`). Los schemas convierten desde el dominio (`ModelInfo.from_domain`); el dominio no importa FastAPI ni Pydantic.
- **Nuevos routers** en `app/api/v1/<recurso>.py`, registrados en `app/api/v1/router.py`.
- **Endpoints con llamadas bloqueantes** (psutil, subprocess, disco) se declaran con `def` (no `async def`) para que FastAPI los ejecute en el threadpool.
- **Registro de modelos:** un dato no verificado se queda en `None` con `Verification.UNVERIFIED`; `tests/test_models.py` lo hace cumplir.
- **Tipado estricto:** mypy strict debe pasar; nada de `Any` sin justificar. Las librerías sin tipos llevan sus stubs como dependencia de desarrollo (p. ej. `types-psutil`).
- **Tests:** usa los fixtures `client` o `settings` de `conftest.py` (almacenamiento temporal y simulador instantáneo; **nunca** el `storage/` real). Para variantes, `make_settings(tmp_path / "storage", **cambios)`. Para simular el equipo, `monkeypatch` sobre el módulo de la biblioteca estándar o de la librería (`platform`, `psutil`).
- **SQLite y disco fuera del bucle de eventos:** desde código `async`, `await asyncio.to_thread(repo_fn, db, …)`; o declara el endpoint con `def`. Las migraciones nuevas se **añaden** al final de `MIGRATIONS`; nunca se edita una ya publicada.
- **Errores de dominio:** lanza `AppError` / `NotFoundError` / `InvalidInputError` con un `ErrorKind`; el mensaje dice qué pasó, sin la solución (la pone la interfaz). En OpenAPI, documenta los errores con `error_responses({...})`.
- **Providers (Fases 4 y 5):** implementan `EditProvider`; comprueban `is_cancelled()` entre pasos y lanzan `Cancelled`; los fallos explicables son `ProviderError(kind, message)`; el trabajo pesado va en un hilo o un proceso aparte. Se registran en `ProviderRegistry`.
- **Concurrencia en `JobManager`:** el objeto `Job` vivo lo modifica el worker; toma copias (`dataclasses.replace`) o construye la respuesta **antes** de `submit`. Si tocas esta clase, repite los tests varias veces (ver `docs/development.md`).
- **Archivos:** solo `FileStore.save()` genera rutas; los clientes usan ids. Valida las imágenes con `inspect_image` (por contenido).
- **Configuración:** nuevas variables en `Settings` con prefijo `FLUX_STUDIO_`, documentadas en `.env.example` y `docs/development.md`.
- **No bloquear el event loop.** Trabajo pesado (inferencia, I/O grande) fuera del loop: workers/threads/procesos (diseño en Fase 3).
- **Seguridad:** escuchar en `127.0.0.1`; CORS solo en `development`; nunca rutas de archivo del cliente; no registrar prompts ni rutas privadas innecesariamente.
- **ML:** PyTorch/MLX/diffusers no se instalan hasta la Fase 4, en un grupo de dependencias aislado, tras verificar compatibilidad (ver `docs/research/`).
