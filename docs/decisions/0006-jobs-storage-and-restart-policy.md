# 0006 — Trabajos en memoria con SSE, SQLite de la biblioteca estándar y política de reinicio

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Fase:** 3

## Contexto

La Fase 3 pide subida segura, almacenamiento local, un gestor de trabajos asíncrono con progreso por SSE, historial persistente y una **política explícita** para los trabajos a medias al reiniciar. El plan fija un monolito local con un solo trabajo pesado a la vez (§3) y SQLite más archivos en disco (§6).

## Decisión

1. **Gestor de trabajos en el proceso** (`services/jobs/manager.py`).
   - Una `asyncio.Queue` y un único worker que arranca y se detiene con el *lifespan* de FastAPI.
   - El estado vivo de cada trabajo está en memoria y se emite a los suscriptores SSE en cada cambio.
   - SQLite se escribe **solo en los cambios de estado**, no en cada paso, para que el progreso nunca espere al disco.
2. **SSE nativo de FastAPI** (`fastapi.sse.EventSourceResponse`) en `GET /jobs/{id}/events`.
   - Envía un evento `job` con el estado actual al conectar, después cada cambio, y cierra tras un estado terminal. Cada 15 s manda un *keep-alive*.
   - En el cliente, `EventSource` reconecta solo y recibe de nuevo el estado actual.
3. **SQLite con `sqlite3` de la biblioteca estándar**, sin ORM.
   - Una conexión corta por operación y migraciones numeradas en `PRAGMA user_version`.
   - Las llamadas salen del bucle de eventos (`asyncio.to_thread` o endpoints `def`).
4. **Archivos en `storage/`** (`inputs/`, `outputs/`, `thumbnails/`) con nombres generados (UUID).
   - El cliente nunca pasa rutas, solo ids; `FileStore.resolve` rechaza cualquier ruta que salga del almacenamiento.
   - El formato real se obtiene **decodificando con Pillow**, nunca del nombre ni del MIME declarado.
   - Las miniaturas son WebP de 384 px como máximo.
5. **Política de reinicio:** al arrancar, todo trabajo no terminal pasa a `failed` con `error.kind = "interrupted"`, y **no se relanza automáticamente**.
   - Relanzar sin que lo pidas podría ocupar la memoria del M4 con una carga que ya no quieres.
   - El historial lo muestra como «Interrumpida» y el editor indica cómo volver a lanzarla.
6. **El motor simulado pasa al backend** (`services/inference/mock.py`), detrás del protocolo `EditProvider`. Reemplaza el punto 2 del ADR 0005.
   - El frontend tiene un único motor, `apiEngine`.
   - `GET /models` informa de `simulated_engine_available`.
   - En producción, sin motores reales, `POST /generations` responde 409 `not_installed`.
7. **Errores normalizados:** toda respuesta de error de dominio tiene la forma `{"error": {"kind", "message"}}`. El mensaje dice qué pasó; la solución la pone la interfaz según `kind`.
8. **Descargas:** `GET /assets/{id}?download=true` envía `Content-Disposition: attachment` con el nombre sugerido (`<original>-editada.png`). Hace falta porque el atributo `download` no funciona entre orígenes distintos (5173 frente a 8000).

## Alternativas consideradas

- **Celery, RQ o Redis**: infraestructura de más para una sola máquina y un trabajo a la vez.
- **SQLAlchemy o SQLModel**: tres tablas sencillas no justifican un ORM y sus migraciones. Se reconsiderará si el modelo de datos crece (datasets y LoRA en la Fase 6).
- **WebSockets**: el flujo va en una sola dirección (servidor a cliente); SSE es más simple y reconecta solo.
- **Persistir cada paso en SQLite**: más escrituras sin beneficio; tras un reinicio, el paso exacto no importa.
- **Relanzar automáticamente los trabajos interrumpidos**: descartado por el riesgo de memoria y porque el usuario puede haber cambiado de idea.
- **Mantener el simulador en el frontend**: dejaría sin probar la subida, la cola, el SSE y el almacenamiento de verdad.

## Consecuencias

- Si el backend cae durante una edición, el editor muestra `connection` y el historial `interrupted` al volver.
- Las Fases 4 y 5 implementan `EditProvider` para Klein y Kontext. La inferencia pesada debe ir en un hilo o un proceso aparte para no bloquear el worker.
- **Carreras corregidas durante la implementación** (cubiertas por tests):
  1. La respuesta de `POST /generations` compartía el objeto `Job` con el worker. Ahora se toma una instantánea antes de encolar.
  2. Cancelar justo cuando el worker recoge el trabajo se sobrescribía con `completed`. Ahora la decisión se toma según la cola de pendientes, que el worker vacía de forma síncrona.
  3. Cancelar un trabajo recién terminado devolvía 202. Ahora devuelve 409.
- Pendiente: borrar ediciones y sus archivos desde el historial, y limpiar los archivos huérfanos.
