# 0010 — SQLite con la biblioteca estándar también para datasets y entrenamiento

- **Estado:** Aceptado
- **Fecha:** 2026-12-06
- **Fase:** Fase 6 (backlog B-12, ADR 0006)

## Contexto

B-12 pedía reconsiderar SQLAlchemy o SQLModel si el modelo de datos crecía con datasets y
LoRA. La Fase 6 añade cuatro tablas (`datasets`, `dataset_items`, `training_runs`,
`lora_adapters`) y una columna (`jobs.kind`), así que toca decidir.

Alternativas consideradas:

1. **SQLAlchemy/SQLModel** (con Alembic). Descartada: dependencia estructural nueva que exige
   ADR y reescribir los repositorios existentes, sin beneficio real aquí. El acceso es
   mono-proceso con unidades de trabajo pequeñas (una fila, una página); el mapeo
   objeto-relacional no aporta, y las migraciones en `PRAGMA user_version` ya funcionan y están
   testeadas. Añadiría además una capa más entre el dominio (dataclasses sin framework) y la
   BD, que hoy es directa y fácil de seguir.
2. **Biblioteca estándar (`sqlite3`), como hasta ahora** (elegida). El patrón actual —
   funciones sync sobre `Database`, migraciones numeradas en `database.py`, conversión a
   dataclasses del dominio — se mantiene; solo crece con secciones nuevas.

## Decisión

1. **Seguimos con `sqlite3` de la biblioteca estándar** para todo el modelo de datos,
   incluido el de la Fase 6. B-12 se cierra con esto; no habrá ORM.
2. **La migración 2** crea las cuatro tablas de la fase de una vez (con `jobs.kind`), aunque
   `training_runs` y `lora_adapters` solo se escriban cuando llegue el TrainingRun: así no se
   encadenan dos migraciones seguidas en dos tareas. Si el diseño del TrainingRun requiere
   ajustes, se añade una migración 3, nunca se edita la 2.
3. **Las imágenes de dataset son assets normales** (`AssetKind.INPUT` en `storage/inputs/`):
   reutilizar `assets` evita reconstruir la tabla (su `CHECK` de `kind` está publicado en la
   migración 1). El tipo real de uso lo dan las columnas de `dataset_items`.
4. **El mantenimiento no come datos de datasets:** `cleanup_storage` (ADR 0009) considera
   referenciado todo asset apuntado por `dataset_items`, no solo por `generations`.

## Consecuencias

- Los repositorios siguen siendo funciones sync y verbosas; con cuatro tablas más el tamaño
  sigue siendo manejable. Si en el futuro el número de tablas se dispara, se reabre B-12 con
  un ADR nuevo, pero la apuesta por defecto es seguir así.
- El export de mflux (`storage/dataset_exports/{id}/`) es dato derivado, fuera de `assets`
  y fuera del escaneo de huérfanos; se borra junto al dataset.
