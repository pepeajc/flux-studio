# 0001 — Monorepo en la raíz, Python 3.13 con uv, npm para el frontend

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Fase:** 0

## Contexto

El plan (§4) propone una carpeta `flux-studio/` como raíz, un venv en `backend/.venv` y `npm create vue`. El equipo tiene Python 3.14 por defecto, 3.13 disponible, uv 0.13, npm 10.9 y pnpm.

La Fase 4 instalará PyTorch y librerías de ML, que suelen publicar wheels para la última versión de Python con retraso.

## Decisión

- La carpeta del proyecto (`image-studio/`) **es** la raíz del monorepo; el producto se llama Flux Studio. `frontend/` y `backend/` cuelgan de ella.
- Backend con **Python 3.13** (`.python-version`, `requires-python = ">=3.13,<3.14"`) y **uv** (`pyproject.toml` + `uv.lock`, venv en `backend/.venv`).
- Frontend con **npm** y `package-lock.json`, scaffold `create-vue` 3.24 (TS, Router, Pinia, Vitest, ESLint+Oxlint, Prettier).
- **Makefile** en la raíz como interfaz única de comandos para personas y agentes.

## Alternativas consideradas

- **Python 3.14** — sin ventaja para la API y con riesgo de no tener wheels de ML en Fase 4.
- **venv + pip** — sin lockfile reproducible; uv cumple el mismo layout (`.venv`, `pyproject.toml`).
- **pnpm** — no aporta nada relevante a este tamaño y el plan pide npm.
- **Subcarpeta `flux-studio/`** — anidamiento innecesario.

## Consecuencias

- Reevaluar la versión de Python al inicio de la Fase 4 con la matriz real de wheels de PyTorch/MLX en macOS arm64.
- npm 10.9 falla resolviendo el árbol sin lockfile (ver `development.md`); el lockfile versionado lo evita.
