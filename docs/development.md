# Desarrollo

## Requisitos

| Herramienta | Versión verificada | Notas |
|---|---|---|
| macOS | 27.2.1 en Apple M4, 24 GB | Hardware de referencia |
| Node | 22.22 (`engines`: `^22.18 \|\| >=24.12`) | |
| npm | 10.9 funciona con el lockfile existente | Ver problema conocido sobre npm 10 |
| Python | 3.13 (fijado en `backend/.python-version`) | uv lo selecciona solo |
| uv | 0.13 | Gestiona `.venv` y `uv.lock` |
| Git | 2.50 | |

## Primera instalación

```bash
make setup                         # npm ci + uv sync
cp backend/.env.example backend/.env           # opcional
cp frontend/.env.example frontend/.env.local   # opcional
make dev                           # o make dev-backend / make dev-frontend
```

Abrir <http://localhost:5173> → vista **Diagnóstico** debe mostrar «Conectado».

## Comandos

| Raíz | Qué hace |
|---|---|
| `make dev` | Backend + frontend juntos (`scripts/dev.sh`, Ctrl+C para ambos) |
| `make check` | Lint + formato + tipos + tests (BE y FE) — sin modificar archivos |
| `make format` | Autofix + formato |
| `make test` / `make lint` | Por separado |

Comandos por paquete: ver `frontend/AGENTS.md` y `backend/AGENTS.md`.

## Puertos y URLs

| Servicio | URL |
|---|---|
| Frontend (Vite) | <http://localhost:5173> |
| API | <http://127.0.0.1:8000/api/v1> |
| OpenAPI / Swagger | <http://127.0.0.1:8000/docs> |

## Variables de entorno

Cada app tiene su `.env.example` ([ADR 0002](decisions/0002-local-networking-and-config.md)). Los `.env` reales no se versionan.

### Backend (`backend/.env`, prefijo `FLUX_STUDIO_`)

| Variable | Defecto | Uso |
|---|---|---|
| `FLUX_STUDIO_ENVIRONMENT` | `development` | `development` \| `production` \| `test`. CORS y reload solo en development |
| `FLUX_STUDIO_HOST` | `127.0.0.1` | No cambiar a `0.0.0.0` salvo decisión explícita (ADR) |
| `FLUX_STUDIO_PORT` | `8000` | Si cambia, actualizar `VITE_API_BASE_URL` |
| `FLUX_STUDIO_LOG_LEVEL` | `info` | `debug` \| `info` \| `warning` \| `error` |
| `FLUX_STUDIO_CORS_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` | Lista JSON |

### Frontend (`frontend/.env.local`)

| Variable | Defecto | Uso |
|---|---|---|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000/api/v1` | Base de la API, incluyendo `/api/v1` |
| `VITE_ENABLE_MOCK_ENGINE` | `true` | Solo en desarrollo. `false` desactiva el motor simulado para ver el editor sin motores |

## Motor simulado del editor

En desarrollo, el editor usa un motor simulado (ADR 0005): recorre los estados reales del trabajo en unos 3 s y devuelve la imagen con un cambio de color y la marca «Resultado simulado». No existe en el build de producción.

Para probar los errores, incluye en la instrucción:

| Palabra clave | Resultado |
|---|---|
| `#fallo` | Falla a mitad de la edición (`inference`) |
| `#memoria` | Falla al cargar el modelo (`out_of_memory`) |

## Tests del frontend

- `src/__tests__/setup.ts` simula `URL.createObjectURL` y `createImageBitmap` (que jsdom no tiene); por defecto, toda imagen se decodifica como 800 × 600.
- `src/__tests__/fixtures.ts`: datos de prueba y `scriptedEngine()`, un motor controlable desde el test (`emit`, `succeed`, `fail`).

## Problemas conocidos

- **`npm install` falla con `Cannot read properties of null (reading 'edgesOut')`** (npm 10.9, al resolver el árbol sin lockfile). Con `package-lock.json` presente funciona. Si hay que regenerar el lockfile: `npx -y npm@11 install`.
- **Aviso de uv `VIRTUAL_ENV=… does not match the project environment`**: hay otro venv activo en la shell. Es inofensivo (uv usa `backend/.venv`); se elimina con `deactivate`.
- **`npm audit`** reporta vulnerabilidades *moderate* en dependencias de desarrollo; ver `STATUS.md` → riesgos.
- **La recarga en caliente no sustituye el motor del editor:** el store crea la instancia al iniciarse. Tras cambiar `services/generation/`, recarga la página.
- **Puerto 5173 ocupado:** Vite usa `strictPort` y falla en lugar de cambiar de puerto (CORS depende de él). Liberar el puerto: `lsof -tiTCP:5173 -sTCP:LISTEN | xargs kill`.
