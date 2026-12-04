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
| B-01 | **Verificar los valores provisionales** con benchmarks reales: límites de imagen (20 MB, 64–4096 px) y parámetros (pasos 1–100 con 28 por defecto, fidelidad 0–10 con 3,5). Hoy no están comprobados con ningún modelo. | ADR 0005, `imageInput.ts`, `parameters.ts`, `Settings` | Fases 4–5 | Alta |
| B-02 | **Especificación de parámetros por modelo publicada por el backend** (rangos, valores por defecto y qué perfil admite cada uno). Elimina la duplicación FE/BE de B-01 y alimenta el aviso de «parámetros que este motor no usa». | ADR 0005 | Fase 4 | Alta |
| B-03 | **Borrar ediciones desde el historial** (entrada, resultado, miniaturas y filas de la base de datos), con confirmación. | ADR 0006 | Antes del MVP | Media |
| B-04 | **Limpiar archivos huérfanos** de `storage/` (sin fila en `assets` o sin edición) y decidir una política de retención o un aviso de espacio, porque `storage/` crece sin límite. | ADR 0006 | Antes del MVP | Media |
| B-05 | **Revisar la versión de Python** para las librerías de ML (wheels de PyTorch/MLX en macOS arm64) antes de instalarlas. | ADR 0001 | Inicio de la Fase 4 | Alta |
| B-06 | **Cómo se sirve el frontend fuera de desarrollo** (posiblemente FastAPI sirviendo el build) y qué CORS u origen queda entonces. | ADR 0002 | Antes del MVP | Media |
| B-07 | **Zoom con arrastre y rueda** en el lienzo y en el detalle (hoy solo «Ajustar» y «100 %»). Valorar una librería *headless* con ADR si no es trivial. | ADR 0005 | Cuando haya imágenes reales | Baja |
| B-08 | **Generar los tipos TS desde OpenAPI** en lugar de copiarlos a mano, cuando los contratos sigan creciendo (Fase 6). | `architecture.md` | Fase 6 o antes | Baja |
| B-09 | **`npm audit`**: 5 *moderate* en dependencias de desarrollo (`minimatch` ← `editorconfig` ← `@vue/test-utils`). Actualizar cuando lo corrija upstream sin romper la compatibilidad. | Fase 0 | Cada fase | Baja |
| B-10 | **psutil `memory_physical()`**: la documentación de su rama principal la propone como sustituta de `virtual_memory()`. Adaptar `services/system/resources.py` al actualizar psutil. | Fase 1 | Al actualizar psutil | Baja |
| B-11 | **Contraste del modo claro**: es secundario; revisarlo (WCAG AA) si se usa de verdad. | ADR 0004 | Si se usa | Baja |
| B-12 | **ORM**: reconsiderar SQLAlchemy/SQLModel si el modelo de datos crece con datasets y LoRA. | ADR 0006 | Fase 6 | Baja |
| B-13 | **Editar de nuevo desde el historial**: abrir una edición en el editor con su original, instrucción y parámetros. Idea, no comprometida. | Fase 3 | Por decidir | Baja |

## Hechas

| Id | Tarea | Cerrada |
|---|---|---|
| — | — | — |
