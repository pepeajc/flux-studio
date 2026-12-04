# Estado del proyecto

> Documento vivo. Se actualiza al final de **cada** tarea (ver «Definición de terminado» en `AGENTS.md`).
> Los agentes lo cargan automáticamente (Claude Code vía `CLAUDE.md`, opencode vía `opencode.json`).

**Última actualización:** 2026-12-04
**Fase activa:** Fase 3 (trabajos y almacenamiento) → ✅ completada en la rama `feat/phase-3` (encadenada sobre `feat/phase-2`); falta confirmar para pasar a la Fase 4.

## Siguiente paso

Fase 4 — Motor FAST (ver `FLUX_STUDIO_PLAN.md` §7 y `docs/research/README.md`):

0. Revisar la versión de Python para ML (B-05).
1. **Investigar antes de instalar:** variante exacta de FLUX.2 Klein 4B, si sirve para editar, licencia y requisitos, con fuente y fecha en `docs/research/klein.md`.
2. Comprobar en el M4 PyTorch + MPS frente a MLX.
3. Instalar las dependencias de ML en un grupo aislado y descargar los pesos fuera del repositorio (`models/`).
4. Implementar `EditProvider` para Klein: carga diferida, inferencia fuera del bucle de eventos, liberación y errores normalizados (`out_of_memory`, `license`, `not_installed`).
5. Benchmark con el protocolo de `docs/research/`, revisión de los valores **provisionales** (B-01) y especificación de parámetros publicada por el backend (B-02).

## Progreso por fase

| Fase | Estado | Aceptación |
|---|---|---|
| 0 — Base de desarrollo | ✅ Hecha | FE y BE arrancan; Vue consulta `/health`; `make check` pasa |
| 1 — Shell y contratos | ✅ Hecha | Navegación funcional, estados de carga/error/vacío, comunicación real con la API |
| 2 — Editor sin IA | ✅ Hecha | Flujo completo de UI con motor simulado; tests de componentes y servicios |
| 3 — Jobs y almacenamiento | ✅ Hecha | Trabajo real con progreso por SSE, resultado guardado y en el historial tras reiniciar |
| 4 — Motor FAST | ⏳ Siguiente | — |
| 5 — Motor QUALITY | — | — |
| 6 — LoRA Studio | — | — |

### Fase 3 — criterios

- [x] Subida segura: límite de tamaño, formato real por decodificación (Pillow), lados mínimo y máximo, rutas generadas y contenidas.
- [x] Almacenamiento local (`storage/`) y miniaturas WebP.
- [x] Gestor de trabajos asíncrono (un worker), cancelación y SSE (`GET /jobs/{id}/events`).
- [x] SQLite (`assets`, `jobs`, `generations`) con migraciones; historial paginado y detalle.
- [x] Política de reinicio explícita: los trabajos a medias pasan a `interrupted` y no se relanzan (ADR 0006).
- [x] El motor simulado pasa al backend; el frontend solo habla con la API (`apiEngine`).
- [x] Pantalla de Historial (hoja de contactos) y detalle con comparador y descarga.
- [x] Tests: backend 56 (estable 25 de 25 ejecuciones), frontend 125. `make check` en verde.
- [x] Verificado en el navegador con el backend real: edición con progreso SSE, descarga `attachment`, historial, cancelación y corte del backend a mitad de trabajo → «Se perdió la conexión» en el editor e «Interrumpida» en el historial tras reiniciar.

## Bloqueos y riesgos abiertos

- Ninguno bloqueante. Lo pendiente está en [BACKLOG.md](BACKLOG.md); para la Fase 4 son clave **B-05** (versión de Python), **B-01** y **B-02** (valores provisionales y parámetros por modelo).
- El riesgo principal del producto sigue siendo la viabilidad de Kontext en el M4 (Fase 5). Ver `docs/research/README.md`.

## Registro de sesiones

| Fecha | Resumen |
|---|---|
| 2026-12-04 | Fase 0: scaffold FE/BE, health de punta a punta, Makefile, base de conocimiento para agentes. ADR 0001–0003. Publicado en github.com/pepeajc/flux-studio. |
| 2026-12-04 | Fase 1: shell de la app (riel, barra superior, 4 pantallas), sistema de diseño neutro, `/system/resources` y `/models`, `useRemote` y stores, recuperación automática al volver la API. ADR 0004. |
| 2026-12-04 | Fase 2: editor completo con motor simulado (carga y validación, instrucción, motor, parámetros, progreso, cancelación, errores, comparador, descarga). ADR 0005. |
| 2026-12-04 | Fase 3: almacenamiento, SQLite, cola de trabajos con SSE, cancelación, política de reinicio, motor simulado en el backend, Historial. Corregidas 3 carreras de concurrencia. ADR 0006. |
