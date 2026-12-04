# Arquitectura (estado actual)

> Describe lo **construido**. La arquitectura objetivo está en `FLUX_STUDIO_PLAN.md` §3–§6.
> Última revisión: 2026-12-04 (fin de la Fase 2).

## Vista general

```text
Navegador ── http://localhost:5173 ──► Vite dev server (frontend/)
   │                                     Vue 3 SPA
   │                                     App.vue: AppRail + topbar(EngineStatus) + RouterView
   │                                     stores (Pinia) → useRemote → services/api.ts
   │                                     stores/editor → services/generation (GenerationEngine)
   │                                       └─ mockEngine (solo en desarrollo; Fase 3: API + SSE)
   │
   └── fetch http://127.0.0.1:8000/api/v1 ──► Uvicorn → FastAPI (backend/)
                                               CORSMiddleware (solo development)
                                               /api/v1 → health · system · models
                                               services/system (psutil) · services/models (registro estático)
```

Monolito modular, un solo proceso de API. Todavía no hay base de datos, almacenamiento, jobs ni modelos reales.

## Backend

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Arranque | `app/__main__.py`, `app/main.py` | `create_app(settings)`: guarda settings en `app.state`; CORS solo en development |
| Configuración | `app/core/config.py` | `Settings` (prefijo `FLUX_STUDIO_`) |
| API | `app/api/v1/{health,system,models}.py`, `router.py`, `app/api/deps.py` | Routers finos; `SettingsDep` |
| Schemas | `app/schemas/{health,system,models}.py` | Contratos públicos; espejo en `frontend/src/types/api.ts` |
| Dominio | `app/domain/models.py` | `ModelDefinition`, `ModelRuntime` y enums (`ModelProfile`, `Capability`, `Verification`, `RuntimeStatus`) |
| Servicios | `app/services/system/resources.py` | Plataforma (chip vía `sysctl`, cacheado) y memoria (psutil) |
| | `app/services/models/registry.py` | Catálogo estático y estado de runtime (siempre `not_installed` hasta la Fase 4) |

### Endpoints

| Método | Ruta | Respuesta | Notas |
|---|---|---|---|
| GET | `/api/v1/health` | `HealthResponse` | Fase 0 |
| GET | `/api/v1/system/resources` | `SystemResourcesResponse` (`platform`, `memory`) | Endpoint síncrono (lo ejecuta el threadpool); `available_bytes` = estimación de psutil (en macOS: inactiva + libre) |
| GET | `/api/v1/models` | `ModelsResponse` (`models[]` con `runtime`) | `null` = sin verificar; un test impide declarar licencia, origen o memoria en modelos `unverified` |

OpenAPI en `http://127.0.0.1:8000/docs`.

### Registro de modelos

| id | Perfil | Verificación | Runtime |
|---|---|---|---|
| `flux1-kontext-dev` | quality | unverified | not_installed |
| `flux2-klein-4b` | fast | unverified | not_installed |

No hay ningún modelo TRAINING registrado hasta la Fase 6.

## Frontend

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Shell | `App.vue`, `components/layout/` | Riel, barra superior con `EngineStatus`, contenido con scroll. Sondea `/health` cada 15 s; al recuperarse la API, recarga lo que falló |
| Rutas | `router/index.ts` | `meta.fullBleed` para pantallas de herramienta (Editor). `/editor` (por defecto), `/history`, `/models`, `/settings`; `/diagnostics` → `/settings`; las rutas desconocidas → `/editor`. `meta.title` alimenta la barra superior y el título del documento |
| Vistas | `views/*View.vue` | Vistas de ruta finas |
| Funcionalidades | `modules/models/` (`ModelEntry`, `labels.ts`), `modules/system/` (`MemoryMeter`) | Componentes de cada dominio |
| UI | `components/ui/` | `UiButton`, `UiBadge`, `UiPanel`, `AsyncState`. Ver [design.md](design.md) |
| Estado | `stores/system.ts`, `stores/models.ts`, `stores/editor.ts` | Pinia (setup stores). `editor` guarda la sesión de edición (imagen, instrucción, motor, parámetros y trabajo) para que la edición siga al cambiar de pantalla; un trabajo a la vez |
| Editor | `modules/editor/` | `ImageStage` (arrastrar y soltar, vistas, zoom), `BeforeAfter` (comparador), `EditorSidebar` (instrucción, motor, parámetros), `JobStatusBar` (progreso, errores, descarga); lógica pura en `imageInput.ts`, `engineResolution.ts`, `parameters.ts` y `labels.ts` |
| Motor de edición | `services/generation/` | Interfaz `GenerationEngine` + `EngineError{kind}` con el contrato de jobs del plan; `mockEngine.ts` solo en desarrollo. Ver ADR 0005 |
| Datos remotos | `composables/useRemote.ts` | Máquina de estados idle → loading → success \| error; refresca sin parpadeo y la última petición gana |
| API | `services/api.ts`, `types/api.ts` | Único acceso a la red; `ApiError{kind}` |
| Utilidades | `utils/format.ts` | `formatBytes` (GB binarios, como macOS), `formatPercent` |

### Pantallas

| Ruta | Contenido | Datos |
|---|---|---|
| Editor | Lienzo (soltar o elegir imagen, Original/Resultado/Comparar, zoom), panel lateral (instrucción, motor con explicación, semilla, ajustes avanzados), barra de estado (progreso por pasos, cancelar, error con solución, descarga) | `stores/editor` + `GenerationEngine`; registro de `/models` para resolver el motor |
| Historial | Estado vacío | — (Fase 3) |
| Modelos | Explicación de Auto y lista de modelos con perfil, estado, verificación y datos pendientes | `GET /models` (cargado al arrancar la app) |
| Ajustes | Medidor de memoria unificada (se refresca cada 5 s mientras la pantalla está abierta), equipo y conexión con la API | `GET /system/resources`, `/health` |

## Flujo de una edición (Fase 2)

```text
setImage(file) ─► imageInput: formato, tamaño, decodificación, dimensiones ─► vista previa
run() ─► GenerationEngine.run(request, onProgress, signal)
         queued → preparing → loading_model → running (paso n/N) → saving → completed
         ├─ cancel(): abort → cancelled (la imagen original no cambia)
         └─ EngineError{kind} → failed (mensaje + solución según el tipo) → Reintentar
completed ─► resultUrl (object URL) ─► comparador + descarga «<nombre>-editada.png»
```

Valores **provisionales** (sin verificar con modelos): límites de imagen (`imageInput.ts`) y parámetros (`parameters.ts`).

## Contratos FE ↔ BE

Los schemas Pydantic son la fuente; `frontend/src/types/api.ts` los replica a mano y cada tipo indica a qué schema corresponde. Hay tests en los dos lados. Si los contratos crecen (Fase 3), valorar generar los tipos desde el OpenAPI (ADR).

## Red y seguridad

- El backend escucha solo en `127.0.0.1:8000`; Vite, en `localhost:5173` con `strictPort`.
- CORS: `http://localhost:5173` y `http://127.0.0.1:5173`, únicamente en `development`. Ver [ADR 0002](decisions/0002-local-networking-and-config.md).
