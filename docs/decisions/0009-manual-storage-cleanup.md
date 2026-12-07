# 0009 — Sin retención automática de datos: limpieza manual de huérfanos y aviso de espacio

- **Estado:** Aceptado
- **Fecha:** 2026-12-06
- **Fase:** pre-Fase 6 (backlog B-04, ADR 0006)

## Contexto

`storage/` crece sin límite (inputs, outputs, miniaturas y SQLite) y el backlog B-04 pedía
limpiar archivos huérfanos y decidir una política de retención o un aviso de espacio. El
contenido del directorio son datos de la persona usuaria: el historial de ediciones se borra
explícitamente (B-03), así que borrar por antigüedad o cuota es un riesgo innecesario.

Alternativas consideradas:

1. **Retención automática** (borrar por antigüedad o tope de tamaño). Descartada: destruye
   datos que la persona no pidió borrar, y el espacio en disco local de un M4 de 24 GB no es
   un recurso crítico hoy.
2. **Aviso solo** (contar espacio y avisar). Insuficiente: no resuelve la parte de basura real.
3. **Limpieza manual + aviso de espacio** (elegida).

## Decisión

1. **No hay retención automática.** Todo lo que hay en `storage/` es: contenido referenciado
   por el historial (se borra desde Historial) o basura de un crasheo (se limpia a mano).
2. **`GET /api/v1/maintenance/storage`** mide el uso (todo el directorio, incluida la base de
   datos) y lo que no está referenciado: archivos sin fila en `assets` y filas sin generación.
3. **`POST /api/v1/maintenance/cleanup`** borra exactamente eso, con confirmación en la UI y
   rechazo (409) mientras haya trabajos en marcha, igual que el borrado del historial. Solo se
   buscan huérfanos en los subdirectorios de imágenes, nunca junto a la base de datos.
4. **Aviso de espacio:** la vista de Ajustes muestra el uso y lo que se puede liberar.

## Consecuencias

- La medición y la limpieza están a una llamada; si la Fase 6 (datasets) añade contenido
  nuevo a `storage/`, se reutiliza el mismo patrón.
- La basura solo se genera si un crasheo corta entre escribir el archivo y confirmar la fila:
  la limpieza no debería encontrar nada en condiciones normales.
