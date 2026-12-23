# 0019 — Lotes con preset para que ContentCreator edite las imágenes de sus artículos

- **Estado:** Aceptado (contrato acordado con la persona usuaria el 2026-12-22 e implementado en B-40 el mismo día; ver «Ajustes al implementar»)
- **Fecha:** 2026-12-22
- **Fase:** B-40

## Contexto

ContentCreator (`~/Desktop/Proyectos/open-code-test/socialCreator`, Next.js) importa artículos
del newsroom cuyas imágenes son de terceros (p. ej. `estaticos-marca.com`) y **deben editarse**
antes de subirlas a Contentful. La persona usuaria quiere mandar a Flux Studio las imágenes de
**uno o de un lote de artículos** y que se les apliquen los efectos que elija: hoy ángulo, color y
luz, y más adelante otros.

Requisitos acordados (2026-12-22):

- **Un preset por lote**, pero cada lote puede llevar el suyo.
- El **ángulo entra en los presets**, aunque no todos lo usan. Cuesta ~13 min por imagen (ADR 0013);
  color y luz (ADR 0017 y 0018) tardan segundos.
- Más adelante, el preset podría elegirse solo según el tipo de artículo, pero los efectos aún no
  están cerrados: de momento la elige la persona usuaria.

Lo que ya existe y no basta: `POST /effects/render-batch` es síncrono, no guarda nada y no hace
ángulos. `POST /generations` procesa una imagen por petición, sin agrupar ni dar una referencia
externa.

## Decisión

Flux Studio añade dos recursos, **Preset** y **Lote**, y es la única app que conoce los efectos.
ContentCreator solo elige el nombre de un preset, sube las imágenes y recoge los resultados.

- **Preset**: combinación guardada con nombre de `angle?` + `effect?`, con el mismo `effect` que acepta
  `POST /generations` (`GenerationEffectSchema`). Un efecto nuevo se añade al preset y
  ContentCreator lo recibe sin cambios.
- **Lote**: N imágenes subidas por multipart, cada una con su `external_ref` (el id de la imagen en
  ContentCreator) y **una copia del preset** en el momento de crearlo. Se procesa en la cola de
  trabajos que ya existe, y los resultados se guardan como assets.
- Comunicación **de servidor a servidor y por consulta** (ContentCreator pregunta el estado). Flux
  Studio no llama de vuelta, no descarga URLs (evita SSRF y respeta la regla de no recibir rutas)
  y no necesita CORS.

### Contrato (bajo `/api/v1`; la fuente final serán los schemas Pydantic y el OpenAPI)

**Presets**

| Método | Ruta | Respuesta | Notas |
|---|---|---|---|
| GET | `/presets` | `PresetResponse[]` | Ordenados por nombre |
| POST | `/presets` | 201 `PresetResponse` | `{name (1–60), angle?, effect?}`; 422 si no hay ni `angle` ni `effect`, o si el efecto está mal formado; 404 paleta desconocida |
| PUT | `/presets/{id}` | `PresetResponse` | Mismo cuerpo; no cambia los lotes ya creados |
| DELETE | `/presets/{id}` | 204 | Los lotes conservan su copia |

```text
PresetResponse {
  id, name,
  angle: "left45" | "right45" | "low30" | "high30"
       | "high60" | "left45low30" | "right45low30" | "left45high30"  // B-42
       | null,
  effect: GenerationEffectSchema | null,   // palette | colors, intensity, foci, protect_subject
  uses_angle_engine: bool,                 // para avisar del tiempo
  estimated_seconds_per_image: int,        // ~780 con ángulo; unos segundos sin él (medir)
  created_at, updated_at
}
```

Un foco sin `x`/`y` va a la cara principal **de cada** imagen, como en `render-batch`.

**Lotes**

| Método | Ruta | Respuesta | Notas |
|---|---|---|---|
| POST | `/batches` | 202 `BatchResponse` | Multipart: `preset_id`, `images` (1–50, mismos límites que las subidas), `refs` (lista JSON de `external_ref`, en el mismo orden y del mismo tamaño, cada uno de 1–200 caracteres), `label?` (≤120) y `source?` (p. ej. `contentcreator`). 404 preset; 409 `not_installed` si el preset usa ángulo y el motor no está; 413; 422 si `refs` no cuadra con `images` o una imagen no se puede leer (el mensaje dice cuál) |
| GET | `/batches?limit&offset` | `BatchPage` | Más recientes primero |
| GET | `/batches/{id}` | `BatchResponse` | Estado del lote y de cada imagen |
| POST | `/batches/{id}/cancel` | 202 `BatchResponse` | Cancela lo que sigue en cola; lo que está en marcha se cancela en el siguiente punto de control |
| POST | `/batches/{id}/items/{item_id}/rerun` | 202 `BatchItemResponse` | **Retoque individual** desde la pantalla `/lotes/{id}`: cuerpo opcional `{angle?, effect?}` que sustituye al preset solo en esa imagen; sustituye el resultado del ítem |
| DELETE | `/batches/{id}` | `DeletionResult` | 409 si sigue en marcha; borra sus archivos |
| GET | `/assets/{id}` | binario | Ya existe; ContentCreator descarga así los resultados |

```text
BatchResponse {
  id, label, source,
  status: "queued" | "running" | "completed" | "partial" | "failed" | "cancelled",
  preset: PresetSnapshot,                  // copia; no cambia si se edita el preset
  total, done, failed,
  estimated_seconds_remaining: int | null,
  editor_path: "/lotes/{id}",              // ContentCreator lo une a su IMAGE_STUDIO_URL
  items: BatchItemResponse[],
  created_at, finished_at
}
BatchItemResponse {
  id, position, external_ref,
  status: "queued" | "running" | "completed" | "failed" | "cancelled",
  step, total_steps,                       // progreso del motor si lo hay
  error_kind, error_message,
  input_asset_id, output_asset_id, output_thumbnail_id,
  generation_id: string | null,            // si pasó por /generations (ángulo)
  override: {angle?, effect?} | null,      // si se retocó con rerun
  updated_at
}
```

`partial` = terminó con algún ítem `failed` o `cancelled` y otros `completed`.

### Procesamiento

- Cada ítem es un trabajo de la cola única que ya existe (un modelo residente). Con ángulo pasa por
  el mismo camino que `POST /generations` (`model_preference=angles`, `angle`, `effect`) y queda en
  el historial. Sin ángulo, aplica `services/effects/apply.py` y guarda el resultado como asset.
- Al arrancar, los ítems que no habían terminado pasan a `failed interrupted` (ADR 0006); el lote
  queda `partial` y se puede relanzar cada ítem con `rerun`.
- Migración nueva: `presets`, `batches` y `batch_items`.

### Pantallas

- `/presets` (o una sección dentro de `/efectos`): crear y editar presets desde los controles que ya
  existen (ángulo, paleta, intensidad, focos, proteger al jugador).
- `/lotes` y `/lotes/{id}`: lista y detalle de los lotes, con antes y después por imagen, progreso y
  «Retocar esta imagen» (abre los controles con el preset del lote y llama a `rerun`).

## Ajustes al implementar (2026-12-22)

Cambios **aditivos** o de detalle sobre el contrato de arriba; la fuente final son
`backend/app/schemas/batches.py` y el OpenAPI:

- **Nombres de preset únicos**, sin distinguir mayúsculas ni tildes: `POST`/`PUT /presets` dan 409
  si ya existe («Portada» = «pórtada»). ContentCreator muestra los nombres y dos iguales confundían.
- **Estimados medidos en el M4:** `estimated_seconds_per_image` = 780 con ángulo (la edición del
  benchmark, 782 s; desde el editor se midieron 13–26 min) y **2 sin él** (efecto con foco y
  proteger al jugador: 0,2–1,4 s por foto de hasta 2048 px, redondeado hacia arriba por el guardado).
  `estimated_seconds_remaining` suma lo de cada imagen pendiente y descuenta los pasos ya hechos.
- **`BatchItemResponse.input_thumbnail_id`** se añade (la pantalla lo necesita para el «antes»).
- **`rerun` sin cuerpo o con `{}`** vuelve a usar el preset del lote y quita el `override`. Borra el
  job, la edición del historial y el resultado anteriores; la entrada se conserva.
- **Edición e imagen comparten archivos**: con ángulo, la `Generation` usa la misma entrada que la
  imagen del lote y su resultado es el de la imagen. Por eso el historial no la borra por su cuenta
  (`DELETE /history/{id}` → 409, «Borrar todas» la salta); se va con el lote.
- **`jobs.kind = batch_item`** para las imágenes solo con efecto; las de ángulo son `generation`.
  La limpieza de `storage/` cuenta `batch_items` como referencias y espera a cualquier trabajo que
  no sea un entrenamiento.
- `failed` cuenta las imágenes falladas; las canceladas no. Un lote sin ninguna completada y con
  alguna fallada es `failed`; solo con canceladas, `cancelled`.
- `/lotes` también permite **crear un lote a mano** (preset + imágenes; las referencias son los
  nombres de archivo y `source=flux-studio`), para probar sin ContentCreator.
- Los formularios de preset y de retoque editan **un solo foco**, sin posición (va a la cara
  principal de cada imagen). Un preset creado por API con varios focos o con posición se puede
  usar, pero al editarlo en la pantalla se queda solo el primero.

## Alternativas consideradas

- **Controles de efectos en ContentCreator llamando a `/effects/render`**: cada efecto nuevo obliga
  a tocar las dos apps, y el ángulo no cabe en una llamada síncrona. Descartado.
- **Flux Studio como bandeja de entrada, retocando cada imagen a mano**: la persona usuaria quiere
  un preset por lote, con retoque opcional, no obligatorio. Se conserva como `rerun`.
- **Flux Studio descarga las URLs de terceros**: abre SSRF y rompe la regla de no recibir rutas ni
  recursos del cliente. Las descarga ContentCreator.
- **Webhook de vuelta a ContentCreator**: con las dos apps en local, consultar el estado es más
  simple y no se pierde nada si una de las dos está apagada.
- **Lotes en memoria con ZIP, como los de pronósticos (ADR 0016)**: un lote con ángulo puede durar
  horas y hay que poder recoger los resultados más tarde; hacen falta persistencia y assets.

## Consecuencias

- Flux Studio pasa a tener un consumidor externo: hay que mantener el contrato estable (cambios
  aditivos) o versionarlo.
- Un lote con ángulo es lento (~13 min por imagen en el M4) y bloquea la cola para el editor
  mientras dura. Revisar si molesta: prioridad del editor o lotes solo de noche.
- Pendiente para cuando los efectos estén cerrados: elegir el preset automáticamente por tipo de
  artículo, que se decidiría en ContentCreator usando estos mismos endpoints.
