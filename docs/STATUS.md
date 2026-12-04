# Estado del proyecto

> Documento vivo. Se actualiza al final de **cada** tarea (ver «Definición de terminado» en `AGENTS.md`).
> Los agentes lo cargan automáticamente (Claude Code vía `CLAUDE.md`, opencode vía `opencode.json`).

**Última actualización:** 2026-12-04
**Fase activa:** Fase 2 (editor sin IA) → ✅ completada en la rama `feat/phase-2`; falta confirmar para pasar a la Fase 3.

## Siguiente paso

Fase 3 — Backend de trabajos y almacenamiento (ver `FLUX_STUDIO_PLAN.md` §7):

1. Subida segura de imágenes (límites, validación MIME y formato real), almacenamiento local y miniaturas.
2. Job Manager asíncrono (un trabajo pesado a la vez) y `POST /generations`, `GET /jobs/{id}`, `GET /jobs/{id}/events` (SSE), `POST /jobs/{id}/cancel`.
3. SQLite con `Job`, `Generation` y `Asset`; historial persistente (`GET /history`) y pantalla Historial.
4. Implementar `GenerationEngine` contra la API (ADR 0005) con un *provider* simulado en el backend, y política explícita para los trabajos que queden a medias al reiniciar.

## Progreso por fase

| Fase | Estado | Aceptación |
|---|---|---|
| 0 — Base de desarrollo | ✅ Hecha | FE y BE arrancan; Vue consulta `/health`; `make check` pasa |
| 1 — Shell y contratos | ✅ Hecha | Navegación funcional, estados de carga/error/vacío, comunicación real con la API |
| 2 — Editor sin IA | ✅ Hecha | Flujo completo de UI con motor simulado; tests de componentes y servicios |
| 3 — Jobs y almacenamiento | ⏳ Siguiente | — |
| 4 — Motor FAST | — | — |
| 5 — Motor QUALITY | — | — |
| 6 — LoRA Studio | — | — |

### Fase 2 — criterios

- [x] Carga y validación de la imagen (PNG, JPEG o WebP; ≤ 20 MB; lado entre 64 y 4096 px; decodificación real). Selector de archivo y arrastrar y soltar. Límites **provisionales**.
- [x] Vista previa del original con zoom «Ajustar» o «100 %».
- [x] Instrucción (máx. 1000 caracteres, ⌘ + Intro).
- [x] Selector Auto/Quality/Fast con explicación del motor resuelto (`resolveEngine`), sin cambios silenciosos.
- [x] Parámetros comunes (semilla) y avanzados (pasos, fidelidad) **provisionales**; aviso de los parámetros que el motor no usa.
- [x] Motor simulado solo en desarrollo, detrás de `GenerationEngine` con el contrato de jobs del plan (ADR 0005); fuera del build de producción.
- [x] Progreso real por pasos (sin porcentajes inventados), cancelar, errores tipados con una solución concreta y reintentar.
- [x] Comparador antes/después accesible, vistas Original/Resultado/Comparar y descarga (`<nombre>-editada.png`).
- [x] La edición sigue al cambiar de pantalla (store) y al volver se abre en el comparador.
- [x] Tests: frontend 115 (lógica, store, componentes e integración del editor), backend 10. `make check` en verde. Flujo completo verificado en el navegador con una imagen real.

## Bloqueos y riesgos abiertos

- Ninguno bloqueante.
- `npm audit`: 5 *moderate* en dependencias de desarrollo (`minimatch` ← `editorconfig` ← `@vue/test-utils`). La corrección exige una versión anterior incompatible; revisar en cada fase.
- Valores **provisionales** del editor (límites de imagen y parámetros) sin verificar con modelos reales: revisarlos en las Fases 4 y 5 con benchmarks.
- psutil 7.2.2 expone `virtual_memory()`; la documentación de la rama principal de psutil ya habla de `memory_physical()`. Revisar al actualizar psutil.
- El riesgo principal sigue siendo la viabilidad de Kontext en el M4 (Fase 5). Ver `docs/research/README.md`.

## Registro de sesiones

| Fecha | Resumen |
|---|---|
| 2026-12-04 | Fase 0: scaffold FE/BE, health de punta a punta, Makefile, base de conocimiento para agentes. ADR 0001–0003. Publicado en github.com/pepeajc/flux-studio. |
| 2026-12-04 | Fase 1: shell de la app (riel, barra superior, 4 pantallas), sistema de diseño neutro, `/system/resources` y `/models`, `useRemote` y stores, recuperación automática al volver la API. ADR 0004. |
| 2026-12-04 | Fase 2: editor completo con motor simulado (carga y validación, instrucción, motor, parámetros, progreso, cancelación, errores, comparador, descarga). ADR 0005. |
