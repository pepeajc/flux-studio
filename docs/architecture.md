# Arquitectura (estado actual)

> Describe lo **construido**. La arquitectura objetivo está en `FLUX_STUDIO_PLAN.md` §3–§6.
> Última revisión: 2026-12-04 (fin de Fase 0).

## Vista general

```text
Navegador ── http://localhost:5173 ──► Vite dev server (frontend/)
   │                                     Vue 3 SPA: App.vue → Router → DiagnosticsView
   │                                     services/api.ts (fetch tipado, timeout 5 s)
   │
   └── fetch http://127.0.0.1:8000/api/v1 ──► Uvicorn → FastAPI (backend/)
                                               CORSMiddleware (solo development)
                                               /api/v1 router → health
```

Monolito modular, un solo proceso de API. Aún no hay base de datos, almacenamiento, jobs ni modelos.

## Backend

| Pieza | Archivo | Notas |
|---|---|---|
| Factoría | `app/main.py` → `create_app(settings)` | Guarda `settings` en `app.state`; añade CORS solo si `environment == "development"` |
| Configuración | `app/core/config.py` → `Settings` | Prefijo `FLUX_STUDIO_`, lee `backend/.env`; `get_settings()` cacheado |
| Dependencias | `app/api/deps.py` → `SettingsDep` | Lee settings de `app.state` (inyectables en tests) |
| Router v1 | `app/api/v1/router.py` | Prefijo `/api/v1` |
| Arranque | `app/__main__.py` | `uvicorn` con host/puerto de settings; reload en development |

### Endpoints

| Método | Ruta | Schema | Fase |
|---|---|---|---|
| GET | `/api/v1/health` | `HealthResponse` (`status`, `app_name`, `version`, `api_version`, `environment`) | 0 |

Documentación interactiva en `http://127.0.0.1:8000/docs` con el backend arrancado.

## Frontend

| Pieza | Archivo | Notas |
|---|---|---|
| Bootstrap | `src/main.ts` | Pinia + Router |
| Shell | `src/App.vue` | Barra superior + `<RouterView>` |
| Rutas | `src/router/index.ts` | `/` → `/diagnostics` (temporal hasta el Editor) |
| Cliente API | `src/services/api.ts` | `api.getHealth()`; errores como `ApiError{kind}` |
| Tipos | `src/types/api.ts` | Espejo de `backend/app/schemas` |
| Diagnóstico | `src/views/DiagnosticsView.vue` | Estados loading / connected / error + reintento |
| Tokens | `src/assets/main.css` | Colores, espaciado, radios; claro/oscuro |

## Contratos FE ↔ BE

Los schemas Pydantic de `backend/app/schemas/` son la fuente; `frontend/src/types/api.ts` los replica a mano. Cada lado tiene tests. Si el número de contratos crece, valorar generar tipos desde el OpenAPI (registrar ADR).

## Red y seguridad

- Backend escucha solo en `127.0.0.1:8000`. Vite en `localhost:5173` (puerto estricto).
- CORS: `http://localhost:5173` y `http://127.0.0.1:5173`, únicamente en `development`. Ver [ADR 0002](decisions/0002-local-networking-and-config.md).
