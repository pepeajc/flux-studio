# Arquitectura (estado actual)

> Describe lo **construido**. La arquitectura objetivo está en `FLUX_STUDIO_PLAN.md` §3–§6.
> Última revisión: 2026-12-13 (B-37: pronósticos NBA).

## Vista general

```text
Navegador ── http://localhost:5173 ──► Vite dev server (frontend/)
   │                                     Vue 3 SPA: AppRail + topbar(EngineStatus) + RouterView
   │                                     stores (Pinia) → useRemote → services/api.ts
   │                                     stores/editor → services/generation/apiEngine
   │
   ├── fetch / multipart ──────────────► FastAPI (backend/), 127.0.0.1:8000, /api/v1
   ├── EventSource (SSE) ──────────────►   routers → services → domain
   └─ <img src> / descarga ────────────►   JobManager (asyncio, 1 worker) → JobWork
                                             ├─ GenerationWork → EditProvider
                                             │    ├─ MockProvider (desarrollo)
                                             │    ├─ KleinProvider (motor FAST, mflux/MLX)
                                             │    ├─ Flux3KleinProvider (motor QUALITY, mflux/MLX)
                                             │    ├─ CloudflareProvider (FAST en la nube, B-32)
                                             │    └─ (un solo modelo local residente y un solo hilo de MLX)
                                             └─ TrainingWork → subproceso `mflux-train` (Fase 6)
                                                (progreso JSON por stdout; SIGTERM = checkpoint)
                                           storage/ (gitignored)
                                              flux_studio.db (SQLite) · inputs/ · outputs/ · thumbnails/
                                              dataset_exports/ (layouts de mflux, dato derivado)
                                              training_runs/{id}[_ts]/ (config + checkpoints)
                                              lora_adapters/{run_id}/ (adaptadores extraídos)
                                           models/ (gitignored) → pesos de FLUX.2 Klein 4B (destilado y base) y FLUX 3 Image Klein q4
```

Monolito modular en un solo proceso; el entrenamiento corre en un subproceso aparte. Hay un
único trabajo pesado a la vez (edición o entrenamiento comparten la cola).

## Backend

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Arranque | `app/main.py` | `create_app(settings)` construye los servicios sin hacer I/O. El `lifespan` crea los directorios, migra la base de datos, aplica la política de reinicio y arranca o detiene el worker |
| Configuración | `app/core/config.py` | `Settings` (prefijo `FLUX_STUDIO_`): almacenamiento, límites de subida y motor simulado |
| Errores | `app/core/errors.py` | `AppError(kind, message, status)` → `{"error": {kind, message}}` |
| API | `app/api/v1/{health,system,models,generations,jobs,history,assets,maintenance,datasets,trainings}.py`, `app/api/deps.py` | Routers finos; servicios inyectados desde `app.state` |
| Schemas | `app/schemas/{health,system,models,jobs,maintenance,datasets,training}.py` | Contratos; publicados en el OpenAPI que alimenta los tipos TS generados (ADR 0008) |
| Dominio | `app/domain/{models,jobs,datasets,training}.py` | `ModelDefinition`, `Job`, `Generation`, `Asset`, `Dataset`, `DatasetItem`, `TrainingRun`, `LoraAdapter`, `TrainableBase` y los enums `JobStatus`, `JobKind`, `ErrorKind`, `AssetKind`, `DatasetMode` |
| Persistencia | `app/db/database.py`, `app/db/repositories.py` | SQLite (`sqlite3`), migraciones en `user_version`, funciones síncronas |
| Almacenamiento | `app/services/storage/{files,images}.py` | `FileStore` (rutas generadas y contenidas), validación con Pillow y miniaturas WebP |
| Inferencia | `app/services/inference/{base,mock,mflux_engine,klein,flux3,klein_base,qwen_angles,cloudflare,registry}.py` | Protocolo `EditProvider` (+ `release()`), `MockProvider` (desarrollo), base común `MfluxEditProvider` + `ResidentSlot`, `KleinProvider` (FAST), `Flux3KleinProvider` (QUALITY), `KleinBaseProvider` (solo con LoRA), `QwenAnglesProvider` (cambio de ángulo, ADR 0013; preferencia `angles`), `CloudflareProvider` (FAST en la nube, B-32/ADR 0015; preferencia `cloud`), `ProviderRegistry.resolve()` (política Auto; la nube solo explícita), `resolve_for_lora()` (ADR 0011) y `resolve_angles()` |
| LoRA en el editor | `app/services/loras.py` | Listar adaptadores y resolver uno: base y revisión exactas → motor compatible + `LoraSpec` (ruta del servidor e intensidad) |
| Efectos | `app/services/effects/` | `gradient_map.py`: mapa de degradado con Pillow (ADR 0017), seis paletas o tres colores propios, intensidad hasta 5 **focos** en Superponer opcionales, blancos o de color, y la **protección del jugador principal** (`subject.py`: máscara de Apple Vision con caché de 8 fotos; ADR 0018); determinista y sin persistencia. `focus.py`: cara principal con Apple Vision (caras + región de atención, la mayor cara enfocada), con respaldo si Vision no está |
| Pronósticos | `app/services/pronosticos/` | Catálogo de 30 equipos (nombre, abreviatura y colores editables) y renderizador determinista con Pillow: diagonal con los colores, logos normalizados con contorno y marco. Los PNG viven fuera de Git en `storage/pronostico_logos/` |
| Frontend compilado | `app/frontend.py` | Solo con `FLUX_STUDIO_SERVE_FRONTEND` (`make start`, ADR 0012): sirve `frontend/dist` en el mismo origen que la API, con vuelta a `index.html` para las rutas del cliente; `/api/*` desconocido sigue siendo 404 JSON |
| Trabajos | `app/services/jobs/{manager,work}.py` | Cola, worker, cancelación, emisión a los suscriptores SSE y política de reinicio; el protocolo `JobWork` separa lo que hace cada tipo de trabajo (`GenerationWork`, `TrainingWork`). Mientras haya trabajos en cola o en marcha, mantiene el Mac despierto con `SleepGuard` (`services/system/sleep_guard.py`: `caffeinate -i -w <pid>`, B-22) y no lo suelta hasta 2 min después de vaciarse la cola, para cubrir el hueco entre trabajos encadenados (B-25) |
| Ediciones | `app/services/generations.py` | Crear una edición (validar, guardar, encolar) y leer el historial; guarda el original y fija el tamaño de la copia de trabajo (`max_input_side`, ADR 0014) |
| Datasets | `app/services/datasets.py`, `app/services/maintenance.py` | Gestor de datasets (crear, llenar, exportar al layout de mflux) y limpieza de `storage/` que respeta lo que los datasets referencian (ADR 0009) |
| Presets y lotes | `app/services/{presets,batches}.py`, `app/domain/batches.py` | B-40 (ADR 0019): presets con nombre (`angle?` + `effect?`) y lotes de imágenes subidas con `external_ref`; cada imagen es un trabajo de la cola única (`BatchItemWork`): con ángulo, una `Generation` que corre `GenerationWork` y queda en el historial; sin él, `apply_effect` y el resultado como asset. El estado del lote y de cada imagen sale de sus jobs; `rerun` sustituye el resultado de una imagen |
| Entrenamiento | `app/services/training.py`, `app/services/training_runner.py` | Lanzar/reanudar/borrar runs, catálogo de bases entrenables y el subproceso que ejecuta mflux (protocolo JSON por stdout, SIGTERM → checkpoint) |

### Endpoints

| Método | Ruta | Respuesta | Notas |
|---|---|---|---|
| GET | `/health` | `HealthResponse` | |
| GET | `/system/resources` | `SystemResourcesResponse` | Síncrono (psutil) |
| GET | `/models` | `ModelsResponse` | `simulated_engine_available`; cada modelo publica `engine_spec` (B-02) y su runtime (`available` si están las dependencias de ML y los pesos) |
| POST | `/generations` | 202 `GenerationResponse` | multipart: `image`, `prompt`, `model_preference` (`auto`/`quality`/`fast`/`angles`/`cloud`), `parameters` (JSON), opcional `max_input_side` (lado mayor de la copia de trabajo, 64–4096; ADR 0014), opcional `lora` (JSON `{adapter_id, scale}`, intensidad 0–2) opcional `angle` (`left45`/`right45`/`low30`/`high30`/`high60`/`left45low30`/`right45low30`/`left45high30`) y opcional `effect` (JSON `{palette | colors, intensity, foci}`: efecto de color aplicado al resultado **con cualquier motor**; un foco sin `x`/`y` va a la cara principal del resultado; paleta desconocida 404, efecto mal formado 422). Con `lora`, el motor lo decide la base del adaptador (ADR 0011). `angles` (ADR 0013) exige `angle`, no admite `lora` y no usa la instrucción; `cloud` (ADR 0015) solo se elige explícitamente y no admite `lora`. Errores 409 `not_installed`, 409 `conflict` (QUALITY con LoRA, FAST con un adaptador de otra base, revisión distinta, ángulos con LoRA, nube con LoRA), 413 y 422 `invalid_input` (adaptador inexistente o mal formado, `angles` sin ángulo, ángulo con otro motor, `max_input_side` fuera de rango) |
| GET | `/jobs/{id}` | `JobResponse` | Estado vivo (memoria) o guardado |
| GET | `/jobs/{id}/events` | SSE `job` | Estado actual, después cada cambio; cierra al llegar a un estado terminal; *keep-alive* cada 15 s |
| POST | `/jobs/{id}/cancel` | 202 `JobResponse` | 409 si ya terminó |
| GET | `/history?limit&offset` | `HistoryPage` | Más recientes primero; incluye las fallidas y las canceladas |
| GET | `/history/{id}` | `GenerationResponse` | |
| DELETE | `/history/{id}` | `DeletionResult` | Borra la edición: su trabajo (debe estar terminado; 409 si no) y sus archivos de entrada, salida y miniaturas |
| DELETE | `/history` | `DeletionResult` | Borra todas las ediciones terminadas; 409 si hay alguna en cola o en marcha |
| GET | `/assets/{id}[?download=true]` | binario | `inline` o `attachment` con el nombre sugerido; `immutable` |
| GET | `/maintenance/storage` | `StorageUsage` | Espacio del directorio y contenido sin referenciar (B-04) |
| POST | `/maintenance/cleanup` | `CleanupResult` | Borra huérfanos (archivos sin fila, filas sin referencia de generación ni de dataset); 409 con trabajos en marcha (ADR 0009) |
| GET | `/datasets?limit&offset` | `DatasetPage` | Datasets, más recientes primero; cada uno con `item_count` |
| POST | `/datasets` | 201 `DatasetResponse` | Crea un dataset vacío (`name`, `mode` txt2img/edit, `notes` opcional) |
| GET | `/datasets/{id}` | `DatasetResponse` | |
| DELETE | `/datasets/{id}` | `DeletionResult` | Borra el dataset con sus ítems, sus archivos y el export; 409 si hay entrenamientos que lo usan |
| GET | `/datasets/{id}/items?limit&offset` | `DatasetItemsPage` | Ítems en orden de posición, con assets y miniaturas |
| POST | `/datasets/{id}/items` | 201 `DatasetItemResponse` | multipart: `image` (objetivo), `caption`, `context` (obligatorio en modo edición). Errores 413 y 422 `invalid_input` |
| DELETE | `/datasets/{id}/items/{item_id}` | `DeletionResult` | Borra el ítem y sus archivos |
| POST | `/datasets/{id}/export` | `ExportResult` | Escribe el layout de mflux en `storage/dataset_exports/{id}/` (lo reconstruye desde cero); 422 si el dataset está vacío |
| GET | `/trainings/bases` | `TrainableBaseInfo[]` | Bases entrenables con su revisión de HF verificada y si están instaladas |
| GET | `/trainings?limit&offset` | `TrainingPage` | Runs, más recientes primero, con su trabajo, adaptador y último checkpoint |
| GET | `/trainings/{id}` | `TrainingResponse` | |
| POST | `/trainings` | 202 `TrainingResponse` | Lanza un run: `dataset_id`, `base_model`, `rank`, `learning_rate`, `num_epochs`, `batch_size`, `max_resolution`, `seed`, `save_frequency`. Reexporta el dataset; 409 sin pesos; 422 validaciones |
| POST | `/trainings/{id}/resume` | 202 `TrainingResponse` | Run nuevo con la misma receta desde el último checkpoint; 409 si el run sigue en marcha; 422 sin checkpoint |
| DELETE | `/trainings/{id}` | `DeletionResult` | Borra el run con su adaptador, config y checkpoints; 409 si sigue en marcha |
| GET | `/loras` | `LoraSummary[]` | Adaptadores aplicables, más recientes primero: dataset, base, rango, licencia y el único motor compatible (`engine_id`, `engine_installed`) |
| GET | `/effects/palettes` | `EffectPalettesResponse` | Paletas del efecto de color (paradas de sombras a luces e intensidad habitual), punto medio de las personalizadas, intensidad por defecto y tamaño y fuerza del foco por defecto (B-29) |
| GET | `/effects/saved-palettes` | `SavedPaletteResponse[]` | Paletas de tres colores guardadas por la persona usuaria (nombre, `colors`, `intensity`), de más antigua a más reciente (B-39) |
| POST | `/effects/saved-palettes` | 201 `SavedPaletteResponse` | JSON `{name (1–40), colors {shadows, midtones, highlights}, intensity}`; los colores se guardan en minúsculas; 422 nombre vacío/largo, color mal formado o intensidad fuera de rango |
| DELETE | `/effects/saved-palettes/{id}` | 204 | 404 si no existe |
| POST | `/effects/focus` | `EffectFocusSuggestion` | Multipart con `image`. `{x, y, source, faces, candidates}` con el punto (0–1) donde poner el foco: `face` (cara principal), `saliency` (centro de la región de atención) o `center` (nada detectado o sin Vision); `candidates` son las caras detectadas (`{x, y, size}`, hasta 8, la más probable primero) para poder elegir otra; 413 y 422 como en `render` |
| POST | `/effects/render-batch` | ZIP | Multipart: `images` (hasta 30) y los mismos campos de paleta, `intensity` y `foci` que `render`; un foco sin `x`/`y` va a la cara principal de cada foto. Devuelve `efectos.zip` con un PNG por foto (`<nombre>-efecto-<paleta>.png`); no se guarda nada. 404 paleta desconocida; 422 si falla una foto (el mensaje la nombra) o hay más de 30 |
| POST | `/effects/render` | PNG | Multipart: `image` (PNG, JPEG, WebP o AVIF), `palette` **o** `shadows`+`midtones`+`highlights` (`#RRGGBB`) e `intensity` 0–1 y, para los focos, `foci`: lista JSON de hasta 5 `{x, y, size, strength, ratio, color?}` y, opcional, `protect_subject` 0–1 (cuánto conserva el jugador principal sus colores) (`x`/`y` 0–1 obligatorios aquí, `size` 0–1 del lado largo, `strength` 0–1, `ratio` 0,25–4 = ancho/alto del resplandor; 1 es redondo; donde dos focos se solapan gana el más fuerte). Sin persistencia: el PNG vuelve con el tamaño original; 404 paleta desconocida, 413 archivo grande, 422 imagen ilegible, colores incompletos o mal formados e intensidad fuera de rango |
| GET | `/pronosticos/teams` | `PronosticoTeamsResponse` | Equipos (con `has_logo`) y formatos disponibles con su tamaño en píxeles (B-37) |
| GET | `/pronosticos/logos/{slug}` | binario | PNG normalizado del equipo, para los selectores; 404 si no existe o falta el archivo. Nunca recibe rutas |
| POST | `/pronosticos/batch` | `PronosticoBatchResponse` (202) | `{teams, aspect, split, gradient?, both_orders?, text?…}`: genera en un hilo una imagen por cada pareja de los equipos (A-B, sin B-A; hasta 406, o el doble con `both_orders`) en un ZIP temporal. Un solo lote a la vez: 409 si hay otro en marcha o falta algún logo (`not_installed`); 404 equipo desconocido; 422 equipos repetidos o menos de dos |
| GET | `/pronosticos/batch/{id}` | `PronosticoBatchResponse` | `status` (`running`/`completed`/`cancelled`/`failed`), `total`, `done` y `error`; la pantalla lo sondea cada 0,5 s. 404 si no existe |
| GET | `/pronosticos/batch/{id}/download` | ZIP | `pronosticos.zip` con `<local>-vs-<visitante>-<formato>.png`; 409 si no está completo |
| DELETE | `/pronosticos/batch/{id}` | 204 | Cancela un lote en marcha o descarta el terminado y su ZIP (en la carpeta temporal del sistema; también se borra al apagar la app) |
| POST | `/pronosticos/render` | PNG | `{left, right, aspect, split, left_color?, right_color?, gradient?, text?, text_size?, text_x?, text_y?, text_color?}` con `aspect` `16:9` (1920×1080), `1:1` (1080×1080) o `3:5` (1080×1800), `split` `diagonal`/`zigzag`/`wave` y colores `#RRGGBB` opcionales (sin ellos se ajusta el contraste); `gradient` (por defecto `false`) hace que cada lado pase de un tono más claro arriba a uno más oscuro abajo; `text` (opcional, hasta 3 líneas y 80 caracteres) se dibuja centrado sobre los logos, con `text_size` (×0,3–3), `text_x`/`text_y` (±0,5 del ancho/alto) y `text_color`. Sin persistencia: el PNG vuelve en la respuesta con `Content-Disposition`; 404 equipo desconocido, 409 `not_installed` sin logo, 422 mismo equipo, formato/corte inválido o color mal formado |
| GET | `/presets` | `PresetResponse[]` | Presets por nombre (sin mayúsculas ni tildes). Cada uno con `angle`, `effect`, `uses_angle_engine` y `estimated_seconds_per_image` (900 con ángulo, estimado a partir de B-42; 2 sin él, medido en el M4) (B-40) |
| POST | `/presets` | 201 `PresetResponse` | JSON `{name (1–60), angle?, effect?}`; 422 sin ángulo ni efecto o efecto mal formado; 404 paleta desconocida; 409 si otro preset tiene el mismo nombre (sin distinguir mayúsculas ni tildes) |
| PUT | `/presets/{id}` | `PresetResponse` | Mismo cuerpo; los lotes ya creados conservan su copia. 404/409/422 como al crear |
| DELETE | `/presets/{id}` | 204 | 404 si no existe; los lotes conservan su copia |
| POST | `/batches` | 202 `BatchResponse` | Multipart: `preset_id`, `images` (1–50), `refs` (lista JSON del mismo tamaño, cada una de 1–200 caracteres), `label?` (≤120) y `source?` (≤60). Valida todas las imágenes antes de guardar ninguna. 404 preset; 409 `not_installed` si el preset usa ángulo y no hay motor; 413 y 422 nombran la imagen; 422 si `refs` no cuadra |
| GET | `/batches?limit&offset` | `BatchPage` | Más recientes primero, con sus imágenes |
| GET | `/batches/{id}` | `BatchResponse` | `status` (`queued`/`running`/`completed`/`partial`/`failed`/`cancelled`), copia del preset, `total`/`done`/`failed`, `estimated_seconds_remaining`, `editor_path` (`/lotes/{id}`) e `items` con `external_ref`, estado, paso del motor, error, ids de entrada, miniatura y resultado, `generation_id` (con ángulo) y `override` |
| POST | `/batches/{id}/cancel` | 202 `BatchResponse` | Cancela lo que sigue en cola; lo que está en marcha para en su siguiente punto de control |
| POST | `/batches/{id}/items/{item_id}/rerun` | 202 `BatchItemResponse` | Cuerpo opcional `{angle?, effect?}`: sustituye al preset solo en esa imagen (vacío = otra vez con el preset). Borra el resultado, el job y la edición anteriores. 409 si la imagen sigue en marcha o falta el motor de ángulos |
| DELETE | `/batches/{id}` | `DeletionResult` | 409 si sigue en marcha; borra imágenes, resultados, jobs y las ediciones de ángulo del historial |

OpenAPI en `http://127.0.0.1:8000/docs`.

### Ciclo de vida de un trabajo

```text
POST /generations
  validar instrucción, tamaño de subida y `max_input_side` → resolver el provider (409 si no hay;
  con `lora`, el de la base del adaptador tras comprobar su revisión) → Pillow: formato real y lados
  → guardar la entrada ORIGINAL y su miniatura → Job(queued) + Generation en SQLite → foto de la
  respuesta → cola
worker
  preparing → (se guarda el motor) → loading_model → copia de trabajo reducida y orientada
  (ADR 0014; nunca amplía) → running (paso n/N, solo en memoria y SSE)
  → saving (resultado PNG y miniatura WebP) → completed
  ├─ cancel: si sigue en la cola → cancelled al momento; si ya empezó → marca → Cancelled en el siguiente punto de control
  ├─ ProviderError(kind) → failed con ese kind
  └─ otra excepción → failed `inference` (se registra en el log)
arranque
  todo trabajo no terminal → failed `interrupted` (no se relanza). ADR 0006
```

### Ciclo de vida de un lote (B-40, ADR 0019)

```text
POST /batches
  preset existe (404) → si usa ángulo, motor de ángulos (409) → todas las imágenes: tamaño (413)
  y contenido (422, con su nombre) → por imagen: entrada + miniatura, Job(queued) y, con ángulo,
  Generation (comparte la entrada) → lote + ítems en una transacción → copia del preset → cola
worker (BatchItemWork, una imagen)
  con ángulo: GenerationWork (motor de ángulos + efecto) → el ítem apunta al resultado de la edición
  sin ángulo: preparing → running → apply_effect (foco sin posición = cara principal de esa imagen)
  → saving → resultado PNG + miniatura
estado
  ítem = su job (preparing/loading/running/saving → running); lote = combinación de los ítems
  (`partial` si terminó con alguna completada y otras falladas o canceladas)
rerun
  ítem terminado → job nuevo (y edición nueva si hay ángulo) → se borran job, edición y resultado
  anteriores (la entrada se conserva)
arranque
  imágenes sin terminar → failed `interrupted`; se relanzan una a una con rerun
```

Las ediciones de un lote comparten la entrada con su imagen: el historial no las borra
(`DELETE /history/{id}` da 409 y «Borrar todas» las salta) y se van al borrar el lote. La limpieza
de `storage/` cuenta `batch_items` como referencias y espera a que no haya ediciones ni imágenes de
lote en marcha.

### Ciclo de vida de un entrenamiento (Fase 6)

```text
POST /trainings
  dataset existe y con ítems → la base admite el modo del dataset y tiene pesos (409 si no)
  → reexporta el layout del dataset → escribe config.json (la receta) → Job(queued, kind=training)
  + TrainingRun en SQLite → TrainingWork a la cola
worker (TrainingWork)
  libera el motor residente → loading_model → lanza el subproceso (`python -m app.services.training_runner`)
  → running (cada paso llega como línea JSON por stdout) → al terminar extrae el adaptador del
  último checkpoint y registra la fila en lora_adapters → saving → completed
  ├─ cancel: SIGTERM al subproceso → el runner lanza StopTrainingException en el siguiente paso
  │  y mflux guarda un checkpoint → cancelled (el run queda reanudable)
  ├─ el subproceso reporta error (memoria/config/inferencia) o muere → failed con ese kind
  └─ un watcher termina el subproceso aunque deje de emitir líneas; si el checkpoint tarda más
     de 120 s en guardarse, se mata
arranque
  igual que las ediciones: un entrenamiento no terminal → failed `interrupted`
resume (POST /trainings/{id}/resume)
  run terminal + checkpoint existente → run NUEVO con la misma receta que continúa desde él;
  sigue escribiendo checkpoints en el directorio del run original (mflux no deja sobreescribir
  el output_path de un checkpoint)
almacenamiento
  storage/training_runs/{run_id}/config.json · storage/training_runs/{run_id}_<timestamp>/checkpoints/
  (mflux añade el sufijo de tiempo a runs nuevos) · storage/lora_adapters/{run_id}/NNN_adapter.safetensors
```

Cada base entrenable registra su repositorio y revisión de HF (verificadas contra la API de HF,
2026-12-07) y cada adaptador hereda base, revisión, modo, rank y licencia (plan §7).

### Esquema SQLite (migraciones 1 a 7)

Migración 1: `assets` (id, kind, rel_path, mime_type, size_bytes, width, height, sha256, filename, created_at) · `jobs` (id, status, step, total_steps, error_kind, error_message, created_at, started_at, finished_at) · `generations` (id, job_id, input_asset_id, input_thumbnail_id, output_asset_id, output_thumbnail_id, prompt, model_preference, parameters_json, engine_id, engine_name, simulated, seed_used, duration_ms, created_at).

Migración 2 (Fase 6): `jobs.kind` (`generation`/`training`) · `datasets` (id, name, mode, notes, created_at, updated_at) · `dataset_items` (id, dataset_id, position, context_asset_id, context_thumbnail_id, target_asset_id, target_thumbnail_id, caption, created_at) · `training_runs` (id, job_id, dataset_id, mode, base_model, base_revision, config_json, created_at, updated_at) y `lora_adapters` (id, run_id, base_model, base_revision, mode, rank, rel_path, size_bytes, license, created_at). Las imágenes de dataset son assets `input` en `storage/inputs/`; los adaptadores y checkpoints viven en `storage/lora_adapters/` y `storage/training_runs/` sin ser assets (ADR 0010).

Migración 3 (Fase 6): `generations.lora_adapter_id` y `generations.lora_scale`, sin clave foránea: el historial conserva que se usó un adaptador aunque se borre su entrenamiento (ADR 0011).

Migración 4: `generations.angle`, el ángulo de cámara de una edición del motor de ángulos (ADR 0013; `NULL` en el resto).

Migración 5: `generations.effect_json`, el efecto de color aplicado al resultado (B-39; `NULL` si no hubo; el JSON admite `foci[].color` y `protect_subject`, que faltan en las filas antiguas y se leen como blanco y 0). `GenerationWork` lo aplica con `services/effects/apply.py` entre el motor y el guardado; solo se guarda la imagen con el efecto.

Migración 6: `effect_palettes` (id, name, shadows, midtones, highlights, intensity, created_at), las paletas guardadas (B-39). El editor manda una paleta guardada como sus tres `colors`, sin referencia a la tabla: borrarla no cambia el historial.

Migración 7 (B-40): `presets` (id, name, angle, effect_json, created_at, updated_at; índice único sobre `name COLLATE NOCASE`, y el servicio además compara sin tildes) · `batches` (id, label, source, preset_json con la copia del preset, created_at) · `batch_items` (id, batch_id, position, external_ref, job_id, input/output asset y miniatura, generation_id sin clave foránea, override_json, created_at, updated_at). `jobs.kind` gana `batch_item` (imágenes solo con efecto; las de ángulo son `generation`).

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

### LoRA en las ediciones (Fase 6, ADR 0011)

Cada adaptador se aplica **solo a su base exacta**: los del destilado klein-4B en FAST y los
de klein-base-4B (todos los de edición) en `KleinBaseProvider`
(`app/services/inference/klein_base.py`). QUALITY no admite adaptadores.

- mflux fusiona el LoRA en los pesos al cargar (`lora_paths`, `lora_scales`). El provider
  recuerda qué adaptador e intensidad tiene cargados y **recarga** si la edición pide otros
  (o ninguno).
- **Klein Base:** q4 y **text encoder completo** (el pequeño rompe sus ediciones: ignora la
  referencia; medido en el M4); ≤512 tokens; hasta 50 pasos (50 por defecto) y
  guidance 1–4 (1 por defecto); salida ≤1 MP con la referencia reescalada a ese tamaño. Auto
  no lo elige nunca. Medido: 512² y 50 pasos con adaptador en ~5 min con mflux directo
  (`benchmarks/2026-12-06-lora-train-fase-b.md`); vía API, ~5 min 14 s (~6 s/paso). Las paradas
  de minutos que se vieron eran el reposo del Mac (B-21; B-22 para impedirlo).
- **Verificado vía API en el M4 (2026-12-07):** adaptador de edición de Klein Base (512², 50
  pasos: conserva la imagen y aplica la instrucción) y adaptador txt2img del destilado en FAST
  (512², 4 pasos, 32 s incluida la recarga del motor). 120/120 claves aplicadas en ambos.
- El archivo del adaptador se resuelve desde el registro (`storage/lora_adapters/…`), nunca
  desde el cliente. Si falta al ejecutar, la edición falla con `not_installed`.

## Motor en la nube (B-32, ADR 0015)

`CloudflareProvider` (`app/services/inference/cloudflare.py`) implementa `EditProvider` para
ejecutar FAST en Cloudflare Workers AI. No usa `ResidentSlot` ni mflux:

- **Solo explícito:** `resolve("cloud")`; Auto nunca lo elige. Sin credenciales → 409
  `not_installed`, sin caer al simulador.
- **Petición:** multipart a `@cf/black-forest-labs/flux-2-klein-4b` con `prompt`, `width`,
  `height`, `seed`, `guidance` e `input_image_0`. 4 pasos fijos y guidance 1,0; `steps` no se
  envía.
- **Referencia y salida:** reutiliza `resize_for_work` (ADR 0014) para dejar la referencia en
  <512 px; la salida conserva el tamaño de trabajo (256–1920, múltiplos de 16).
- **Progreso:** `running()` sin pasos; la UI no dibuja barra.
- **Errores:** 401/403 → `auth`, 429 → `quota`, 400 → `invalid_input`, 5xx/timeout → `inference`
  (con un reintento); cancelación por sondeo.
- **Sin LoRA ni ángulos** (409). Credenciales en `FLUX_STUDIO_CLOUDFLARE_*` o sin prefijo; nunca
  se registran. Licencia BFL ToS; Cloudflare declara *zero data retention*.
- **Verificado** con una llamada real desde la app (1200×800 → 1024×688), sin pasos inventados;
  tests con `httpx.MockTransport`.

## Frontend

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Shell | `App.vue`, `components/layout/` | Riel (resaltado también en las subpáginas), barra superior con `EngineStatus` y sondeo de `/health` |
| Rutas | `router/index.ts` | `/editor` (`fullBleed`), `/history`, `/history/:id`, `/pronosticos` (`fullBleed`), `/efectos` (`fullBleed`), `/lotes`, `/lotes/:id`, `/presets`, `/models`, `/settings` |
| Editor | `modules/editor/` | `ImageStage`, `BeforeAfter`, `EditorSidebar`, `JobStatusBar` y lógica pura (`imageInput`, `engineResolution`, `workingSize`, `parameters`, `labels`) |
| Historial | `modules/history/`, `views/History*View.vue` | Hoja de contactos con miniaturas y detalle con comparador, datos y descarga |
| Motor | `services/generation/` | `GenerationEngine` + `EngineError{kind}`; `apiEngine`: subida, SSE (`job`), cancelación confirmada y reconexión tolerante (se rinde tras 3 errores seguidos) |
| Estado | `stores/{system,models,editor,history,datasets,trainings,loras,pronosticos,effects,presets,batches}.ts` | Pinia; `batches` sondea cada 2 s el lote abierto (y la lista) mientras quede algo en marcha; `history` pagina con «Cargar más» y descarta duplicados; `pronosticos` guarda la selección y el object URL del PNG |
| API | `services/api.ts`, `types/api.ts` | Único acceso a la red; `ApiError{kind, status, serverKind}`; `assetUrl(id, download?)`, `jobEventsUrl(id)` y `pronosticoLogoUrl(slug)` |
### Pantallas

| Ruta | Contenido | Datos |
|---|---|---|
| Editor | Lienzo, panel lateral y barra de estado (progreso por pasos solo mientras se edita, cancelar, errores con solución, «Ver en Historial», descarga). El motor va primero y decide lo que sigue (ángulo, o instrucción y LoRA). El adaptador LoRA vive en «Ajustes avanzados» y solo aparece si hay adaptadores: adaptador (o ninguno) e intensidad 0–2; con uno elegido, el motor queda fijado al compatible (`resolveLoraEngine`), los botones de motor se sustituyen por una línea con «Quitar LoRA» y los parámetros parten de los valores por defecto de ese motor. Selector «Tamaño de trabajo» (Automático o 512–4096 px; ADR 0014). `loadFromGeneration` abre en el editor una edición del historial (B-13). La opción «Nube» avisa de que la imagen sale del equipo y de la cuota (ADR 0015) | `GenerationEngine` → API; `/models` para resolver el motor; `/loras` al abrir el editor |
| Historial | Miniaturas (el resultado o el original atenuado), instrucción, fecha, estado (Completada, Falló, Interrumpida, Cancelada, En curso) y si es simulado; borrar una a una (confirmación en dos pasos sobre la tarjeta) y «Borrar todas» | `/history` (se recarga en cada visita; el borrado quita la tarjeta sin recargar) |
| Detalle | Comparador o imagen original, error con solución, motor, semilla, parámetros, duración y descarga. «Seguir editando el resultado» (el resultado pasa a ser la entrada; tras un ángulo, motor Fast) y «Repetir con otros ajustes» (el original con su instrucción, motor, ángulo, LoRA si sigue existiendo y parámetros; la semilla vuelve a aleatoria) | `/history/{id}`; `/assets/{id}` para descargar la imagen y pasarla al editor |
| Efectos | Subir una foto, elegir una paleta (o «Personalizada» con tres colores) e intensidad; casilla «Foco de luz» con tamaño y fuerza, marcador sobre la foto y clic para moverlo (arranca en la cara principal detectada); vista previa con «Resultado/Original» y «Descargar PNG». Se regenera tras una pausa de 150 ms (solo gana la última petición); validación de la foto con `imageInput` | `/effects/palettes`, `/effects/focus` y `/effects/render` (blob) |
| Pronósticos | Vista previa grande del enfrentamiento, dos selectores con logo, «Intercambiar lados», formato (16:9, 1:1, 3:5) y «Descargar PNG». La imagen se regenera al cambiar la selección (solo la última petición gana); los equipos sin logo no aparecen | `/pronosticos/teams`, `/pronosticos/render` (blob), `/pronosticos/logos/{slug}` y, en modo «Lote» (equipos marcados, progreso y «Descargar ZIP»), `/pronosticos/batch*` |
| Lotes | Lista (nombre o preset, n/total, estado, fecha) y «Nuevo lote» (preset, imágenes y nombre; las referencias son los nombres de archivo). El detalle muestra la copia del preset, estado, n/total, fallos, tiempo restante estimado y, por imagen, antes y después, `external_ref`, estado, paso del motor, error, «Descargar», «En el historial» (con ángulo) y «Retocar esta imagen» (los mismos controles del preset, con «Aplicar a esta imagen» o «Repetir con el preset»); «Cancelar lote» / «Borrar lote» en dos pasos | `/batches*`, `/presets`, `/effects/palettes`, `/effects/saved-palettes`, `/assets/{id}` |
| Presets | Lista con resumen («Ángulo … · Ámbar 66 % · foco de luz»), tiempo por imagen e insignia «Ángulo»; crear y editar con `TreatmentFields` (ángulo, paleta o «Mis paletas», intensidad, un foco en la cara principal con tamaño, fuerza y color, proteger al jugador); borrar en dos pasos | `/presets`, `/effects/palettes`, `/effects/saved-palettes` |
| Modelos / Ajustes | Sin cambios desde la Fase 1 | `/models`, `/system/resources`, `/health` |

## Contratos FE ↔ BE

Los schemas Pydantic son la fuente. `scripts/dump_openapi.py` vuelca el OpenAPI a
`frontend/src/types/openapi.json` y `openapi-typescript` genera `frontend/src/types/api.gen.ts`;
`frontend/src/types/api.ts` reexporta alias con nombres estables (ADR 0008). `make api-types`
regenera y `make check` falla si los generados no están al día. Cuidado con:

- Los enums `JobStatus` y `ErrorKind`.
- Los límites de imagen de subida (`imageInput.ts` frente a `Settings`) y el payload de parámetros.
- La spec de parámetros por motor (`engine_spec` en `/models` ↔ los tipos generados), que el editor consume en `parameters.ts` (`effectiveSpecs`, `pinParameters`).

## Red y seguridad

- El backend escucha solo en `127.0.0.1:8000`; Vite, en `localhost:5173` con `strictPort`. CORS solo en `development` (ADR 0002).
- El cliente nunca pasa rutas. Los nombres de archivo del cliente se reducen a un nombre seguro (`safe_stem`) y solo se usan para el nombre sugerido de la descarga.
- Las imágenes se validan por su contenido. Los límites de tamaño y de lados se comprueban antes de decodificar los píxeles.
