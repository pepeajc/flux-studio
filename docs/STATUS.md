# Estado del proyecto

> Documento vivo. Se actualiza al final de **cada** tarea (ver «Definición de terminado» en `AGENTS.md`).
> Los agentes lo cargan automáticamente (Claude Code vía `CLAUDE.md`, opencode vía `opencode.json`).

**Última actualización:** 2026-12-04
**Fase activa:** Fase 1 (shell de producto y contratos) → ✅ completada en la rama `feat/phase-1`; falta confirmar para pasar a la Fase 2.

## Siguiente paso

Fase 2 — Editor sin IA (ver `FLUX_STUDIO_PLAN.md` §7):

1. Carga y validación de imagen (formato y tamaño) con vista previa del original.
2. Campo de instrucción y selector Auto/Quality/Fast que lea el store `models`.
3. Panel de parámetros comunes y avanzados.
4. Comparador original/resultado con un provider *mock* solo en desarrollo, y descarga del resultado.
5. Decidir si los controles del editor (comparador, zoom, sliders) se hacen a mano o con una librería *headless* (ADR; ver ADR 0004).

## Progreso por fase

| Fase | Estado | Aceptación |
|---|---|---|
| 0 — Base de desarrollo | ✅ Hecha | FE y BE arrancan; Vue consulta `/health`; `make check` pasa |
| 1 — Shell y contratos | ✅ Hecha | Navegación funcional, estados de carga/error/vacío, comunicación real con la API |
| 2 — Editor sin IA | ⏳ Siguiente | — |
| 3 — Jobs y almacenamiento | — | — |
| 4 — Motor FAST | — | — |
| 5 — Motor QUALITY | — | — |
| 6 — LoRA Studio | — | — |

### Fase 1 — criterios

- [x] Navegación: Editor, Historial, Modelos, Ajustes (Diagnóstico integrado en Ajustes; `/diagnostics` redirige).
- [x] Sistema de diseño básico: tokens, `UiButton`, `UiBadge`, `UiPanel`, `AsyncState`; layout de herramienta adaptable al escritorio (comprobado a 1280 y 880 px, en oscuro y claro). Ver `docs/design.md`, ADR 0004.
- [x] Cliente API tipado ampliado; tipos frontend alineados con los schemas Pydantic.
- [x] `GET /api/v1/system/resources` (plataforma y memoria) y `GET /api/v1/models` (registro estático, sin ML, con los datos no verificados como `null`).
- [x] Pantallas de estado del sistema y de modelos con carga, error y vacío.
- [x] Estado del motor en la barra superior; sondeo de `/health` y recuperación automática al volver la API (verificado en el navegador parando y arrancando el backend).
- [x] Tests: backend 10, frontend 49. `make check` en verde.

## Bloqueos y riesgos abiertos

- Ninguno bloqueante.
- `npm audit`: 5 *moderate* en dependencias de desarrollo (`minimatch` ← `editorconfig` ← `@vue/test-utils`). La corrección exige una versión anterior incompatible; revisar en cada fase.
- psutil 7.2.2 expone `virtual_memory()`; la documentación de la rama principal de psutil ya habla de `memory_physical()`. Revisar al actualizar psutil.
- El riesgo principal sigue siendo la viabilidad de Kontext en el M4 (Fase 5). Ver `docs/research/README.md`.

## Registro de sesiones

| Fecha | Resumen |
|---|---|
| 2026-12-04 | Fase 0: scaffold FE/BE, health de punta a punta, Makefile, base de conocimiento para agentes. ADR 0001–0003. Publicado en github.com/pepeajc/flux-studio. |
| 2026-12-04 | Fase 1: shell de la app (riel, barra superior, 4 pantallas), sistema de diseño neutro, `/system/resources` y `/models`, `useRemote` y stores, recuperación automática al volver la API. ADR 0004. |
