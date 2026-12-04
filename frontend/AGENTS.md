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
  main.ts           bootstrap (Pinia + Router)
  App.vue           shell: barra superior + <RouterView>
  router/           rutas; vistas con lazy import
  services/api.ts   ÚNICO punto de acceso a la API (fetch tipado, ApiError)
  types/api.ts      espejo de los schemas Pydantic del backend
  views/            vistas de ruta
  assets/main.css   tokens de diseño (CSS custom properties) y estilos base
```

Estructura objetivo (se crea al llegar cada fase): `components/`, `modules/{editor,models,history,…}`, `stores/`, `layouts/` — ver `docs/FLUX_STUDIO_PLAN.md` §4.

## Reglas

- **Acceso a la API solo vía `services/api.ts`.** Los componentes nunca llaman a `fetch` directamente. Los errores se exponen como `ApiError` con `kind` (`network`, `timeout`, `http`, `parse`) para que la UI muestre mensajes accionables.
- **Tipos de la API en `types/api.ts`**, con un comentario que apunte al schema Pydantic espejo. Cambiar uno implica cambiar el otro.
- **Estados explícitos** en vistas con datos remotos: loading / success / error (y empty cuando aplique), modelados como unión discriminada.
- **No inventar progreso.** Solo mostrar porcentajes que el backend proporcione.
- **Estilos:** usa los tokens de `assets/main.css` (`--color-*`, `--space-*`, `--radius`); nada de colores o espaciados sueltos. Soportar claro y oscuro.
- **Sin librerías de UI, gráficas o edición de imagen** hasta que haya una necesidad demostrada (y ADR si es estructural).
- **Tests** junto al código en `__tests__/` (`*.spec.ts`). Mockea `api` con `vi.spyOn`, no la red.
- **Variables de entorno:** solo `VITE_*`, tipadas en `env.d.ts` y documentadas en `.env.example` y `docs/development.md`.
- Textos de UI en español.
