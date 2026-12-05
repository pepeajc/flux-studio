# Arquitectura (estado actual)

> Describe lo **construido**. La arquitectura objetivo está en `FLUX_STUDIO_PLAN.md` §3–§6.
> Última revisión: 2026-12-05 (motor QUALITY de la Fase 5).

## Vista general

```text
Navegador ── http://localhost:5173 ──► Vite dev server (frontend/)
   │                                     Vue 3 SPA: AppRail + topbar(EngineStatus) + RouterView
   │                                     stores (Pinia) → useRemote → services/api.ts
   │                                     stores/editor → services/generation/apiEngine
   │
   ├── fetch / multipart ──────────────► FastAPI (backend/), 127.0.0.1:8000, /api/v1
   ├── EventSource (SSE) ──────────────►   routers → services → domain
   └─ <img src> / descarga ────────────►   JobManager (asyncio, 1 worker) → EditProvider
                                            ├─ MockProvider (desarrollo)
                                            ├─ KleinProvider (motor FAST, mflux/MLX)
                                            └─ Flux3KleinProvider (motor QUALITY, mflux/MLX)
                                            (un solo modelo residente y un solo hilo de MLX)
                                         storage/ (gitignored)
                                            flux_studio.db (SQLite) · inputs/ · outputs/ · thumbnails/
                                         models/ (gitignored) → pesos de FLUX.2 Klein 4B y FLUX 3 Image Klein q4
```

Monolito modular en un solo proceso. Hay un único trabajo pesado a la vez.

## Backend

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Arranque | `app/main.py` | `create_app(settings)` construye los servicios sin hacer I/O. El `lifespan` crea los directorios, migra la base de datos, aplica la política de reinicio y arranca o detiene el worker |
| Configuración | `app/core/config.py` | `Settings` (prefijo `FLUX_STUDIO_`): almacenamiento, límites de subida y motor simulado |
| Errores | `app/core/errors.py` | `AppError(kind, message, status)` → `{"error": {kind, message}}` |
| API | `app/api/v1/{health,system,models,generations,jobs,history,assets}.py`, `app/api/deps.py` | Routers finos; servicios inyectados desde `app.state` |
| Schemas | `app/schemas/{health,system,models,jobs}.py` | Contratos; espejo en `frontend/src/types/api.ts` |
| Dominio | `app/domain/{models,jobs}.py` | `ModelDefinition`, `Job`, `Generation`, `Asset` y los enums `JobStatus`, `ErrorKind` y `AssetKind` |
| Persistencia | `app/db/database.py`, `app/db/repositories.py` | SQLite (`sqlite3`), migraciones en `user_version`, funciones síncronas |
| Almacenamiento | `app/services/storage/{files,images}.py` | `FileStore` (rutas generadas y contenidas), validación con Pillow y miniaturas WebP |
| Inferencia | `app/services/inference/{base,mock,mflux_engine,klein,flux3,registry}.py` | Protocolo `EditProvider` (+ `release()`), `MockProvider` (desarrollo), base común `MfluxEditProvider` + `ResidentSlot`, `KleinProvider` (FAST), `Flux3KleinProvider` (QUALITY) y `ProviderRegistry.resolve()` (política Auto) |
| Trabajos | `app/services/jobs/manager.py` | Cola, worker, cancelación, emisión a los suscriptores SSE y política de reinicio |
| Ediciones | `app/services/generations.py` | Crear una edición (validar, guardar, encolar) y leer el historial |

### Endpoints

| Método | Ruta | Respuesta | Notas |
|---|---|---|---|
| GET | `/health` | `HealthResponse` | |
| GET | `/system/resources` | `SystemResourcesResponse` | Síncrono (psutil) |
| GET | `/models` | `ModelsResponse` | `simulated_engine_available`; cada modelo publica `engine_spec` (B-02) y su runtime (`available` si están las dependencias de ML y los pesos) |
| POST | `/generations` | 202 `GenerationResponse` | multipart: `image`, `prompt`, `model_preference`, `parameters` (JSON). Errores 409 `not_installed`, 413 y 422 `invalid_input` |
| GET | `/jobs/{id}` | `JobResponse` | Estado vivo (memoria) o guardado |
| GET | `/jobs/{id}/events` | SSE `job` | Estado actual, después cada cambio; cierra al llegar a un estado terminal; *keep-alive* cada 15 s |
| POST | `/jobs/{id}/cancel` | 202 `JobResponse` | 409 si ya terminó |
| GET | `/history?limit&offset` | `HistoryPage` | Más recientes primero; incluye las fallidas y las canceladas |
| GET | `/history/{id}` | `GenerationResponse` | |
| DELETE | `/history/{id}` | `DeletionResult` | Borra la edición: su trabajo (debe estar terminado; 409 si no) y sus archivos de entrada, salida y miniaturas |
| DELETE | `/history` | `DeletionResult` | Borra todas las ediciones terminadas; 409 si hay alguna en cola o en marcha |
| GET | `/assets/{id}[?download=true]` | binario | `inline` o `attachment` con el nombre sugerido; `immutable` |

OpenAPI en `http://127.0.0.1:8000/docs`.

### Ciclo de vida de un trabajo

```text
POST /generations
  validar instrucción y tamaño → resolver el provider (409 si no hay) → Pillow: formato real y lados
  → guardar la entrada y su miniatura → Job(queued) + Generation en SQLite → foto de la respuesta → cola
worker
  preparing → (se guarda el motor) → loading_model → running (paso n/N, solo en memoria y SSE)
  → saving (resultado PNG y miniatura WebP) → completed
  ├─ cancel: si sigue en la cola → cancelled al momento; si ya empezó → marca → Cancelled en el siguiente punto de control
  ├─ ProviderError(kind) → failed con ese kind
  └─ otra excepción → failed `inference` (se registra en el log)
arranque
  todo trabajo no terminal → failed `interrupted` (no se relanza). ADR 0006
```

### Esquema SQLite (migración 1)

`assets` (id, kind, rel_path, mime_type, size_bytes, width, height, sha256, filename, created_at) · `jobs` (id, status, step, total_steps, error_kind, error_message, created_at, started_at, finished_at) · `generations` (id, job_id, input_asset_id, input_thumbnail_id, output_asset_id, output_thumbnail_id, prompt, model_preference, parameters_json, engine_id, engine_name, simulated, seed_used, duration_ms, created_at).

## Motores reales (mflux/MLX)

Los dos motores heredan de `MfluxEditProvider` (`app/services/inference/mflux_engine.py`), que
centraliza lo común; cada subclase solo define cómo cargar y llamar a su variante de mflux.

- **Un solo modelo residente:** los motores comparten un `ResidentSlot`; cargar uno libera el
  otro antes (plan §2). La memoria de MLX vuelve a 0 al liberar (medido).
- **Un solo hilo de MLX:** el slot tiene un `ThreadPoolExecutor(max_workers=1)` y toda la
  carga, generación y liberación va ahí. En MLX 0.32 los *streams* son por hilo y un modelo
  cargado en un hilo falla en otro (`There is no Stream(cpu, N) in current thread`); con
  `asyncio.to_thread` ocurría al alternar motores (ADR 0007).
- **Política de selección (`ProviderRegistry`, ADR 0007):** `quality` → FLUX 3, `fast` →
  Klein; si falta el elegido, 409 (nunca se sustituye). `auto` → QUALITY si está instalado y
  cabe (memoria libre + lo que liberaría descargar FAST ≥ 7,83 GB medidos); si no, FAST; si
  tampoco, el motor simulado en desarrollo.

### Motor FAST (FLUX.2 Klein 4B)

`KleinProvider` (`app/services/inference/klein.py`) edita sobre los pesos locales
(`models/FLUX.2-klein-4B`):

- **Import y carga diferidos:** mflux (grupo `ml` de uv) se importa dentro del hilo de trabajo;
  si falta el grupo o los pesos, el fallo es `not_installed` y la API responde 409, no un
  *crash*. El modelo se carga la primera vez que se edita (con un `RLock`) y queda residente
  hasta `release()` (apagado de la app) o tras un fallo de memoria.
- **Fuera del bucle de eventos:** toda la inferencia va en el hilo de MLX del slot; el
  progreso por pasos y la cancelación llegan por un callback de mflux al bucle con
  `asyncio.run_coroutine_threadsafe`.
- **Memoria:** registra el `MemorySaver` de mflux con el text encoder y el transformer
  residentes (Flux2 recodifica el prompt en cada llamada) y limita la caché de MLX
  (`FLUX_STUDIO_KLEIN_MLX_CACHE_LIMIT_GB`). Medido en el M4: pico ~10 GB por edición (512²),
  idéntico al benchmark del CLI.
- **Errores normalizados:** `not_installed`, `out_of_memory` (por patrón de mensaje de
  MLX/Metal) e `invalid_input` (pasos ≠ 4 en el destilado) → `ProviderError(kind)`; el resto,
  `inference`. El modelo se libera tras un fallo de memoria.
- **Spec publicada (B-01/B-02):** `GET /models` incluye `engine_spec` por modelo. Klein:
  4 pasos fijos, guidance 1,0 (no ajustables), ≤256 tokens de instrucción (text encoder
  pequeño), salida hasta 4 MP en múltiplos de 16. El editor la consume y oculta/ajusta los
  controles en consecuencia.

### Motor QUALITY (FLUX 3 Image Klein)

`Flux3KleinProvider` (`app/services/inference/flux3.py`) usa los pesos pre-cuantizados q4 de
`mflux-community` (`models/flux-3-image-klein-mflux-q4`; sin `quantize` al cargar):

- **16 pasos fijos y sin guidance** (destilado); otro número de pasos → `invalid_input`.
- **Salida hasta ~1 MP** (la medida), siguiendo el aspecto de la entrada en múltiplos de 16.
  La referencia se reescala al tamaño de salida: mflux la codificaría hasta 4 MP y el tiempo
  crece con los tokens.
- **Modelo residente:** `MemorySaver` con text encoder y transformer conservados; tras cada
  edición se vacía `prompt_cache` de mflux, que si no crecería con cada instrucción.
- **Medido vía API (512², seed 42):** ~1 min 48 s por edición y determinista.
  Benchmark CLI a 1024²: ~9,5 min y pico MLX 5,7 GB
  (`docs/research/benchmarks/2026-12-05-quality.md`).
- **Spec publicada:** 16 pasos fijos (sin parámetro guidance; la UI lo marca como «no aplica»),
  ≤4096 tokens (límite de mflux), salida ≤1,05 MP en múltiplos de 16.

## Frontend

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Shell | `App.vue`, `components/layout/` | Riel (resaltado también en las subpáginas), barra superior con `EngineStatus` y sondeo de `/health` |
| Rutas | `router/index.ts` | `/editor` (`fullBleed`), `/history`, `/history/:id`, `/models`, `/settings` |
| Editor | `modules/editor/` | `ImageStage`, `BeforeAfter`, `EditorSidebar`, `JobStatusBar` y lógica pura (`imageInput`, `engineResolution`, `parameters`, `labels`) |
| Historial | `modules/history/`, `views/History*View.vue` | Hoja de contactos con miniaturas y detalle con comparador, datos y descarga |
| Motor | `services/generation/` | `GenerationEngine` + `EngineError{kind}`; `apiEngine`: subida, SSE (`job`), cancelación confirmada y reconexión tolerante (se rinde tras 3 errores seguidos) |
| Estado | `stores/{system,models,editor,history}.ts` | Pinia; `history` pagina con «Cargar más» y descarta duplicados |
| API | `services/api.ts`, `types/api.ts` | Único acceso a la red; `ApiError{kind, status, serverKind}`; `assetUrl(id, download?)` y `jobEventsUrl(id)` |

### Pantallas

| Ruta | Contenido | Datos |
|---|---|---|
| Editor | Lienzo, panel lateral y barra de estado (progreso por pasos solo mientras se edita, cancelar, errores con solución, «Ver en Historial», descarga) | `GenerationEngine` → API; `/models` para resolver el motor |
| Historial | Miniaturas (el resultado o el original atenuado), instrucción, fecha, estado (Completada, Falló, Interrumpida, Cancelada, En curso) y si es simulado; borrar una a una (confirmación en dos pasos sobre la tarjeta) y «Borrar todas» | `/history` (se recarga en cada visita; el borrado quita la tarjeta sin recargar) |
| Detalle | Comparador o imagen original, error con solución, motor, semilla, parámetros, duración y descarga | `/history/{id}` |
| Modelos / Ajustes | Sin cambios desde la Fase 1 | `/models`, `/system/resources`, `/health` |

## Contratos FE ↔ BE

Los schemas Pydantic son la fuente; `frontend/src/types/api.ts` los replica a mano, con tests en ambos lados. Hay que mantener sincronizados:

- Los enums `JobStatus` y `ErrorKind`.
- Los límites de imagen de subida (`imageInput.ts` frente a `Settings`) y el payload de parámetros.
- La spec de parámetros por motor (`engine_spec` en `/models` ↔ `types/api.ts`), que el editor consume en `parameters.ts` (`effectiveSpecs`, `pinParameters`).

Valorar generar los tipos desde OpenAPI si siguen creciendo.

## Red y seguridad

- El backend escucha solo en `127.0.0.1:8000`; Vite, en `localhost:5173` con `strictPort`. CORS solo en `development` (ADR 0002).
- El cliente nunca pasa rutas. Los nombres de archivo del cliente se reducen a un nombre seguro (`safe_stem`) y solo se usan para el nombre sugerido de la descarga.
- Las imágenes se validan por su contenido. Los límites de tamaño y de lados se comprueban antes de decodificar los píxeles.
