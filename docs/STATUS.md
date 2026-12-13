# Estado del proyecto

> Documento vivo. Se actualiza al final de **cada** tarea (ver «Definición de terminado» en `AGENTS.md`).
> Los agentes lo cargan automáticamente (Claude Code vía `CLAUDE.md`, opencode vía `opencode.json`).

**Última actualización:** 2026-12-12 (B-24: transferencia de un LoRA del base a FAST)
**Fase activa:** ninguna — las 6 fases del plan están hechas. Lo siguiente sale de `docs/BACKLOG.md`.

## Siguiente paso

**Motor de ángulos en el editor (ADR 0013, B-26 hecha).** En el editor, motor «Ángulos» → uno de 4
ángulos predefinidos (45° izquierda/derecha, 30° desde abajo/arriba); la instrucción no se envía y la luz se cambia
después con FAST o QUALITY. Qwen-Image-Edit-2511 + Lightning + LoRA de ángulos de fal, receta fija; Auto nunca lo
elige. Verificado en el M4: una edición real del motor da la **misma imagen, píxel a píxel**, que el benchmark
(782 s); el flujo del editor y el historial, en el navegador con el motor simulado. **Edición real desde el
editor hecha** (2026-12-11, persona usuaria): 45° derecha (20 min 49 s) y 45° izquierda (26 min 30 s), ambas
completadas; resultado «regular», la segunda mejor. Tardan bastante más que en el benchmark (13 min): sin medir
la causa (posiblemente swap con más procesos abiertos).

**B-27 hecha:** el panel de edición empieza por el motor; el LoRA está en «Ajustes avanzados» (solo si hay adaptadores) y, al elegirlo, fija el motor con «Quitar LoRA» en vez de dejar botones en gris. **B-28 hecha:** borrado el LoRA fallido de B-23. **B-13 hecha:** desde el detalle del historial, «Seguir editando el resultado» y «Repetir con otros ajustes» abren el editor con la imagen y los ajustes correspondientes. **B-24 hecha (2026-12-12):** un LoRA de acuarela entrenado sobre Klein Base se aplica a FAST pero no reproduce su estilo (el control sobre su base sí); ADR 0011 se mantiene. Informe en `benchmarks/2026-12-12-b24-transferencia.md`. Siguiente: a decidir con la persona usuaria; lo planificado que queda es la Fase 7 (B-29–B-31).

**Fase 7 (propuesta, sin empezar):** nuevos LoRA y plantillas — luz suave con pares propios de deporte (B-29), foto → ilustración (B-30, falta definir el estilo) y plantillas de encabezado con texto y escudo variables (B-31, composición, no LoRA). La persona usuaria prefiere cerrar antes lo ya planificado; no se trabaja en ello hasta que lo confirme.

**Los adaptadores ya se aplican en el editor** (ADR 0011): sección «LoRA» con adaptador e
intensidad (0–2); cada adaptador corre **solo sobre su base exacta**: los txt2img del destilado
en FAST y los de Klein Base (todos los de edición) en el motor nuevo `KleinBaseProvider`
(perfil TRAINING, nunca elegido por Auto). Verificado vía API en el M4: FAST + LoRA txt2img
(32 s) y Klein Base + LoRA de edición (conserva la imagen y aplica la instrucción).

**B-21 cerrada:** las paradas de minutos no eran de la app sino del **reposo del Mac** con
batería (el proceso entero se congela y sigue al despertar). En reposo y despierto, una edición
con Klein Base tarda ~5 min a 512² (~6 s/paso). **B-22 hecha:** mientras haya trabajos en cola o
en marcha, el backend mantiene el Mac despierto (`caffeinate -i -w <pid>`); con la tapa cerrada
macOS duerme igual.

**Entrenamiento a 1024² medido** (`benchmarks/2026-12-08-lora-train-1024.md`): cabe con la
misma huella que a 512² (~11,5 GB, sin swap), pero es 3–4,5× más lento (edición 134 s/paso,
txt2img destilado 58 s/paso). La receta sigue en 512² por defecto.

**Fase 6 confirmada** por la persona usuaria el 2026-12-08. Todas las fases del plan están
hechas. Siguientes candidatos (a decidir con la persona usuaria), en `docs/BACKLOG.md`:
probar un LoRA real con cientos de pasos (B-23, calidad sin medir) y verificar si un adaptador
del base sirve sobre FAST (B-24, ADR 0011).

**Uso diario: `make start`** (B-06, ADR 0012): compila el frontend y lo sirve el backend junto a
la API en <http://127.0.0.1:8000>. `make dev` queda para desarrollar.

## Progreso por fase

| Fase | Estado | Aceptación |
|---|---|---|
| 0 — Base de desarrollo | ✅ Hecha | FE y BE arrancan; Vue consulta `/health`; `make check` pasa |
| 1 — Shell y contratos | ✅ Hecha | Navegación funcional, estados de carga/error/vacío, comunicación real con la API |
| 2 — Editor sin IA | ✅ Hecha | Flujo completo de UI con motor simulado; tests de componentes y servicios |
| 3 — Jobs y almacenamiento | ✅ Hecha | Trabajo real con progreso por SSE, resultado guardado y en el historial tras reiniciar |
| 4 — Motor FAST | ✅ Hecha | Provider Klein real: edición completa vía API con progreso por pasos, repetible (seed determinista), memoria medida y documentada |
| 5 — Motor QUALITY | ✅ Hecha | FLUX 3 Image Klein real vía API (Auto y Quality), cambio de motor estable, límites documentados, B-14 confirma que QUALITY gana los casos difíciles y B-15 fija la política Auto |
| 6 — LoRA Studio | ✅ Hecha | Datasets reproducibles (export al layout de mflux), entrenamiento de prueba completado con cancelación y reanudación, adaptador aplicado solo a su base exacta (ADR 0011); memoria y tiempo medidos a 512² y 1024² |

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

- **Klein Base con el text encoder pequeño edita mal** (ignora la referencia): por eso usa el
  completo. Encontrado al verificar; FAST no está afectado.
- **El reposo del Mac congela los trabajos** (B-21): el backend ya impide el reposo por inactividad (B-22), pero con la tapa cerrada sin pantalla externa y corriente macOS duerme igual. Para entrenamientos de horas: enchufado y con la tapa abierta.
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
| 2026-12-06 | Pre-Fase 6: limpieza (pesos de Kontext q4 borrados, ~9 GB; docs actualizados), B-08 (tipos TS generados desde OpenAPI: `make api-types`, ADR 0008, `make check` los verifica) y B-04 (mantenimiento de `storage/`: `GET/POST /maintenance/{storage,cleanup}` y panel en Ajustes, sin retención automática, ADR 0009). Tests: 105 backend / 148 frontend; `make check` en verde. |
| 2026-12-06 | Fase 6 (arranque): investigación LoRA en `docs/research/lora-training.md` — `mflux-train` como ruta local (matriz de modelos entrenables verificada en el código instalado; edición solo sobre klein-base; FLUX 3 no entrenable, solo carga), recetas de datasets/config, ai-toolkit/MPS descartado localmente (issues #871, #925) y compatibilidad/licencias del base-4B (Apache 2.0, revisión `a3b4f48`, 23,74 GB). Memoria en el M4 24 GB pendiente de benchmark. |
| 2026-12-06 | Fase 6 — benchmark Fase A: txt2img LoRA sobre klein-4B destilado a 512² en el M4 24 GB (dataset sintético, 12 pasos; configs/logs en `models/benchmarks/lora-a/`). Pico ~11,6 GB con q8 o bf16 (el gc apenas cambia el pico a 512²), 14,6–17,5 s/paso, sin swap; el adaptador entrenado (67 MB) carga y aplica al destilado. Informe en `benchmarks/2026-12-06-lora-train-fase-a.md`. Pendiente Fase B (base-4B: txt2img y edición). |
| 2026-12-06 | Fase 6 — benchmark Fase B: base-4B descargado (22 GB, revisión `a3b4f48`) y entrenamiento txt2img y **edición** a 512² en el M4 24 GB (12 pasos, q8 + gc + low_ram + caché 2; configs/logs en `models/benchmarks/lora-b/`). Edición: pico 11,6 GB, 30,5 s/paso (~2× el txt2img), sin swap — cabe en 24 GB pese a que mflux lo documenta para 32–36 GB. El adapter de edición carga y aplica en `mflux-generate-flux2-edit` (50 pasos, 5:12 a 512²). Informe en `benchmarks/2026-12-06-lora-train-fase-b.md`. Entrenamiento local completo sobre FAST viable. |
| 2026-12-06 | Fase 6 — gestor de datasets (backend): CRUD de datasets e ítems (upload de imagen objetivo + contexto en modo edición, caption, posición ordenada), validación Pillow con miniaturas, export al layout de mflux en `storage/dataset_exports/{id}/` (convierte WebP/AVIF a PNG, se reconstruye en cada export y se borra con el dataset) y `DELETE` con 409 si hay entrenamientos que lo usan. B-12 decidida: sqlite3 se mantiene (ADR 0010); migración 2 con `datasets`, `dataset_items`, `training_runs`, `lora_adapters` y `jobs.kind`. El mantenimiento ya no borra assets referenciados por datasets. Sin dependencias nuevas. Tests: 125 backend (+20); `make check` en verde. |
| 2026-12-07 | Fase 6 — TrainingRun (backend): `POST/GET/DELETE /trainings` + `POST /trainings/{id}/resume` y `GET /trainings/bases`; `JobManager` generalizado a `JobWork` (generación y entrenamiento comparten la cola única); `TrainingWork` ejecuta `mflux-train` en un subproceso aislado (`training_runner.py`: progreso JSON por stdout parcheando el tqdm de mflux, SIGTERM → StopTrainingException → checkpoint). Receta por defecto de los benchmarks (q8+gc+low_ram+caché 2); bases entrenables con revisión de HF verificada (destilado `e7b7dc27`, base `a3b4f48`); antes de entrenar se libera el motor residente. Aceptación real vía API en el M4: txt2img destilado 10 pasos (~24 s/paso) completado, cancelado en marcha con checkpoint y reanudado desde él; adaptador (66,8 MB) registrado con base y licencia. El run reanudado escribe en el directorio del run fuente (mflux no permite sobreescribir el output_path de un checkpoint; B-20). B-19 (monitoring de mflux sin conectar). Tests: 137 backend (+12); `make check` en verde. Pendiente: UI del LoRA Studio. |
| 2026-12-07 | Fase 6 — LoRA Studio (frontend): entrada «LoRA» en el riel con dos pantallas. **Datasets**: lista con creación en línea (modo txt2img/edición), detalle con grid de ítems (contexto→objetivo en edición), añadir imagen con pickers + caption (vista previa local con object URLs revocados), borrado en dos pasos e import/export al layout de mflux. **Entrenamientos**: formulario de lanzamiento (bases entrenables filtradas por modo, receta con los valores por defecto del backend), lista de runs con progreso **por SSE** (`services/jobStream.ts`), cancelar, reanudar y borrar en dos pasos. Dos fallos reales encontrados al verificar en el navegador: el `step` del learning rate rompía la validación nativa del formulario (bloqueaba el submit) y el seguimiento SSE ignoraba `loading_model`/`saving` (la fila no cambiaba de estado). Tests: 188 frontend (+43); `make check` en verde. Verificado en el navegador contra el backend real: crear dataset, subir imagen, entrenar 1-2 pasos con progreso en vivo, cancelar con checkpoint, reanudar y borrar. |
| 2026-12-07 | Fase 6 — LoRA en el editor (ADR 0011, decidido con la persona usuaria: solo su base exacta, un adaptador con intensidad). Backend: `KleinBaseProvider` (q4, text encoder completo, hasta 50 pasos, guidance 1–4, ≤1 MP), `resolve_for_lora` por base y revisión (QUALITY, o FAST con un adaptador de otra base → 409), `MfluxEditProvider` recarga al cambiar de adaptador o intensidad, `POST /generations` con `lora`, `GET /loras`, migración 3 (`generations.lora_adapter_id`/`lora_scale`, sin FK). Frontend: sección LoRA con intensidad, motor fijado y bloqueado, parámetros desde los valores por defecto del motor (evita heredar 28 pasos/3,5 sin medir), insignia en el historial. Verificación real en el M4: el text encoder pequeño rompía Klein Base (también sin LoRA; aislado con mflux directo, q4 y q8); corregido. Klein Base + LoRA de edición y FAST + LoRA txt2img funcionan vía API; B-21 abierta por paradas de minutos. Tests: 162 backend (+25) / 200 frontend (+12); `make check` en verde. |
| 2026-12-08 | B-21 investigada y cerrada: medida instrumentada (backend solo, muestreador cada 5 s de paso, swap, page-ins, GPU y huella). Edición en reposo limpia (~5 min 14 s, ~6 s/paso, GPU 99 %, sin swap-ins). La segunda se paró en el paso 44 a la vez que el muestreador: `pmset -g log` confirma reposo del sistema con batería de 22:27 a 23:53; al despertar terminó sin errores. Nueva B-22 (aserción de energía mientras haya trabajos). Sin cambios de código. |
| 2026-12-08 | Fase 6 — benchmark de entrenamiento a 1024² (CLI, backend parado, `caffeinate -i`): edición sobre el base 134,4 s/paso (×4,4 frente a 512²) y txt2img sobre el destilado 58,1 s/paso (×3,3), ambos con huella máxima de 11,46 GB (igual que a 512²) y sin swaps del proceso. La receta se mantiene en 512² por defecto. Informe en `benchmarks/2026-12-08-lora-train-1024.md`; configs y logs en `models/benchmarks/lora-c/`. |
| 2026-12-08 | B-22: `SleepGuard` en el backend (`caffeinate -i -w <pid>` mientras el `JobManager` tenga trabajos vivos; se suelta al vaciarse la cola o al apagar), `FLUX_STUDIO_PREVENT_SLEEP` (por defecto `true`, desactivado en los tests). Verificado en el M4: aserción presente durante una edición FAST, ausente al acabar, y caffeinate sale solo tras un `kill -9` del backend. Sin dependencias nuevas. Tests: 172 backend (+10) / 200 frontend; `make check` en verde. |
| 2026-12-08 | Fase 6 cerrada: la persona usuaria confirma los criterios de aceptación. |
| 2026-12-08 | B-06 (ADR 0012): `make start` compila el frontend con la API relativa y el backend lo sirve en el mismo origen (`app/frontend.py`: vuelta a `index.html`, `/api/*` 404 JSON, nada fuera de `dist`, caché `immutable` para los assets con huella) en modo `production`. Verificado en el navegador. Sin dependencias nuevas. Tests: 182 backend (+10) / 200 frontend; `make check` en verde. |
| 2026-12-08 | B-23 (arranque): línea base sin LoRA de cambio de ángulo (±30°, 32 ediciones) y de luz (4 luces, 16 ediciones) en FAST y QUALITY con 2 fotos de la persona usuaria (`scripts/b23_angles.py`, informe `benchmarks/2026-12-08-b23-angulos-luz.md`). FAST 54 s y QUALITY 4 min 17 s por edición a 1024×576. Encontrado y cerrado **B-25**: `SleepGuard` soltaba la aserción entre trabajos encadenados y el Mac dormía (3 ediciones afectadas); ahora espera 2 min tras vaciarse la cola. BACKLOG ordenado (B-06/B-21/B-22 a «Hechas», B-23/B-24 nuevas). Tests: 184 backend (+2) / 200 frontend; `make check` en verde. |
| 2026-12-09 | B-23: sin vídeo ni ráfagas para entrenar, LoRA de ángulos de la comunidad sobre Qwen-Image-Edit-2511 (Apache 2.0, 57,7 GB) con Lightning, vía mflux CLI fuera de la app (`scripts/b23_qwen_angles.py`). Dos incompatibilidades de mflux resueltas en el script (prefijo de claves y capas de modulación sin mapear: sin ellas la cámara no gira). 6 de 8 ediciones mueven la cámara conservando la jugada; pico 29,6 GB y ~13 min por edición. El Mac volvió a dormirse entre dos tandas lanzadas a mano (hueco sin aserción); documentado. |
| 2026-12-10 | B-23 (cierre del LoRA propio): dataset de 11 pares de Qwen (`scripts/b23_build_lora.py`), entrenamiento de Klein Base a 297 pasos con paradas por swap y reanudaciones desde checkpoint. Prueba sobre fotos no usadas: ✗ `jugada-1`, ⚠️ `jugada-2`. Propuesto ADR 0013 (motor Qwen para ángulos). |
| 2026-12-10 | ADR 0013 aceptado. `QwenAnglesProvider` (`app/services/inference/qwen_angles.py`): receta medida fija (q4, low RAM, Lightning 8 pasos, LoRA de ángulos a 0,9; el ángulo es el prompt), carga y libera en cada edición, parche del mapeo de modulación de mflux; `resolve_angles()` en el registro; `EditRequest.angle`; `_register_callbacks(keep_weights=)`; 7 variables `FLUX_STUDIO_QWEN_ANGLES_*`. Verificado en el M4: salida idéntica píxel a píxel a la del benchmark (782 s). Sin endpoint (B-26). Tests: 198 backend (+14). |
| 2026-12-10 | B-26 (parte 2 del ADR 0013): preferencia `angles` + campo `angle` en `POST /generations` (exige ángulo, sin LoRA, la instrucción no se envía), migración 4 `generations.angle`, perfil `ANGLES` en el catálogo (Apache 2.0 en las tres fichas, revisiones de B-23, receta fija 8 pasos / 1,0), selector de 4 ángulos predefinidos y aviso de ~13 min en el editor, ángulo en el historial. Verificado en el navegador con el motor simulado; la edición real desde el editor queda pendiente. Tests: 208 backend (+10) / 205 frontend (+5); `make check` en verde. |
| 2026-12-11 | B-26 verificada por la persona usuaria: 2 ediciones reales de ángulos desde el editor (45° derecha 20 min 49 s, 45° izquierda 26 min 30 s), completadas con calidad «regular», la segunda mejor; más lentas que el benchmark (13 min), causa sin medir. Anotada B-27 (usabilidad del panel de edición). Sin cambios de código. |
| 2026-12-11 | B-27: panel de edición reordenado (motor → ángulo, o instrucción y LoRA), LoRA movido a «Ajustes avanzados» (solo si hay adaptadores; al elegirlo sustituye los botones de motor por una línea con «Quitar LoRA») con la base en cada opción, aviso de ángulos a 13–26 min (también en la ficha del catálogo). Nueva B-28 (borrar el LoRA de B-23). Sin verificar en el navegador. Tests: 208 backend / 208 frontend (+3); `make check` en verde. |
| 2026-12-11 | B-28: borrado el entrenamiento del LoRA fallido de B-23 (`DELETE /trainings/57040ca9…`); el adaptador ya no sale en `/loras`. Queda una carpeta vacía en `storage/lora_adapters/`. PR #7 (B-27) abierto. |
| 2026-12-11 | B-13: `api.fetchAssetFile` y `editor.loadFromGeneration(generation, 'continue' \| 'repeat')`; botones en el detalle del historial (deshabilitados mientras corre una edición; error si falla la descarga; aviso si el LoRA ya no existe). Sin cambios en la API ni dependencias nuevas. Sin verificar en el navegador. Tests: 208 backend / 221 frontend (+13); `make check` en verde. |
| 2026-12-12 | B-24: 27 ilustraciones de acuarela (QUALITY, `scripts/b24_style.py`) con fotos de la persona usuaria, dataset y LoRA txt2img sobre Klein Base (270 pasos, desde la app), probado sobre FAST con mflux CLI y con control sobre su base. Transferencia parcial y poco fiable; ADR 0011 intacto. Un fallo del lote: una foto de 5076 px superaba el límite de subida (4096). Sin cambios de código en la app. |
