# Estado del proyecto

> Documento vivo. Se actualiza al final de **cada** tarea (ver «Definición de terminado» en `AGENTS.md`).
> Los agentes lo cargan automáticamente (Claude Code vía `CLAUDE.md`, opencode vía `opencode.json`).

**Última actualización:** 2026-12-05
**Fase activa:** Fase 4 (motor FAST) — implementada; pendiente de confirmación para pasar a la Fase 5.

## Siguiente paso

Fase 4 está **completa** (criterios de aceptación cumplidos: edición real completa, repetible y
documentada). Tras confirmación, arrancar la **Fase 5 — Motor QUALITY** (ver
`FLUX_STUDIO_PLAN.md` §7): verificar acceso y licencia de FLUX.1 Kontext [dev], investigación de
implementación compatible con Apple Silicon, y revisar los límites de subida de imagen (20 MB,
64–4096 px) contra las exigencias de ese modelo.

## Progreso por fase

| Fase | Estado | Aceptación |
|---|---|---|
| 0 — Base de desarrollo | ✅ Hecha | FE y BE arrancan; Vue consulta `/health`; `make check` pasa |
| 1 — Shell y contratos | ✅ Hecha | Navegación funcional, estados de carga/error/vacío, comunicación real con la API |
| 2 — Editor sin IA | ✅ Hecha | Flujo completo de UI con motor simulado; tests de componentes y servicios |
| 3 — Jobs y almacenamiento | ✅ Hecha | Trabajo real con progreso por SSE, resultado guardado y en el historial tras reiniciar |
| 4 — Motor FAST | ✅ Hecha | Provider Klein real: edición completa vía API con progreso por pasos, repetible (seed determinista), memoria medida y documentada |
| 5 — Motor QUALITY | ⏳ Siguiente | — |
| 6 — LoRA Studio | — | — |

### Fase 4 — criterios

- [x] Investigación variante/licencia/capacidades: `docs/research/klein.md` (klein 4B destilado, Apache 2.0, edición 1–4 referencias).
- [x] Compatibilidad PyTorch/MPS y MLX en el M4: mflux/MLX elegido; diffusers/MPS descartado (pico ajeno de 26 GB en M4 32 GB). B-05 resuelta.
- [x] Pesos fuera del repositorio: `models/FLUX.2-klein-4B` (~23,7 GB).
- [x] Benchmark propio: `docs/research/benchmarks/2026-12-04-klein4b.md` (viable sin límites a 1024²; config q4 + TE pequeño + low-ram + caché 2).
- [x] `KleinProvider` (backend): carga diferida, inferencia en hilo con progreso por pasos reales y cancelación vía callbacks de mflux, modelo residente entre ediciones, `release()` al apagar y errores normalizados (`not_installed`, `out_of_memory`, `invalid_input`, `inference`).
- [x] B-02: `GET /models` publica `engine_spec` por modelo (Klein: 4 pasos fijos, guidance 1,0, ≤256 tokens, ≤4 MP múltiplos de 16); espejo en `types/api.ts`.
- [x] B-01: los controles provisionales (pasos 28, fidelidad 3,5) se sustituyen por la spec del motor resuelto; fallback provisional para motores sin verificar.
- [x] Resolución por preferencia: `fast`/`auto` → Klein si está instalado (si no, motor simulado en desarrollo); `quality` → 409 hasta la Fase 5.
- [x] Aceptación en el equipo: 4 ediciones reales vía API a 512² (fondo azul → atardecer/bosque/blanco con palmeras/arcoíris), ~25 s cada una con el modelo residente, pico MLX 9,9–10 GB, RSS ~4,3 GB, salida determinista por seed.
- [x] Tests: backend 75 (incluye provider con mflux simulado), frontend 133 (spec de parámetros, fijado al motor resuelto). `make check` en verde.

## Bloqueos y riesgos

- Ninguno abierto para la Fase 4. Nota para la Fase 5: los límites de subida de imagen (20 MB, 64–4096 px) se revisarán contra las exigencias de FLUX.1 Kontext [dev].

## Registro de sesiones

| Fecha | Resumen |
|---|---|
| 2026-12-04 | Fase 0: scaffold FE/BE, health de punta a punta, Makefile, base de conocimiento para agentes. ADR 0001–0003. Publicado en github.com/pepeajc/flux-studio. |
| 2026-12-04 | Fase 1: shell de la app (riel, barra superior, 4 pantallas), sistema de diseño neutro, `/system/resources` y `/models`, `useRemote` y stores, recuperación automática al volver la API. ADR 0004. |
| 2026-12-04 | Fase 2: editor completo con motor simulado (carga y validación, instrucción, motor, parámetros, progreso, cancelación, errores, comparador, descarga). ADR 0005. |
| 2026-12-04 | Fase 3: almacenamiento, SQLite, cola de trabajos con SSE, cancelación, política de reinicio, motor simulado en el backend, Historial. Corregidas 3 carreras de concurrencia. ADR 0006. |
| 2026-12-04 | Fase 4 (arranque): investigación Klein en `docs/research/klein.md` (variante 4B destilada, Apache 2.0, edición 1–4 referencias; ruta principal mflux/MLX) y B-05 cerrada (Python 3.13 se mantiene). Ramas sincronizadas tras el merge de la Fase 3; creada `feat/phase-4`. |
| 2026-12-04 | Fase 4: grupo de dependencias `ml` (mflux 0.24.0, mlx 0.32.5, torch 2.15.0) y pesos upstream en `models/FLUX.2-klein-4B`. Primera generación verificada en el M4 24 GB (512², q4 + TE pequeño, pico 8,42 GB). Comandos en `docs/development.md`; problema de red con descargas HF documentado. |
| 2026-12-04 | Fase 4: benchmark Klein en el M4 24 GB (5 configs T2I + 3 ediciones + estabilidad de caché). Viable sin límites: pico 9–10,5 GB, 44–51 s T2I, ~2 min edición, determinista. Config recomendada q4 + TE pequeño + low-ram + caché 2. Informe y fixtures en `docs/research/benchmarks/`. |
| 2026-12-05 | Fase 4: `KleinProvider` completo (import y carga diferidos de mflux, inferencia en hilo, progreso por pasos y cancelación por callbacks, modelo residente, `release()`, errores `not_installed`/`out_of_memory`/`invalid_input`/`inference`); resolución `fast`/`auto`/`quality` en el registro; B-01/B-02 cerradas (`engine_spec` en `GET /models`, frontend la consume y fija los parámetros al motor resuelto). Definición Klein verificada en el catálogo. Aceptación: 4 ediciones reales vía API a 512² (~25 s, pico MLX 9,9–10 GB, RSS ~4,3 GB, determinista). Backend 75 tests, frontend 133. |
