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
| B-03 | **Borrar ediciones desde el historial** (entrada, resultado, miniaturas y filas de la base de datos), con confirmación. | ADR 0006 | Antes del MVP | Media |
| B-04 | **Limpiar archivos huérfanos** de `storage/` (sin fila en `assets` o sin edición) y decidir una política de retención o un aviso de espacio, porque `storage/` crece sin límite. | ADR 0006 | Antes del MVP | Media |
| B-06 | **Cómo se sirve el frontend fuera de desarrollo** (posiblemente FastAPI sirviendo el build) y qué CORS u origen queda entonces. | ADR 0002 | Antes del MVP | Media |
| B-07 | **Zoom con arrastre y rueda** en el lienzo y en el detalle (hoy solo «Ajustar» y «100 %»). Valorar una librería *headless* con ADR si no es trivial. | ADR 0005 | Cuando haya imágenes reales | Baja |
| B-08 | **Generar los tipos TS desde OpenAPI** en lugar de copiarlos a mano, cuando los contratos sigan creciendo (Fase 6). | `architecture.md` | Fase 6 o antes | Baja |
| B-09 | **`npm audit`**: 5 *moderate* en dependencias de desarrollo (`minimatch` ← `editorconfig` ← `@vue/test-utils`). Actualizar cuando lo corrija upstream sin romper la compatibilidad. | Fase 0 | Cada fase | Baja |
| B-10 | **psutil `memory_physical()`**: la documentación de su rama principal la propone como sustituta de `virtual_memory()`. Adaptar `services/system/resources.py` al actualizar psutil. | Fase 1 | Al actualizar psutil | Baja |
| B-11 | **Contraste del modo claro**: es secundario; revisarlo (WCAG AA) si se usa de verdad. | ADR 0004 | Si se usa | Baja |
| B-12 | **ORM**: reconsiderar SQLAlchemy/SQLModel si el modelo de datos crece con datasets y LoRA. | ADR 0006 | Fase 6 | Baja |
| B-13 | **Editar de nuevo desde el historial**: abrir una edición en el editor con su original, instrucción y parámetros. Idea, no comprometida. | Fase 3 | Por decidir | Baja |
| B-14 | **Pruebas de calidad exigentes FAST frente a QUALITY**: texto legible, cambio de estilo global, varios cambios en una instrucción, consistencia de una persona, e instrucciones cortas y ambiguas (riesgo de reencuadre de FLUX 3 sin *prompt upsampler*). Con el fixture de la bufanda no hay diferencia clara y QUALITY tarda 5,4× más. Pospuesto por la persona usuaria «al final». | ADR 0007 | Cierre de la Fase 5 | Alta |
| B-15 | **Revisar la política Auto en uso real**: Auto elige QUALITY (~9,5 min a 1024²). Además, la vista previa del frontend no conoce la memoria libre, así que si el backend cae a FAST por falta de memoria, el aviso previo decía QUALITY. Valorar exponer la resolución del backend o cambiar el orden de Auto. | ADR 0007 | Tras B-14 | Media |
| B-16 | **Obligación de filtrado o revisión (§2(e) de la licencia FLUX Kommunity)** si alguna vez se distribuyen salidas de QUALITY; hoy el uso es personal y sin distribución. Valorar filtros de contenido o un aviso en la descarga. | ADR 0007 | Si se distribuye | Baja |
| B-17 | **Salidas de QUALITY por encima de ~1 MP**: medir 1536² y 2048² en el M4 (tiempo y memoria) antes de subir `OUTPUT_MAX_PIXELS` en `flux3.py`. | ADR 0007 | Si hace falta | Baja |

## Hechas

| Id | Tarea | Cerrada |
|---|---|---|
| B-05 | Versión de Python revisada para ML: `torch 2.15.0` y `mlx 0.32.5` publican wheels macOS arm64 para cp313; se mantiene Python 3.13 (ADR 0001 sin cambios). Detalle en `docs/research/klein.md` §3. | 2026-12-04 |
| B-02 | **Especificación de parámetros por modelo publicada por el backend**: `GET /models` incluye `engine_spec` por modelo (rangos, defaults y parámetros fijos) verificado con el benchmark del M4. Klein: 4 pasos fijos, guidance 1,0, ≤256 tokens, ≤4 MP múltiplos de 16. El frontend la consume en `parameters.ts`. | 2026-12-05 |
| B-01 | **Verificar los valores provisionales** con benchmarks reales: la spec por motor de B-02 sustituye los límites de parámetros provisionales (pasos 28/fidelidad 3,5 → fijos 4/1,0 en el motor FAST, con fallback provisional para motores sin verificar). Los límites de subida (20 MB, 64–4096 px) siguen pendientes de revisar contra QUALITY en la Fase 5. | 2026-12-05 |
