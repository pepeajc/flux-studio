# Estado del proyecto

> Documento vivo. Se actualiza al final de **cada** tarea (ver «Definición de terminado» en `AGENTS.md`).
> Los agentes lo cargan automáticamente (Claude Code vía `CLAUDE.md`, opencode vía `opencode.json`).

**Última actualización:** 2026-12-05 (Fase 5 cerrada)
**Fase activa:** Fase 6 (LoRA Studio) — Fase 5 cerrada con B-14/B-15; **pendiente tu confirmación para arrancar la Fase 6.**

## Siguiente paso

Fase 5 completada: las pruebas de calidad exigentes (B-14) confirman que QUALITY
gana los 3 casos que separan motores (texto legible, estilo global, persona) y no
pierde ninguno; la política Auto se mantiene como está por decisión de la persona
usuaria (B-15). Antes de arrancar la Fase 6 (LoRA Studio) conviene revisar su plan
en `docs/FLUX_STUDIO_PLAN.md` §7. Opcional: borrar los pesos de Kontext q4
(`models/FLUX.1-Kontext-dev-mflux-q4`, ~9 GB), que la app no usa.

## Progreso por fase

| Fase | Estado | Aceptación |
|---|---|---|
| 0 — Base de desarrollo | ✅ Hecha | FE y BE arrancan; Vue consulta `/health`; `make check` pasa |
| 1 — Shell y contratos | ✅ Hecha | Navegación funcional, estados de carga/error/vacío, comunicación real con la API |
| 2 — Editor sin IA | ✅ Hecha | Flujo completo de UI con motor simulado; tests de componentes y servicios |
| 3 — Jobs y almacenamiento | ✅ Hecha | Trabajo real con progreso por SSE, resultado guardado y en el historial tras reiniciar |
| 4 — Motor FAST | ✅ Hecha | Provider Klein real: edición completa vía API con progreso por pasos, repetible (seed determinista), memoria medida y documentada |
| 5 — Motor QUALITY | ✅ Hecha | FLUX 3 Image Klein real vía API (Auto y Quality), cambio de motor estable, límites documentados, B-14 confirma que QUALITY gana los casos difíciles y B-15 fija la política Auto |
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

### Fase 5 — criterios

- [x] Acceso y licencia: Kontext [dev] (gated, NC) y FLUX 3 Image Klein (gated, Kommunity v1.0); q4 de `mflux-community` sin gating. `docs/research/kontext.md`, `docs/research/flux3-klein.md`.
- [x] Implementación en Apple Silicon: mflux 0.24.0 (ya instalado) para ambos; diffusers/MPS descartado.
- [x] Cuantización: q4 pre-cuantizado (Kontext 9,6 GB; FLUX 3 5,3 GB), carga sin problemas.
- [x] Benchmark propio (`docs/research/benchmarks/2026-12-05-quality.md`), edición 1024²: Kontext 29 min / 9,8 GB; **FLUX 3 9,5 min / 5,7 GB**; FAST 1 min 46 s / 9,7 GB.
- [x] Elección: FLUX 3 Image Klein como QUALITY (ADR 0007), confirmada por la persona usuaria.
- [x] `Flux3KleinProvider` sobre una base común `MfluxEditProvider`: 16 pasos fijos, salida ≤1 MP con la referencia reescalada, `prompt_cache` vaciado por edición.
- [x] Un solo modelo residente (`ResidentSlot`) y un solo hilo de MLX: corrige `There is no Stream(cpu, N) in current thread`, reproducido al alternar motores vía API.
- [x] Política Auto: QUALITY si está instalado y cabe en memoria (contando lo que libera descargar FAST); si no, FAST. Las elecciones explícitas nunca se sustituyen (409).
- [x] Aceptación vía API a 512²: Auto → FLUX 3 (1 min 49 s) → FAST (25 s) → Auto → FLUX 3 (1 min 48 s), sin errores y con salida idéntica para la misma seed.
- [x] Tests: backend 90 (provider FLUX 3, política Auto, cambio de motor, regresión del hilo único) y frontend 137 (spec sin guidance). `make check` en verde.
- [x] B-14: pruebas de calidad exigentes FAST frente a QUALITY. QUALITY gana los 3 casos que separan motores (texto legible, estilo global, persona) y no pierde ninguno; FLUX 3 no reencuadró ni con instrucciones ambiguas. `docs/research/benchmarks/2026-12-05-b14-calidad.md`.
- [x] B-15: política Auto revisada; se mantiene Auto → QUALITY por decisión de la persona usuaria (para iterar, elegir FAST).

## Bloqueos y riesgos

- **Auto es lento:** prioriza QUALITY (~8,5 min a 1024²). Aceptado en B-15 «de momento»; para iterar, elegir FAST explícitamente.
- Límites de subida (20 MB, 64–4096 px) revisados: compatibles con ambos motores. QUALITY reescala la entrada a ≤1 MP; FAST a ≤4 MP.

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
| 2026-12-05 | Fase 5: investigación de Kontext [dev] y FLUX 3 Image Klein, benchmark en el M4 (FLUX 3 unas 3× más rápido que Kontext, con menos memoria y calidad igual o mejor) y ADR 0007. `Flux3KleinProvider` como QUALITY sobre la nueva base `mflux_engine.py`, un solo modelo residente y un solo hilo de MLX (corrige un fallo real al alternar motores), y política Auto con comprobación de memoria. Aceptación vía API y `make check` en verde (90 + 137 tests). Pendiente B-14. |
| 2026-12-05 | Ajuste: formatos de entrada AVIF y WebP admitidos de punta a punta (validación frontend `imageInput.ts`, Pillow backend con AVIF nativo, extensión `avif` en `FileStore`). Pillow 13 ya decodifica AVIF, sin dependencias nuevas. Tests: 91 backend / 138 frontend. |
| 2026-12-05 | B-14/B-15: pruebas de calidad FAST vs QUALITY a 1024² seed 42 vía API (5 casos × 2 motores, `scripts/b14_quality.py`; fixture nuevo de persona T2I documentado en `fixtures.md`). QUALITY gana los 3 casos que separan motores y no pierde ninguno; FLUX 3 no reencuadró ni con «Make it magical.» Política Auto se mantiene por decisión de la persona usuaria. Fase 5 cerrada; informe en `docs/research/benchmarks/2026-12-05-b14-calidad.md`. |
| 2026-12-05 | B-03: borrar ediciones del historial de una en una y «Borrar todas», con confirmación en dos pasos; `DELETE /history[/{id}]` borra filas y archivos (409 con trabajos en marcha), el store quita la tarjeta sin recargar. Tests: 96 backend / 144 frontend. |
