# 0012 — Uso diario: el backend sirve el frontend compilado

- **Estado:** Aceptado
- **Fecha:** 2026-12-08
- **Fase:** posterior a la Fase 6 (B-06)

## Contexto

La app solo puede correr en este Mac: los pesos (~50 GB), MLX y los entrenamientos exigen
Apple Silicon, y la API escucha en `127.0.0.1` (ADR 0002). «Desplegar» no significa publicarla
en internet, sino cómo se usa a diario fuera del modo desarrollo.

`make dev` arranca Vite (`:5173`, recarga en caliente) y el backend con recarga automática y
CORS para el origen de Vite. Para usar la app, eso es una configuración de desarrollo: dos
procesos, dos orígenes, y cualquier cambio de un archivo reinicia el backend y descarga el
modelo residente.

Alternativas consideradas (decididas por la persona usuaria el 2026-12-08):

1. **Seguir con `make dev`** para todo. Coste cero, pero con las pegas de arriba.
2. **El backend sirve el build del frontend** (elegida): un proceso, un origen, sin CORS.
3. **Acceso desde otros dispositivos de la red local** (iPad, móvil). Exige escuchar fuera de
   `127.0.0.1` y añadir autenticación; contradice la regla de seguridad local. Descartada de
   momento.

## Decisión

1. **`make start`** compila el frontend con `VITE_API_BASE_URL=/api/v1` (relativa: mismo
   origen) y arranca el backend con `FLUX_STUDIO_ENVIRONMENT=production` y
   `FLUX_STUDIO_SERVE_FRONTEND=true`. La app queda en <http://127.0.0.1:8000>.
2. **`app/frontend.py`** registra, después de los routers de la API, una ruta comodín: un
   archivo existente de `frontend/dist` se sirve tal cual; cualquier otra ruta devuelve
   `index.html` (rutas de Vue Router con historial). Las rutas bajo `/api` siguen dando 404 en
   JSON. Las rutas se resuelven dentro de `dist` (nada fuera de él), y la ruta no aparece en el
   OpenAPI.
3. **Caché:** `dist/assets/*` lleva huella en el nombre → `immutable` un año; `index.html` y los
   archivos públicos → `no-cache`, para que una compilación nueva se vea al recargar.
4. **Producción local:** sin recarga automática, sin motor simulado y sin CORS (que solo existe
   en `development`). La API sigue en `127.0.0.1`.
5. Si falta el build, el backend no arranca y lo dice («Ejecuta `make start`»).

## Consecuencias

- Dos modos: `make dev` para desarrollar (Vite, recarga, motor simulado si no hay pesos) y
  `make start` para usarla.
- `make start` recompila el frontend cada vez (unos segundos); `frontend/dist` sigue fuera de
  Git.
- El panel de Ajustes muestra la URL de la API como `/api/v1` en este modo.
- Si algún día se quiere acceder desde otro dispositivo, hará falta un ADR nuevo (red local y
  autenticación).
