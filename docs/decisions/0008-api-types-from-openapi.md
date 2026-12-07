# 0008 — Tipos TypeScript de la API generados desde OpenAPI (openapi-typescript)

- **Estado:** Aceptado
- **Fecha:** 2026-12-06
- **Fase:** pre-Fase 6 (backlog B-08)

## Contexto

La regla «contratos sincronizados» (AGENTS.md) obliga a reflejar cada schema Pydantic
(`backend/app/schemas`) a mano en `frontend/src/types/api.ts`, con tests en ambos lados. La
Fase 6 (datasets, TrainingRun, checkpoints) hará crecer los contratos bastante, y copiar a mano
ya se había quedado atrás en una ocasión (el renombrado `GenerationParametersSchema` ↔
`GenerationParametersPayload` se mantiene solo por el comentario del alias).

Alternativas consideradas:

1. **Seguir copiando a mano** y apoyarse en tests de tipos. Se descarta: el fallo se detecta
   tarde y a mano; con Fase 6 el coste crece.
2. **Generar un cliente completo** (hey-api, orval). Descartado por ahora: el frontend tiene su
   propia capa de acceso (`services/api.ts` con `ApiError` y `useRemote`) que funciona bien; un
   cliente generado sustituiría una pieza que ya está resuelta y probada.
3. **`datamodel-code-generator`** para generar los modelos desde Pydantic. Descartado: genera
   modelos, no contratos HTTP, y añadiría otra fuente de verdad.

## Decisión

1. **Fuente de verdad: el OpenAPI que publica FastAPI.** `scripts/dump_openapi.py` vuelca
   `app.openapi()` (sin servidor ni I/O) a `frontend/src/types/openapi.json`, que se confirma en
   Git para poder revisar los cambios de contrato en los PR.
2. **`openapi-typescript` (devDependency) genera `frontend/src/types/api.gen.ts`**, un archivo
   que no se edita a mano (`make api-types` lo regenera).
3. **`types/api.ts` pasa a ser una capa de alias** que reexporta los tipos con nombres estables
   (`ServerErrorKind` ← `ErrorKind`, `GenerationParametersPayload` ← `GenerationParametersSchema`)
   y conserva los comentarios que apuntan al schema espejo. El resto del frontend no cambia.
4. **`make check` verifica la sincronía** (`check-api-types`): regenera y falla si hay
   diferencias sin confirmar. `tests/test_openapi.py` garantiza además que el OpenAPI publica
   todos los modelos de `app/schemas` y que el archivo volcado coincide con la app.

Nota: el proyecto usa TypeScript 6 y `openapi-typescript` 7 declara peer `^5.x`; el
`.npmrc` del frontend activa `legacy-peer-deps` (la salida es TypeScript estándar y el
`vue-tsc` la compila). Revisar al actualizar (como B-09).

## Consecuencias

- Los cambios de contrato empiezan en el schema Pydantic; después `make api-types` y ajustar la
  capa de alias si el nombre público cambia. Los tests del backend siguen siendo la red de
  seguridad del comportamiento.
- El propio OpenAPI genera `paths` y `operations` tipados: si algún día hace falta un cliente
  tipado por rutas, ya está disponible sin dependencias nuevas.
