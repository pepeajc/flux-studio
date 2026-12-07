# Convenciones

## Idioma

| Qué | Idioma |
|---|---|
| Documentación (`docs/`, `AGENTS.md`, `README.md`) | Español |
| Textos de UI y mensajes de error mostrados al usuario | Español |
| Código, identificadores, comentarios en código fuente, nombres de tests | Inglés |
| Mensajes de commit y títulos de PR | Inglés |
| Comentarios en tooling para personas (`Makefile`, `.env.example`, scripts) | Español |

## Git

- Rama principal `main`. Ramas de trabajo `feat/…`, `fix/…`, `docs/…`, `chore/…`.
- [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): summary`. Scopes: `frontend`, `backend`, `docs`, `tooling`, `models`.
- Commits pequeños; cada uno deja `make check` en verde.
- Los agentes no hacen commit ni push salvo petición explícita.

## Código

### Comunes

- Tipado estricto en ambos lados (TS `strict` + `noUncheckedIndexedAccess`; mypy `strict`).
- Formateadores mandan: Prettier (FE) y Ruff format (BE). No discutir estilo que el formateador decide.
- Longitud de línea 100 en ambos.
- Sin código muerto ni archivos de ejemplo del scaffold.

### API y contratos

- Prefijo `/api/v1`; recursos en plural (`/generations`, `/jobs`); acciones como sub-recurso `POST` (`/jobs/{id}/cancel`).
- Campos JSON en `snake_case` (también en los tipos TS espejo, para no transformar).
- Toda respuesta tiene schema Pydantic en `backend/app/schemas/`; el OpenAPI que publican alimenta los tipos TS generados (`make api-types` → `frontend/src/types/api.gen.ts`, ADR 0008), con alias estables en `frontend/src/types/api.ts`.
- Errores normalizados (a definir en Fase 3): tipo de error distinguible (memoria, modelo no instalado, licencia, inferencia, validación).
- Estados de Job: `queued`, `preparing`, `loading_model`, `running`, `saving`, `completed`, `failed`, `cancelled`.

### Tests

- Backend: `backend/tests/test_<módulo>.py`, pytest, `TestClient(create_app(Settings(_env_file=None, …)))`.
- Frontend: `src/**/__tests__/*.spec.ts`, Vitest + @vue/test-utils; mockear `api` con `vi.spyOn`.
- Cada bug corregido viene con un test que lo habría detectado.
- Nada de red real ni modelos reales en tests unitarios. Los tests con modelos reales (Fase 4+) irán marcados y fuera de `make check`.

## Documentación

- Ver [README.md](README.md) → «Cómo se mantiene».
- ADR para decisiones con alternativas reales: copia [decisions/0000-template.md](decisions/0000-template.md), numeración consecutiva, nunca se reescriben; se marcan *Reemplazado por NNNN*.
