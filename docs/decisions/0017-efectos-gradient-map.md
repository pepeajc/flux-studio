# 0017 — Efectos de color: mapa de degradado con Pillow en vez de un LoRA

- **Estado:** Aceptado
- **Fecha:** 2026-12-15
- **Fase:** B-29 (Fase 7, propuesta; confirmada por la persona usuaria para esta tarea)

## Contexto

B-29 planteaba un LoRA de edición para un retoque «de luz suave» propio de fotos de baloncesto: medir
una línea base con prompts, y si FAST o QUALITY no se acercaban, entrenar sobre Klein Base con 40–60
pares (~3–4 h por LoRA, un LoRA por tipo de efecto).

La persona usuaria aportó 6 pares «original → retocada» y su archivo de Photoshop (`efectos.psd`).
Al inspeccionarlos:

- El retoque **no es luz suave**: es un duotono de **mapa de degradado** con una paleta distinta por
  foto (ámbar, índigo, magenta, violeta y oro, naranja y azul, azul y oro).
- El PSD contiene un *Mapa de degradado* de 3 paradas al 66 % de opacidad (168/255) y un *Filtro de
  fotografía* que apenas aporta.
- Reproducir ese mapa con Pillow da un error medio de 6–10 niveles sobre 255 frente a las retocadas
  (la foto sin tocar está a 26–62), y a simple vista es casi idéntico. Una excepción, el par 2
  (15,8), tiene algo más que un degradado.
- El color **no se deduce de la foto**: lo elige la persona. Un LoRA tendría que aprender una paleta
  fija por entrenamiento.

## Alternativas consideradas

1. **LoRA de edición (plan original de B-29).** Horas de entrenamiento y GPU por paleta, resultado
   aproximado y lento (minutos por imagen), y no permite cambiar el color después. Descartado.
2. **Prompts con FAST o QUALITY.** Lo mismo en lenguaje: no controla la paleta exacta y no es
   determinista. Descartado.
3. **Mapa de degradado con Pillow (elegida).** Determinista, instantáneo, sin ML, y la paleta es
   elegible. Es el mismo ajuste que ya hace la persona en Photoshop.
4. **Plantilla de Photoshop automatizada fuera de la app.** Obliga a salir de la app. Descartado.

## Decisión

1. **Pantalla «Efectos»** (`/efectos`, en el riel): subir una foto, elegir una paleta o tres
   colores propios (sombras, medios y luces) y una intensidad, ver el resultado frente al original y
   descargar el PNG al tamaño original.
2. **Servicio `app/services/effects/gradient_map.py`** (Pillow, sin dependencias nuevas): la
   brillantez de la foto (`L`, pesos Rec. 601 como Photoshop) indexa tres tablas de 256 entradas
   (R, G, B) construidas por interpolación lineal entre las paradas, y el degradado se mezcla con la
   foto original según la intensidad (`Image.blend`). Respeta la orientación EXIF.
3. **Seis paletas predefinidas.** `ambar` sale de las paradas exactas del PSD (66 %); las otras
   cinco se **ajustaron por mínimos cuadrados** contra los pares de la persona usuaria y son
   aproximaciones, no copias. Cada una lleva su intensidad habitual (0,5–0,8) y se puede cambiar.
4. **API:** `GET /effects/palettes` (paletas, punto medio de las personalizadas e intensidad por
   defecto) y `POST /effects/render` (multipart: `image`, `palette` o `shadows`/`midtones`/
   `highlights`, `intensity` 0–1) que devuelve el PNG. **Sin persistencia**, como los pronósticos:
   no se escribe en SQLite, `assets/` ni el Historial. Validación de la imagen con `inspect_image` y
   los mismos límites de subida que el editor.
5. **B-29 se cierra sin LoRA.** `scripts/b29_soft_light.py` (la línea base con IA) no se ha
   ejecutado y ya no hace falta; el LoRA solo volvería a tener sentido para un efecto que dependa de
   la escena y no de un mapa de color.

## Consecuencias

- Respuesta en décimas de segundo y resultado reproducible, en cualquier equipo donde arranque el
  backend; sin memoria de GPU ni pesos.
- La calidad frente a sus retoques es «casi idéntica» en 5 de 6 pares; el par 2 queda más lejos y
  puede necesitar curvas u otra opacidad (B-39; ver la actualización del final: es un foco, no la paleta).
- No hay galería ni lote: una foto cada vez, como Pronósticos.
- El efecto no usa máscaras ni distingue jugadores de fondo; si algún día hace falta, es trabajo
  nuevo (composición o un modelo de segmentación).
- Tests: backend (paletas, extremos del degradado, intensidad 0, determinismo, tamaño, colores
  propios y entradas inválidas) y frontend (store con debounce y último resultado, pantalla).

## Actualización (B-39, 2026-12-17): el par 2 no es un problema de paleta

Medido con `scripts/b39_pair2_focus.py` (fotos a 310 px de ancho, error medio sobre 255):

- Para cada par se ajustó el **mejor degradado posible** (una tabla libre de 256 entradas por
  opacidad de mezcla). Las paletas actuales están a 0,1–0,7 de ese mínimo en los seis pares (par 2:
  15,72 frente a 15,58). Cambiar paradas, curvas u opacidad no puede bajar de ahí: **la paleta
  del par 2 ya es la mejor posible**, y por eso no se toca.
- Lo que falta es un **foco**: la retocada tiene una neblina clara alrededor del jugador. Con un
  foco blanco en (0,44; 0,24), tamaño 0,14 y fuerza 0,67 el error baja de 15,7 a **10,4**. Es más
  pequeño que el foco del PSD (0,236) y está algo a la izquierda de la cara detectada (0,50; 0,30).
- En los otros cinco pares el foco por defecto **empeora** el resultado (de 6–10 a 16–22): sus
  retocadas no llevan ese resplandor, o es mucho más pequeño. El valor por defecto (0,236; 0,67)
  se queda como está, apagado por defecto.
- Queda sin explicar un error de ~10 en ese par (retoque manual local); no hay un parámetro
  global que lo capture.
