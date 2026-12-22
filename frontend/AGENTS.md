# AGENTS.md — frontend

Reglas específicas del frontend. Las generales están en [../AGENTS.md](../AGENTS.md).

## Stack

Vue 3 (`<script setup lang="ts">`) · TypeScript estricto · Vite · Vue Router · Pinia · Vitest + @vue/test-utils · ESLint + Oxlint · Prettier.

## Comandos (desde `frontend/`)

| Comando | Uso |
|---|---|
| `npm run dev` | Vite en `localhost:5173` (puerto fijo: CORS del backend depende de él) |
| `npm test` | Vitest una vez · `npm run test:watch` en modo watch |
| `npm run lint:check` / `npm run lint` | Lint sin / con autofix |
| `npm run format:check` / `npm run format` | Prettier |
| `npm run type-check` | `vue-tsc` |

## Estructura actual

```text
src/
  main.ts                bootstrap (Pinia + Router)
  App.vue                shell: AppRail + topbar (EngineStatus) + RouterView; sondeo de /health
  router/                rutas con meta.title; vistas con lazy import
  views/                 vistas de ruta finas (Editor, History, Pronósticos, Efectos, Batches, BatchDetail, Presets, Datasets, DatasetDetail, Trainings, Models, Settings)
  modules/<feature>/     componentes y helpers de cada dominio (editor/, history/, lora/, models/, system/, batches/)
  components/ui/         primitivas: UiButton, UiBadge, UiPanel, UiSegmented, AsyncState
  components/layout/     AppRail, EngineStatus, AppIcon
  stores/                Pinia setup stores: system, models, editor (sesión de edición, LoRA), history, datasets, trainings (SSE), loras, pronosticos, effects, presets, batches (sondeo)
  composables/           useRemote: máquina de estados de datos remotos
  services/api.ts        ÚNICO punto de acceso a la API (fetch tipado, ApiError)
  services/generation/   GenerationEngine (contrato de jobs) + apiEngine (POST /generations + SSE)
  services/jobStream.ts  EventSource mínimo para seguir un job (costura para tests)
  types/api.ts           alias públicos de la API (encima de types/api.gen.ts, generado)
  utils/                 formato (bytes, porcentajes, fechas)
  assets/main.css        tokens de diseño — ver docs/design.md
  __tests__/fixtures.ts  datos de prueba compartidos y scriptedEngine()
  __tests__/setup.ts     simula APIs del navegador que jsdom no tiene
```

## Reglas

- **Acceso a la API solo vía `services/api.ts`.** Los componentes nunca llaman a `fetch` directamente. Los errores se exponen como `ApiError` con `kind` (`network`, `timeout`, `http`, `parse`) para que la UI muestre mensajes accionables.
- **Tipos de la API en `types/api.ts`** (alias de `types/api.gen.ts`, que genera `openapi-typescript` desde el OpenAPI del backend; ADR 0008). `api.gen.ts` y `openapi.json` no se editan a mano: regenera con `make api-types` tras un cambio de schema, y actualiza los alias si el nombre público cambia.
- **Datos remotos = `useRemote` + `AsyncState`.** Los stores exponen `useRemote(...).state`; las vistas lo pintan con `<AsyncState>` (carga, error con reintento, vacío y éxito). No reinventes estados de carga en cada vista.
- **Estado compartido en stores** (`stores/`); estado local de una pantalla, en la propia vista.
- **No inventar progreso.** Solo mostrar porcentajes que el backend proporcione.
- **Editar = `GenerationEngine`.** El editor no sabe si el motor es simulado o real (lo decide el backend; `GET /models` lo indica con `simulated_engine_available`). Las imágenes del backend se muestran con `assetUrl(id)` y se descargan con `assetUrl(id, true)`. Los errores son `EngineError` con `kind`; el mensaje dice qué pasó y la solución sale de `errorHint[kind]` (no la repitas en el mensaje).
- **Nada de código solo para desarrollo en producción:** compruébalo con `import.meta.env.DEV` directamente (constante en tiempo de compilación), no a través de un helper.
- **Object URLs:** solo para la vista previa local de la entrada; quien lo crea lo revoca al reemplazarlo (`releaseImage`).
- **`useRemote` con función que se resuelve en cada carga:** `useRemote(() => api.x())`, nunca `useRemote(api.x)`, para que los espías de los tests funcionen.
- **Diseño:** sigue [docs/design.md](../docs/design.md). Solo tokens de `assets/main.css`; la interfaz es gris neutro y el color se reserva para estado y selección. Los datos desconocidos se muestran como «Pendiente de verificar».
- **Sin librerías de UI, gráficas o edición de imagen** hasta que haya una necesidad demostrada (y ADR si es estructural).
- **Tests** junto al código en `__tests__/` (`*.spec.ts`). Mockea `api` con `vi.spyOn`, no la red. Datos de prueba en `src/__tests__/fixtures.ts`. Para stores, `setActivePinia(createPinia())` en `beforeEach`; para timers, `vi.useFakeTimers()`.
- **Variables de entorno:** solo `VITE_*`, tipadas en `env.d.ts` y documentadas en `.env.example` y `docs/development.md`.
- Textos de UI en español.
