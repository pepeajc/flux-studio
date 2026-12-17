# Desarrollo

## Requisitos

| Herramienta | Versión verificada | Notas |
|---|---|---|
| macOS | 27.2.1 en Apple M4, 24 GB | Hardware de referencia para los motores locales; sin Apple Silicon, el motor FAST puede correr en la nube (ADR 0015) |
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
| `make start` | **Uso diario**: compila el frontend (`make build`) y lo sirve el backend junto a la API en <http://127.0.0.1:8000>, en modo `production` (sin recarga, sin motor simulado, sin CORS; ADR 0012) |
| `make build` | Solo compila el frontend con la API relativa (`/api/v1`) en `frontend/dist` |
| `make api-types` | Vuelca el OpenAPI del backend y regenera los tipos TS (`ADR 0008`) |
| `make check` | Tipos de la API al día + lint + formato + tipos + tests (BE y FE) — sin modificar archivos |
| `make format` | Autofix + formato |
| `make test` / `make lint` | Por separado |

Comandos por paquete: ver `frontend/AGENTS.md` y `backend/AGENTS.md`.

### Tipos de la API (ADR 0008)

Los contratos viven en los schemas Pydantic. Tras cambiarlos: `make api-types` (escribe
`frontend/src/types/openapi.json` y regenera `frontend/src/types/api.gen.ts`), ajusta los alias
de `frontend/src/types/api.ts` si cambia un nombre público y confirma los dos archivos
generados. `make check` regenera y falla si hay diferencias sin confirmar.

## Puertos y URLs

| Servicio | URL |
|---|---|
| Frontend (Vite, `make dev`) | <http://localhost:5173> |
| App completa (`make start`) | <http://127.0.0.1:8000> |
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
| `FLUX_STUDIO_STORAGE_DIR` | `<repo>/storage` | Imágenes, miniaturas y `flux_studio.db` |
| `FLUX_STUDIO_PRONOSTICO_LOGOS_DIR` | `<repo>/storage/pronostico_logos` | PNG normalizados de los equipos NBA (marcas registradas, fuera de Git); los copia `scripts/sync_pronostico_logos.py` |
| `FLUX_STUDIO_MAX_UPLOAD_BYTES` | `52428800` (50 MB) | Igual que el frontend |
| `FLUX_STUDIO_MAX_IMAGE_SIDE` / `MIN_IMAGE_SIDE` | `8192` / `64` | Igual que el frontend |
| `FLUX_STUDIO_MAX_WORKING_SIDE` | `4096` | Tope de la copia de trabajo que recibe el motor (ADR 0014); el original se conserva |
| `FLUX_STUDIO_ENABLE_MOCK_PROVIDER` | vacío (= activo solo en `development`) | Motor simulado |
| `FLUX_STUDIO_MOCK_DELAY_SCALE` | `1.0` | Multiplica los tiempos del simulador (`0` = instantáneo) |
| `FLUX_STUDIO_TRAINING_BASE_MODEL_DIR` | `<repo>/models/FLUX.2-klein-base-4B` | Pesos del base entrenable para LoRAs de edición (Fase 6) |
| `FLUX_STUDIO_KLEIN_BASE_PROVIDER_ENABLED` | `true` | Motor Klein Base para aplicar LoRAs entrenados sobre el base (ADR 0011); usa los pesos de la fila anterior |
| `FLUX_STUDIO_KLEIN_BASE_QUANTIZE` | `4` | Cuantización al cargar Klein Base en el editor |
| `FLUX_STUDIO_KLEIN_BASE_SMALL_TEXT_ENCODER` | `false` | Dejarlo en `false`: con el text encoder pequeño el base ignora la referencia (medido el 2026-12-07) |
| `FLUX_STUDIO_KLEIN_BASE_MLX_CACHE_LIMIT_GB` | `2.0` | Tope de la caché de MLX de Klein Base |
| `FLUX_STUDIO_QWEN_ANGLES_PROVIDER_ENABLED` | `true` | Motor de ángulos Qwen-Image-Edit-2511 (ADR 0013); solo se elige a mano |
| `FLUX_STUDIO_QWEN_ANGLES_MODEL_DIR` | `<repo>/models/Qwen-Image-Edit-2511` | Pesos de Qwen-Image-Edit-2511 (revisión 6f3ccc0, 57,7 GB) |
| `FLUX_STUDIO_QWEN_ANGLES_LIGHTNING_PATH` | `<repo>/models/Qwen-Image-Edit-2511-Lightning/…-8steps-V1.0-bf16.safetensors` | LoRA Lightning de 8 pasos |
| `FLUX_STUDIO_QWEN_ANGLES_LORA_PATH` | `<repo>/models/Qwen-Image-Edit-2511-Multiple-Angles-LoRA/mflux-keys.safetensors` | LoRA de ángulos de fal con las claves renombradas a `diffusion_model.` |
| `FLUX_STUDIO_QWEN_ANGLES_QUANTIZE` | `4` | Cuantización al cargar (la medida) |
| `FLUX_STUDIO_QWEN_ANGLES_LORA_SCALE` | `0.9` | Intensidad del LoRA de ángulos (la de la ficha de fal) |
| `FLUX_STUDIO_QWEN_ANGLES_MLX_CACHE_LIMIT_GB` | `2.0` | Tope de la caché de MLX del motor de ángulos |
| `FLUX_STUDIO_CLOUDFLARE_PROVIDER_ENABLED` | `true` | Con credenciales, ofrece el motor en la nube (ADR 0015); se puede desactivar para ocultarlo |
| `FLUX_STUDIO_CLOUDFLARE_ACCOUNT_ID` | vacío | Account ID de Cloudflare; también acepta `CLOUDFLARE_ACCOUNT_ID` |
| `FLUX_STUDIO_CLOUDFLARE_API_TOKEN` | vacío | Token con Workers AI Read+Edit; también acepta `CLOUDFLARE_API_TOKEN` |
| `FLUX_STUDIO_CLOUDFLARE_MODEL` | `@cf/black-forest-labs/flux-2-klein-4b` | Solo el 4B está cableado al catálogo |
| `FLUX_STUDIO_CLOUDFLARE_TIMEOUT_SECONDS` | `120` | Timeout de la petición |
| `FLUX_STUDIO_CLOUDFLARE_MAX_REFERENCE_SIDE` | `511` | Lado máximo de la referencia (Cloudflare exige <512) |
| `FLUX_STUDIO_CLOUDFLARE_MAX_OUTPUT_SIDE` | `1920` | Lado máximo de salida |
| `FLUX_STUDIO_SERVE_FRONTEND` | `false` | Sirve `frontend/dist` desde el backend (`make start` lo activa; ADR 0012). Sin build, el backend no arranca |
| `FLUX_STUDIO_FRONTEND_DIST_DIR` | `frontend/dist` | Dónde está el build que se sirve |
| `FLUX_STUDIO_PREVENT_SLEEP` | `true` | Mantiene el Mac despierto (`caffeinate -i`) mientras haya trabajos en cola o en marcha y 2 min después de vaciarse la cola (B-22, B-25). Los tests lo desactivan |

### Frontend (`frontend/.env.local`)

| Variable | Defecto | Uso |
|---|---|---|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000/api/v1` | Base de la API, incluyendo `/api/v1` |

## Motor simulado

En `development`, el backend edita con un motor simulado (`app/services/inference/mock.py`, ADR 0006). Recorre los estados reales del trabajo en unos 3 s y devuelve la imagen con un cambio de color y la marca «Resultado simulado». Para ver la app sin motores: `FLUX_STUDIO_ENABLE_MOCK_PROVIDER=false` (`POST /generations` responde 409 `not_installed`).

Para probar los errores, incluye en la instrucción:

| Palabra clave | Resultado |
|---|---|
| `#fallo` | Falla a mitad de la edición (`inference`) |
| `#memoria` | Falla al cargar el modelo (`out_of_memory`) |

## Datos locales

Todo lo que genera la app vive en `storage/` (ignorado por Git). Para empezar de cero, para el backend y borra la carpeta: se vuelve a crear al arrancar. Los trabajos que estaban en curso cuando se paró el backend aparecen como «Interrumpida».

## Efectos de color (B-29)

La pantalla `/efectos` aplica un mapa de degradado con Pillow (ADR 0017): no usa motores de imagen,
red ni variables de entorno nuevas, y no guarda nada en `storage/`. Las paletas predefinidas están en
`backend/app/services/effects/gradient_map.py`. El **foco** busca la cara principal con Apple Vision (`pyobjc-framework-Vision`, solo macOS, ADR 0018): sin ella arranca en un punto fijo y se mueve a mano. Para comparar el efecto con retoques hechos a mano,
copia los pares a `models/benchmarks/b29/pairs/` (`pN-original.jpg` y `pN-retouched.jpg`; ignorado por
Git) y mide el error medio con el servicio.

## Pronósticos NBA (B-37)

La pantalla `/pronosticos` compone enfrentamientos con Pillow, sin motores de imagen ni llamadas a
la nube. Los logos son marcas registradas y **no están en el repositorio**: se normalizan una vez
en el proyecto aparte (`~/Escritorio/nba`, ver su `PLAN_GENERADOR_PRONTICOS.md`) y se copian a
`storage/pronostico_logos/`.

```bash
# 1) normalizar los logos (una vez; cairosvg solo hace falta en este paso)
uv run --with cairosvg --with pillow python ~/Escritorio/nba/normalize_logos.py

# 2) copiarlos a storage/ (desde backend/)
cd backend && uv run ../scripts/sync_pronostico_logos.py
# --source /ruta/a/nba/assets/logos   si los PNG están en otro sitio
```

- Formatos: 16:9 (1920×1080), 1:1 (1080×1080) y 3:5 (1080×1800); la geometría va en coordenadas
  relativas y los tres comparten diseño.
- Cortes: **Diagonal** (recto), **Rayo** (tres tramos, como un relámpago) y **Onda** (curva en S
  suave, sin cerrarse). El logo se dibuja por encima del corte.
- Colores de fondo: la pantalla parte del color de cada equipo y permite sustituirlos con dos
  selectores de color. Si se dejan como están, el backend ajusta el contraste cuando los dos
  equipos se parecen; un color elegido a mano se respeta tal cual. «Restablecer colores» vuelve a
  los del equipo.
- Los logos se recortan a su contenido antes de escalarlos y el contorno blanco y la sombra se
  calculan en un lienzo con margen, así que no se recortan en ningún logo. Ocupan el 72 % de su
  hueco en 16:9, el 85 % en 1:1 y el 100 % en 3:5. El contorno añadido mide 4 px sobre la
  referencia de 768 (10 px en 16:9 a 1920, 6 px a 1080); se suma al borde blanco propio de cada logo.
- Vista previa: la imagen siempre encaja en el panel (también el 3:5 vertical) y se muestra
  escalada, no a su tamaño de exportación. El panel usa una fila de grid de altura fija; si la
  fila crece con la altura intrínseca de la imagen, la recorta.
- Un equipo sin logo se lista con `has_logo=false` y el render responde 409 `not_installed`.
  Los 30 equipos tienen logo (Pelicans se rasterizó desde su SVG con Chrome en modo headless y
  fondo transparente; el de Cavaliers es la «C» suelta, y es el que se quiere).
- Sin persistencia: el PNG vuelve en `POST /pronosticos/render` y no se guarda en `storage/` ni en
  el historial. La descarga la hace el navegador desde el mismo blob de la vista previa.
- El catálogo (30 equipos) y los colores de fondo están en
  `backend/app/services/pronosticos/teams.json`; se pueden editar a mano.

## Tamaño de trabajo (ADR 0014)

Antes de llamar al motor, `GenerationWork` hace una copia reducida de la imagen
(`resize_for_work`): corrige la orientación EXIF, la convierte a PNG/RGB y la reduce al lado mayor
pedido. **El original se guarda intacto** y sigue en el historial.

- El editor ofrece **Automático** (ajusta a los megapíxeles del motor resuelto y no amplía) y
  presets de 512 a 4096 px. Muestra el tamaño original y el de la copia.
- `POST /generations` acepta `max_input_side` (64–`FLUX_STUDIO_MAX_WORKING_SIDE`). Sin ese campo
  no se reescala (clientes propios); el editor siempre manda un valor.
- Se aceptan fotos de hasta 8192 px y 50 MB. La copia de trabajo nunca supera 4096 px desde la UI.
- Los proveedores remotos aplican además su propio límite (por ejemplo, Cloudflare exige
  referencias de menos de 512 px).

## Motor de ML (Fase 4)

Dependencias de ML en un **grupo aislado** `ml` del backend (`backend/pyproject.toml`, PEP 735); no se instalan con `make setup` ni con `uv sync` normal. Pesos en `models/` (ignorado por Git). Investigación y benchmark: `docs/research/klein.md`.

```bash
# dependencias (mflux 0.24 + mlx 0.32 + torch 2.15, wheels cp313 verificados 2026-12-04)
cd backend && uv add --group ml "mflux>=0.24,<0.25"   # solo si hay que cambiar el lockfile
cd backend && uv run --group ml python -c "import mflux"   # humo: entorno con ML

# pesos (una vez; ~23,7 GB en models/FLUX.2-klein-4B, layout del repo de HF — el transformer va duplicado en dos layouts)
HF_HUB_DISABLE_XET=1 backend/.venv/bin/hf download black-forest-labs/FLUX.2-klein-4B --local-dir models/FLUX.2-klein-4B

# generación de prueba por CLI (medido: pico 8,42 GB a 512²)
HF_HUB_DISABLE_XET=1 backend/.venv/bin/mflux-generate-flux2 \
  --model ../../models/FLUX.2-klein-4B --base-model flux2-klein-4b \
  --quantize 4 --mlx-cache-limit-gb 2 --low-ram --small-text-encoder \
  --prompt "un zorro rojo en la nieve" --width 1024 --height 1024 --steps 4 --seed 42
```

- La descarga inicial de `hf` avisa de peticiones sin autenticar (más lento sin `HF_TOKEN`); es normal.
- mflux también puede descargar repos **pre-cuantizados** (`mflux-community/…-mflux-qN`) por sí solo si no se le da ruta local; decidimos el upstream completo para poder comparar bf16/q8/q4 y el text encoder pequeño en el benchmark.
- Los pesos cuantizados persistentes se crean con `mflux-save --path models/<nombre>` y se cargan igual.

## Motor FAST en el backend (Fase 4)

Con el grupo `ml` y los pesos en `models/FLUX.2-klein-4B`, el backend edita de verdad
(`app/services/inference/klein.py`): carga diferida en la primera edición (pesos locales en el
SSD), inferencia fuera del bucle de eventos, progreso por pasos reales y cancelación.
`FLUX_STUDIO_KLEIN_PROVIDER_ENABLED=false` lo desactiva (la preferencia `fast` cae al motor
simulado en desarrollo o responde 409 `not_installed`).

Variables (`FLUX_STUDIO_`): `KLEIN_MODEL_DIR` (por defecto `<raíz>/models/FLUX.2-klein-4B`),
`KLEIN_QUANTIZE` (4; nulo = bf16), `KLEIN_SMALL_TEXT_ENCODER` (true) y
`KLEIN_MLX_CACHE_LIMIT_GB` (2,0). Valores del benchmark del M4 24 GB
(`docs/research/benchmarks/2026-12-04-klein4b.md`).

Medido a 512² con el provider (seed 42): 4 ediciones seguidas de ~25 s (el modelo queda
residente; la segunda y siguientes no recargan), pico MLX 9,9–10 GB, RSS del proceso ~4,3 GB y
salida determinista. El text encoder y el transformer permanecen cargados entre ediciones
(Flux2 recodifica el prompt en cada llamada).

El destilado exige 4 pasos: si la API recibe otro valor, el trabajo falla con `invalid_input`.

## Motor QUALITY en el backend (Fase 5)

FLUX 3 Image Klein con los pesos **pre-cuantizados q4** de la comunidad mflux (5,3 GB, sin
gating; la licencia FLUX Kommunity aplica igual). Investigación y benchmark:
`docs/research/flux3-klein.md` y `docs/research/benchmarks/2026-12-05-quality.md`.

```bash
# pesos (una vez; ~5,0 GiB en models/flux-3-image-klein-mflux-q4)
HF_HUB_DISABLE_XET=1 backend/.venv/bin/hf download mflux-community/flux-3-image-klein-mflux-q4 \
  --local-dir models/flux-3-image-klein-mflux-q4

# edición de prueba por CLI (medido a 1024²: ~9,5 min, pico MLX 5,7 GB)
backend/.venv/bin/mflux-generate-flux3-edit --model models/flux-3-image-klein-mflux-q4 \
  --base-model flux3-image-klein --image-paths entrada.png --prompt "…" \
  --width 1024 --height 1024 --seed 42 --low-ram --mlx-cache-limit-gb 2
```

Variables (`FLUX_STUDIO_`): `FLUX3_PROVIDER_ENABLED` (true), `FLUX3_MODEL_DIR` (por defecto
`<raíz>/models/flux-3-image-klein-mflux-q4`) y `FLUX3_MLX_CACHE_LIMIT_GB` (2,0).

- 16 pasos fijos; otro valor → `invalid_input`. Salida hasta ~1 MP (la medida).
- Solo hay **un modelo residente**: alternar FAST y QUALITY recarga el otro (menos de 10 s).
- **Auto** usa QUALITY si cabe en memoria (ADR 0007), así que una edición en Auto tarda
  ~1 min 50 s a 512² y ~9,5 min a 1024². Para iterar rápido, elige FAST.
- Los pesos de Kontext q4 descargados durante la evaluación (~9 GB) ya no están en el
  repositorio: se borraron (2026-12-06) porque la app no los usa; el benchmark de
  Kontext queda documentado en `docs/research/benchmarks/2026-12-05-quality.md`.
La spec de parámetros por motor viaja en `GET /models` (`engine_spec`) y el frontend la consume:
oculta los controles fijos y ajusta los valores al motor resuelto.

## Motor en la nube (B-32, ADR 0015)

En equipos sin Apple Silicon, FAST puede ejecutarse en **Cloudflare Workers AI** con el mismo
FLUX.2 Klein 4B. Solo se usa si se elige **Nube** (`model_preference=cloud`); Auto nunca envía
imágenes fuera del equipo. Con credenciales aparece en el catálogo; se oculta con
`FLUX_STUDIO_CLOUDFLARE_PROVIDER_ENABLED=false`.

```bash
# Cuenta gratuita de Cloudflare + token con Workers AI Read+Edit
# (Workers AI → Use REST API → Create a Workers AI API Token).
export CLOUDFLARE_ACCOUNT_ID=...
export CLOUDFLARE_API_TOKEN=...
# También valen FLUX_STUDIO_CLOUDFLARE_ACCOUNT_ID / ..._API_TOKEN, o un `local.env` en la raíz.
# Para ocultar el motor: export FLUX_STUDIO_CLOUDFLARE_PROVIDER_ENABLED=false
```

- La app lee `backend/.env` y `local.env` de la raíz; lo exportado tiene prioridad. Los valores
  nunca aparecen en logs ni en la API.
- **Referencia:** la copia de trabajo (ADR 0014) se reduce además a **<512 px** con el mismo
  helper; la **salida** conserva el tamaño elegido (256–1920, múltiplos de 16).
- Receta fija: 4 pasos y `guidance` 1,0; `seed` se envía. Cuota gratuita de 10.000 neuronas/día
  (~57 ediciones a 1024², ~230 a 512²); al agotarse, 429 → error `quota`.
- No admite LoRA ni el motor de ángulos (409). No hay pesos locales ni memoria que liberar.
- **Moderación de contenido:** Cloudflare puede rechazar la salida (`content`) al editar personas
  reales, incluso con cambios neutros y de forma intermitente (B-34). No se intenta eludir; para
  retratos o primeros planos usa los motores locales.
- Cloudflare declara *zero data retention*; aun así, la imagen sale del equipo. Licencia BFL
  Terms of Service (no Apache 2.0). Solo el 4B está cableado al catálogo.
- Progreso: estado `running` sin pasos (la UI no inventa una barra).

## Entrenamiento LoRA en el backend (Fase 6)

`POST /api/v1/trainings` lanza un `mflux-train` real en un **subproceso** aislado
(`app/services/training_runner.py`): un fallo de memoria o de Metal no tumba la API y al salir
el proceso libera toda su memoria. La receta (config JSON de mflux) se guarda íntegra en la fila
del run; los checkpoints reanudables los escribe mflux bajo el directorio del run.

- **Bases entrenables** (`GET /api/v1/trainings/bases`): el destilado klein-4B (solo txt2img,
  reutiliza `KLEIN_MODEL_DIR`) y `FLUX.2-klein-base-4B` (txt2img + edición; 22 GB descargados con
  el comando de abajo). Ambas revisiones están verificadas contra la API de HF (2026-12-07).
- **Receta por defecto** = la de los benchmarks del M4 (q8, gradient checkpointing, low_ram,
  caché 2 GB, rank 16, AdamW 1e-4); pico medido ~11,6 GB a 512², sin swap.
- **Progreso:** el runner parchea el `tqdm` de mflux y emite una línea JSON por paso; el trabajo
  lo traduce a `running n/N` en `GET /jobs/{id}` y SSE.
- **Cancelar** envía SIGTERM: el runner lanza `StopTrainingException` en el siguiente paso y
  mflux guarda un checkpoint antes de salir. El run queda reanudable.
- **Reanudar:** `POST /api/v1/trainings/{id}/resume` crea un run nuevo con la misma receta que
  continúa desde el último checkpoint (sigue escribiendo en el directorio del run original).
- Antes de entrenar, el backend libera el motor residente de edición (`release_resident`).

```bash
# pesos del base entrenable (una vez; ~22 GB en models/FLUX.2-klein-base-4B, revisión a3b4f48)
HF_HUB_DISABLE_XET=1 backend/.venv/bin/hf download black-forest-labs/FLUX.2-klein-base-4B \
  --local-dir models/FLUX.2-klein-base-4B
```

Aceptación medida vía API (2026-12-07, destilado, 2 imágenes 512², seed 42): entrenamiento
completo de 10 pasos en ~4 min (~24 s/paso, algo más lento que el benchmark CLI, que medía
14,6–17,5 s/paso), cancelación en marcha con checkpoint guardado y resume que continúa desde él.
A 1024² (benchmark CLI del 2026-12-08) cabe con la misma huella (~11,5 GB), pero es 3–4,5×
más lento: 58 s/paso txt2img y 134 s/paso de edición. Por eso la receta sigue en 512² por defecto.

## Tests del backend

- `tests/conftest.py`: `make_settings()` y los fixtures `settings` y `client`, con almacenamiento en un directorio temporal y el motor simulado instantáneo. **Los tests nunca tocan `storage/` del repositorio.**
- `tests/images.py`: imágenes de prueba en memoria (Pillow).
- `tests/test_job_manager.py`: carreras del gestor con un provider controlable (`GatedProvider`).
- Si tocas concurrencia, repite la batería varias veces: `for i in $(seq 1 20); do uv run pytest -q | tail -1; done | sort | uniq -c`.

## Tests del frontend

- `src/__tests__/setup.ts` simula `URL.createObjectURL` y `createImageBitmap` (que jsdom no tiene); por defecto, toda imagen se decodifica como 800 × 600.
- `src/__tests__/fixtures.ts`: datos de prueba (`modelFixture`, `jobFixture`, `generationFixture`…) y `scriptedEngine()`, un motor controlable desde el test (`emit`, `succeed`, `fail`).
- `apiEngine.spec.ts` usa un `EventSource` falso (`FakeStream`) para simular el SSE.
- Los stores llaman a la API con funciones que se resuelven en cada carga (`useRemote(() => api.x())`), para que `vi.spyOn(api, 'x')` funcione aunque el store ya exista.

## Problemas conocidos

- **Klein Base con el text encoder pequeño edita mal**: ignora la imagen de referencia y dibuja otra cosa, con o sin LoRA (q4 y q8). FAST sí funciona con el pequeño. Klein Base usa el completo (`FLUX_STUDIO_KLEIN_BASE_SMALL_TEXT_ENCODER=false`).

- **`npm install` falla con `Cannot read properties of null (reading 'edgesOut')`** (npm 10.9, al resolver el árbol sin lockfile). Con `package-lock.json` presente funciona. Si hay que regenerar el lockfile: `npx -y npm@11 install`.
- **`frontend/.npmrc` activa `legacy-peer-deps`**: `openapi-typescript` 7 declara peer TypeScript `^5.x` y el proyecto usa TS 6 (ADR 0008). La salida generada compila bien; quitar el `.npmrc` cuando el peer range admita TS 6.
- **Aviso de uv `VIRTUAL_ENV=… does not match the project environment`**: hay otro venv activo en la shell. Es inofensivo (uv usa `backend/.venv`); se elimina con `deactivate`.
- **Descargas de Hugging Face se quedan colgadas sin progreso en esta red** (HTTP directo y XET). Solución: arrancar la descarga con `HF_HUB_DISABLE_XET=1` y un `HF_TOKEN`; si se corta, se reanuda con repetir el mismo comando. También afecta a mflux la primera vez que baja el text encoder pequeño.
- **`npm audit`** reporta vulnerabilidades *moderate* en dependencias de desarrollo; ver `STATUS.md` → riesgos.
- **La recarga en caliente no sustituye el motor del editor:** el store crea la instancia al iniciarse. Tras cambiar `services/generation/`, recarga la página.
- **`Content-Disposition` no se ve desde JavaScript** en peticiones al backend (otro origen); la descarga funciona igual. Compruébalo con `curl -D -`.
- **`RuntimeError: There is no Stream(cpu, N) in current thread`** (MLX): un modelo se cargó
  en un hilo y se usó en otro. Todo el trabajo de MLX debe ir por `ResidentSlot.run` (un único
  hilo); no uses `asyncio.to_thread` con mflux.
- **Dos procesos con modelos cargados a la vez** (por ejemplo `make dev` y un script de mflux)
  compiten por la memoria unificada: MLX se queda en `wait_for_capacity` y los pasos pasan de
  ~7 s a más de 200 s. Para medir, cierra o deja inactivo el backend.
- **Un trabajo se para minutos y luego sigue** (sin errores, CPU del proceso al 0 %): el Mac se
  ha dormido. Todo el sistema se congela y el trabajo sigue al despertar. Compruébalo con
  `pmset -g log | grep -E '\t(Sleep|Wake|DarkWake) '`. El backend impide el reposo por
  inactividad mientras haya trabajos y 2 min después (B-22, B-25; verás `caffeinate -i -w <pid>` en
  `pmset -g assertions`), pero **cerrar la tapa** sin pantalla externa y corriente duerme el Mac
  igual. Para entrenamientos de horas, déjalo enchufado y con la tapa abierta.
- **Entrenamientos LoRA con swap alta** (B-23, 2026-12-10): el run de Klein Base a 512² llega a 9–11 GB de
  swap en un Mac de 24 GB y se para o se ralentiza. Antes de lanzar, cierra Chrome/VS Code y comprueba
  `sysctl vm.swapusage`. Para parar en seguro, cancela el job (`POST /api/v1/jobs/{id}/cancel`): guarda un
  checkpoint en el paso siguiente; reanuda con `POST /api/v1/trainings/{id}/resume`. El contador de pasos de
  `GET /jobs/{id}` puede ir con retraso en un run reanudado: fíate del checkpoint (`latest_checkpoint`).
- **Tandas lanzadas a mano (scripts, CLI de mflux) fuera del backend:** envuelve **toda** la
  cadena en un solo `caffeinate -i …`. Entre dos comandos con su propio `caffeinate` queda un
  hueco sin aserción y, si el temporizador de reposo ya venció, el Mac se duerme y no despierta
  hasta tocar el teclado (pasó el 2026-12-09 en B-23). Para despertarlo en remoto durante un
  *DarkWake*: `caffeinate -u -t 5`.
- **LoRAs de Qwen-Image-Edit en mflux 0.24** (B-23): los de formato PEFT de diffusers
  (`transformer.…lora_A/B`) no se reconocen (renombrar el prefijo a `diffusion_model.`), y las
  capas de modulación (`img_mod.1`/`txt_mod.1`) no están en el mapeo: mflux las ignora con un
  aviso de «unmatched keys». `scripts/b23_qwen_angles.py` resuelve las dos cosas. Con
  `--low-ram`, el modelo no se puede reutilizar entre ediciones (libera el text encoder).
- **Puerto 5173 ocupado:** Vite usa `strictPort` y falla en lugar de cambiar de puerto (CORS depende de él). Liberar el puerto: `lsof -tiTCP:5173 -sTCP:LISTEN | xargs kill`.
