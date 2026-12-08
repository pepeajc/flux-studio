# 0002 — Red solo en localhost, CORS en desarrollo y `.env` por aplicación

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Fase:** 0

## Contexto

El plan (§9) exige no exponer la API a la red local y CORS solo para el origen de desarrollo. También menciona un `.env.example` en la raíz.

`localhost` puede resolver a IPv6 (`::1`) mientras Uvicorn escucha en IPv4, y el origen del navegador depende de cómo se abra Vite.

## Decisión

- Backend escucha en **`127.0.0.1:8000`**; el frontend lo llama por esa IP (`VITE_API_BASE_URL`).
- Vite en **`localhost:5173` con `strictPort`**, para que el origen sea estable.
- CORS permite `http://localhost:5173` y `http://127.0.0.1:5173`, **solo** con `FLUX_STUDIO_ENVIRONMENT=development`.
- Un `.env.example` **por aplicación** (`backend/.env.example`, `frontend/.env.example`), porque cada herramienta lee su `.env` desde su propio directorio (pydantic-settings y Vite).
- Variables del backend con prefijo `FLUX_STUDIO_`.

## Alternativas consideradas

- **`.env` único en la raíz** — exigiría configurar rutas en Vite y pydantic-settings y mezclaría variables públicas (`VITE_*`) con privadas.
- **Proxy de Vite (`/api` → backend)** — evitaría CORS en dev, pero oculta el comportamiento real del cliente y el plan pide CORS explícito. Se puede reconsiderar.

## Consecuencias

- En producción local (build estático), el origen y CORS se tendrán que definir cuando se decida cómo se sirve el frontend. Resuelto en el ADR 0012: FastAPI sirve el build en el mismo origen, sin CORS.
