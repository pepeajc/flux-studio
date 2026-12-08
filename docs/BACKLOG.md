# Backlog

> Tareas pendientes **fuera** del paso actual de `STATUS.md`. El trabajo de cada fase está en el plan (§7); aquí va lo que queda suelto, la deuda técnica y lo que hay que revisar más adelante.
>
> **Cómo se usa:**
> - Cada entrada tiene un id estable (`B-NN`). Al cerrarla, se mueve a «Hechas» con la fecha y el commit o PR.
> - Cuando una tarea entra en una fase, se referencia desde `STATUS.md` por su id.
> - Si una tarea exige decidir entre alternativas reales, se resuelve con un ADR.

Prioridad: **Alta** (bloquea una fase o afecta a datos o seguridad) · **Media** (necesaria antes del MVP) · **Baja** (mejora o vigilancia).

## Abiertas

| Id | Tarea | Origen | Cuándo | Prioridad |
|---|---|---|---|---|
| B-06 | **Cómo se sirve el frontend fuera de desarrollo**: no hay despliegue (la app necesita este Mac), sino un modo de uso diario. `make start` compila el frontend con la API relativa y el backend lo sirve en <http://127.0.0.1:8000> en modo `production` (`app/frontend.py`, `FLUX_STUDIO_SERVE_FRONTEND`): mismo origen, sin CORS, sin recarga ni motor simulado. Verificado en el navegador (rutas profundas al recargar, assets con huella, API). ADR 0012. | 2026-12-08 |
| B-22 | **El Mac no se duerme con trabajos en marcha**: `SleepGuard` (`services/system/sleep_guard.py`) lanza `caffeinate -i -w <pid del backend>` al encolarse el primer trabajo y lo termina cuando la cola se vacía (al terminar, fallar o cancelar el último) o al apagar el backend. `-w` lo ata al backend: con un `kill -9` caffeinate sale solo. Configurable con `FLUX_STUDIO_PREVENT_SLEEP` (activado por defecto; no-op fuera de macOS). Verificado en el M4: la aserción `PreventUserIdleSystemSleep` aparece durante una edición FAST y desaparece al acabar. No evita el reposo con la tapa cerrada sin pantalla externa ni corriente (limitación de macOS, documentada). Sin aviso de batería en la interfaz (no comprometido). | 2026-12-08 |
| B-21 | **Paradas de minutos en las ediciones con Klein Base**: no las causa la app, sino el **reposo del Mac** (con batería). Medido el 2026-12-07 con el backend solo: una edición en reposo, 50 pasos a 512², limpia (~5 min 14 s, ~6 s/paso, GPU al 99 %, sin swap-ins). En la segunda, el muestreador (proceso independiente) se paró en el mismo segundo que el bucle (22:27:26, paso 44), y `pmset -g log` muestra que el equipo durmió de 22:27 a 23:53 con solo *DarkWakes* de mantenimiento de 2–7 s. Al despertar, la edición terminó sin errores (pasos 45–50). Las paradas anteriores cuadran con los intervalos entre *wakes* de ese mismo log. Seguimiento en B-22. | 2026-12-08 |
| B-04 | **Limpiar archivos huérfanos** de `storage/` (sin fila en `assets` o sin edición) y decidir una política de retención o un aviso de espacio, porque `storage/` crece sin límite. | ADR 0006 | Antes del MVP | Media |
| B-07 | **Zoom con arrastre y rueda** en el lienzo y en el detalle (hoy solo «Ajustar» y «100 %»). Valorar una librería *headless* con ADR si no es trivial. | ADR 0005 | Cuando haya imágenes reales | Baja |
| B-09 | **`npm audit`**: 5 *moderate* en dependencias de desarrollo (`minimatch` ← `editorconfig` ← `@vue/test-utils`). Actualizar cuando lo corrija upstream sin romper la compatibilidad. | Fase 0 | Cada fase | Baja |
| B-10 | **psutil `memory_physical()`**: la documentación de su rama principal la propone como sustituta de `virtual_memory()`. Adaptar `services/system/resources.py` al actualizar psutil. | Fase 1 | Al actualizar psutil | Baja |
| B-11 | **Contraste del modo claro**: es secundario; revisarlo (WCAG AA) si se usa de verdad. | ADR 0004 | Si se usa | Baja |
| B-13 | **Editar de nuevo desde el historial**: abrir una edición en el editor con su original, instrucción y parámetros. Idea, no comprometida. | Fase 3 | Por decidir | Baja |
| B-16 | **Obligación de filtrado o revisión (§2(e) de la licencia FLUX Kommunity)** si alguna vez se distribuyen salidas de QUALITY; hoy el uso es personal y sin distribución. Valorar filtros de contenido o un aviso en la descarga. | ADR 0007 | Si se distribuye | Baja |
| B-17 | **Salidas de QUALITY por encima de ~1 MP**: medir 1536² y 2048² en el M4 (tiempo y memoria) antes de subir `OUTPUT_MAX_PIXELS` en `flux3.py`. | ADR 0007 | Si hace falta | Baja |
| B-18 | **Flake de `test_delete_generation_removes_rows_and_files`** bajo carga pesada del disco (falló 2× en `make check` con una descarga de 22 GB en segundo plano; aislado y con el equipo en reposo pasa siempre). Reproducir el assert exacto bajo carga y endurecerlo si confirma una carrera real en el worker. 2026-12-07: `test_delete_refuses_while_the_job_runs` (usa `slow_client`) falló 1 vez en ~15 ejecuciones completas sin carga en segundo plano; pasa al repetirlo. | Fase 6 | Si vuelve a fallar | Baja |
| B-19 | **Monitoring de mflux sin conectar**: las pérdidas (loss.json en cada checkpoint) y las imágenes de preview que `mflux-train` puede generar (`monitoring` en la config, hoy omitida en la receta) no se exponen en la app. Conectarlas cuando el LoRA Studio las pida. | Fase 6 | Con el LoRA Studio | Baja |
| B-20 | **Borrar un run fuente deja sin checkpoints al run reanudado** que continúa en su directorio (documentado en architecture.md). Si el LoRA Studio lo hace frecuente, añadir una comprobación de runs dependientes al DELETE. | Fase 6 | Si molesta | Baja |

## Hechas

| Id | Tarea | Cerrada |
|---|---|---|
| B-12 | **ORM**: reconsiderado al modelar datasets y LoRA (Fase 6). Se mantiene `sqlite3` de la biblioteca estándar; SQLModel/SQLAlchemy descartados (dependencia estructural sin beneficio en este modelo). ADR 0010. | 2026-12-06 |
| B-08 | **Tipos TS desde OpenAPI**: `scripts/dump_openapi.py` vuelca el OpenAPI a `frontend/src/types/openapi.json`, `openapi-typescript` genera `api.gen.ts` y `types/api.ts` queda como capa de alias con los nombres públicos; `make api-types` regenera y `make check` falla si los generados no están al día. TypeScript 6 frente al peer `^5.x` resuelto con `.npmrc` legacy-peer-deps. ADR 0008. | 2026-12-06 |
| B-04 | **Limpieza de `storage/` y aviso de espacio**: `GET/POST /api/v1/maintenance/{storage,cleanup}` mide el uso y borra huérfanos (archivos sin fila en `assets`, filas sin generación; 409 con trabajos en marcha). La vista de Ajustes muestra el uso y ofrece la limpieza con confirmación. Sin retención automática de datos (ADR 0009). | 2026-12-06 |
| B-03 | **Borrar ediciones desde el historial**: una a una (confirmación en dos pasos sobre la tarjeta) y «Borrar todas»; borra las filas de la base de datos (edición, trabajo, assets) y los archivos. El backend se niega (409) mientras haya trabajos sin terminar. | 2026-12-05 |
| B-14 | **Pruebas de calidad exigentes FAST frente a QUALITY**: 5 casos (texto legible, estilo global, varios cambios, consistencia de persona, instrucción ambigua) × 2 motores a 1024² seed 42, vía API (`scripts/b14_quality.py`). QUALITY gana los 3 casos que separan motores y no pierde ninguno; FLUX 3 no reencuadró ni con instrucciones ambiguas. Informe en `docs/research/benchmarks/2026-12-05-b14-calidad.md`. | 2026-12-05 |
| B-15 | **Revisar la política Auto en uso real**: revisada tras B-14. La persona usuaria confirma mantener Auto → QUALITY (~8,5 min a 1024²) «de momento»; para iterar rápido, elegir FAST explícitamente. El desajuste del aviso previo del frontend (no conoce la memoria libre) se acepta tal cual. | 2026-12-05 |
| B-05 | Versión de Python revisada para ML: `torch 2.15.0` y `mlx 0.32.5` publican wheels macOS arm64 para cp313; se mantiene Python 3.13 (ADR 0001 sin cambios). Detalle en `docs/research/klein.md` §3. | 2026-12-04 |
| B-02 | **Especificación de parámetros por modelo publicada por el backend**: `GET /models` incluye `engine_spec` por modelo (rangos, defaults y parámetros fijos) verificado con el benchmark del M4. Klein: 4 pasos fijos, guidance 1,0, ≤256 tokens, ≤4 MP múltiplos de 16. El frontend la consume en `parameters.ts`. | 2026-12-05 |
| B-01 | **Verificar los valores provisionales** con benchmarks reales: la spec por motor de B-02 sustituye los límites de parámetros provisionales (pasos 28/fidelidad 3,5 → fijos 4/1,0 en el motor FAST, con fallback provisional para motores sin verificar). Los límites de subida (20 MB, 64–4096 px) siguen pendientes de revisar contra QUALITY en la Fase 5. | 2026-12-05 |
