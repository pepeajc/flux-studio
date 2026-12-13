# 0014 — Copia de trabajo con resolución limitada

- **Estado:** Aceptado
- **Fecha:** 2026-12-12
- **Fase:** B-33 (fuera de fase: la fase activa es ninguna)

## Contexto

La app aceptaba imágenes de hasta 20 MB y 4096 px de lado, y enviaba el archivo original al
motor. Los motores deciden el tamaño de **salida** (FAST hasta 4 MP; QUALITY, Klein Base y
ángulos hasta ~1 MP), pero no siempre reducen la **referencia**:

- QUALITY y Klein Base reescalan la referencia al tamaño de salida (`_prepare_reference`).
- FAST no la reescala: una foto de 4096 × 3072 llega entera a mflux aunque la salida se limite a
  4 MP, con el coste de tiempo y memoria que eso implica.
- Un proveedor en la nube puede imponer límites aún menores (Cloudflare rechaza referencias de
  512 × 512 o más).

La persona usuaria quiere poder reducir cualquier imagen antes de retocarla para evitar tiempos
excesivos, sin que la app rechace fotos grandes.

## Alternativas consideradas

1. **Reescalar en la subida y guardar solo la imagen reducida.** Simple, pero destructivo: el
   historial pierde el original y no se puede volver a editar a otra resolución.
2. **Reescalar solo en el navegador.** Ahorra subida, pero no protege a los clientes de la API y
   duplica la lógica; el navegador tendría que decodificar la imagen completa.
3. **Copia de trabajo por edición + control en el editor (elegida).** El original se conserva;
   el motor recibe un PNG reducido; el backend impone un tope duro y la UI elige un tamaño.
4. **No reescalar (statu quo).** Mantiene el problema de tiempo/memoria y sigue rechazando fotos
   de más de 4096 px.

## Decisión

1. **Límites de subida revisados:** 50 MB y 8192 px de lado mayor (`FLUX_STUDIO_MAX_UPLOAD_BYTES`,
   `FLUX_STUDIO_MAX_IMAGE_SIDE`). Una foto de cámara o un panorama habitual ya entra.
2. **Copia de trabajo:** `POST /api/v1/generations` acepta `max_input_side` opcional (64–4096,
   `FLUX_STUDIO_MAX_WORKING_SIDE`). `GenerationWork` genera un PNG reducido con
   `resize_for_work()` antes de llamar al motor:
   - corrige la orientación EXIF (mflux guardaba la referencia sin transponerla),
   - convierte a RGB (sin alfa),
   - reduce con LANCZOS si hace falta y **nunca amplía**.
   El asset de entrada se guarda intacto: no hay migración ni pérdida del original.
3. **Editor:** selector «Tamaño de trabajo» con **Automático** y presets (512–4096 px).
   - Automático ajusta el lado mayor a los megapíxeles publicados por el motor resuelto
     (`engine_spec.max_megapixels`) y no amplía; sin spec, 2048 px.
   - El preset explícito manda, limitado al tamaño original y al tope del backend.
   - La UI muestra el tamaño original y el efectivo de la copia.
4. **Proveedores remotos (futuro):** el límite del proveedor se aplica dentro de su provider
   (por ejemplo, Cloudflare a <512 px), independientemente del tamaño de trabajo elegido.

## Consecuencias

- Las ediciones con FAST dejan de arrastrar referencias enormes; QUALITY/Klein Base ya no
  cambian porque su copia de trabajo coincide con la salida.
- El original sigue en el historial y se puede volver a editar con otro tamaño.
- El tamaño efectivo no se persiste: se deduce del original y del preset. Si hace falta
  auditarlo, se añadirá a `generations` en otra migración.
- «Original» no se ofrece en la UI por encima de 4096 px: para evitar tiempos excesivos, el tope
  de trabajo es 4096. La API puede omitir `max_input_side` y no reescalar (clientes propios).
- El reescalado añade una codificación PNG por edición; es despreciable frente a la inferencia.
- Tests nuevos: copia de trabajo (tamaño, aspecto, sin ampliar, EXIF), API (`max_input_side`,
  validación y original intacto), cálculo de tamaño y UI.
