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
  main.py          create_app(settings): factoría; guarda settings en app.state
  core/config.py   Settings (prefijo FLUX_STUDIO_, lee backend/.env)
  api/deps.py      dependencias compartidas (SettingsDep)
  api/v1/          routers finos (health, system, models); router.py los agrega bajo /api/v1
  schemas/         modelos Pydantic de request/response (contratos públicos)
  domain/          entidades y enums sin dependencias de framework (models.py)
  services/        lógica: system/resources.py (psutil, sysctl), models/registry.py (catálogo)
tests/             pytest; conftest.py da el fixture `client`; un archivo por router/servicio
```

Estructura objetivo (se crea al llegar cada fase): `services/{inference,storage,training}`, `workers/`. Ver `docs/FLUX_STUDIO_PLAN.md` §4.

## Reglas

- **`create_app(settings)` es la factoría.** Los endpoints obtienen la configuración con `SettingsDep` (de `app.state`), nunca llamando a `get_settings()` directamente; así los tests inyectan `Settings(_env_file=None, …)` sin depender del `.env` local.
- **Todo endpoint** declara `response_model` con un schema de `app/schemas/` y tiene tests. Los schemas son contrato: su espejo está en `frontend/src/types/api.ts`.
- **Capas:** router fino → servicio (`app/services/`) → dominio (`app/domain/`). Los schemas convierten desde el dominio (`ModelInfo.from_domain`); el dominio no importa FastAPI ni Pydantic.
- **Nuevos routers** en `app/api/v1/<recurso>.py`, registrados en `app/api/v1/router.py`.
- **Endpoints con llamadas bloqueantes** (psutil, subprocess, disco) se declaran con `def` (no `async def`) para que FastAPI los ejecute en el threadpool.
- **Registro de modelos:** un dato no verificado se queda en `None` con `Verification.UNVERIFIED`; `tests/test_models.py` lo hace cumplir.
- **Tipado estricto:** mypy strict debe pasar; nada de `Any` sin justificar. Las librerías sin tipos llevan sus stubs como dependencia de desarrollo (p. ej. `types-psutil`).
- **Tests:** usa el fixture `client` de `conftest.py`; para simular el equipo, `monkeypatch` sobre el módulo de stdlib o de la librería (`platform`, `psutil`).
- **Configuración:** nuevas variables en `Settings` con prefijo `FLUX_STUDIO_`, documentadas en `.env.example` y `docs/development.md`.
- **No bloquear el event loop.** Trabajo pesado (inferencia, I/O grande) fuera del loop: workers/threads/procesos (diseño en Fase 3).
- **Seguridad:** escuchar en `127.0.0.1`; CORS solo en `development`; nunca rutas de archivo del cliente; no registrar prompts ni rutas privadas innecesariamente.
- **ML:** PyTorch/MLX/diffusers no se instalan hasta la Fase 4, en un grupo de dependencias aislado, tras verificar compatibilidad (ver `docs/research/`).
