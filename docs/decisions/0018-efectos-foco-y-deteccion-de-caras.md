# 0018 — Foco de luz en Efectos y cara principal con Apple Vision

- **Estado:** Aceptado
- **Fecha:** 2026-12-15
- **Fase:** B-29 (continuación de la ADR 0017)

## Contexto

El PSD de la persona usuaria, además del mapa de degradado, tiene una capa oculta «Capa 1»: un
resplandor blanco suave en modo **Superponer** al 67 % (171/255). Medido en la capa: meseta en 171,
unos 500 px de ancho a media altura y desvanecido hacia los 450 px del centro, sobre una foto de
1240 px. La persona usuaria pidió poder **superponer ese foco** y que **por defecto busque el punto
más importante de la foto: la cara del personaje principal**.

Hace falta, por tanto, (1) dibujar el foco y (2) encontrar la cara principal. Para lo segundo no hay
nada en el proyecto (Pillow no detecta caras) y la regla 3 de `AGENTS.md` exige medir antes de
asumir.

> **Actualización 2026-12-16 (B-39):** el foco pasa a ser una **lista de hasta 5 focos**, cada uno con su
> posición, tamaño, fuerza y **forma** (`ratio` = ancho/alto del resplandor, 0,25–4; el área se
> conserva). Se combinan quedándose con el más fuerte en cada punto (no se suman, para no quemar la
> zona donde se solapan). En la API, `foci` sustituye a `focus_x/y/size/strength` en `/effects/render` y a
> `focus` en el efecto de una edición; las filas guardadas con el formato antiguo se siguen leyendo.
> Además `/effects/focus` devuelve todas las caras detectadas para poder elegir otra.

## Alternativas consideradas (detección)

1. **OpenCV** (cascadas Haar o YuNet): dependencia de decenas de MB y las cascadas Haar fallan con
   caras de perfil o giradas, habituales en baloncesto. YuNet necesita además descargar un modelo.
2. **MediaPipe**: pesada y con soporte incierto para Python 3.13.
3. **Apple Vision vía PyObjC (elegida):** la app es local y solo para macOS (Apple M4). Detecta
   caras y la región que atrae la mirada (`VNGenerateAttentionBasedSaliencyImageRequest`) sin
   descargar modelos ni usar red, y ya viene con el sistema. Coste: `pyobjc-framework-Vision` (5
   paquetes: `pyobjc-core`, `Cocoa`, `CoreML`, `Quartz` y `Vision`), instalado solo con
   `sys_platform == 'darwin'`.
4. **Sin detección** (el foco siempre al centro o a mano): descartado, es justo lo pedido.

## Medición (11 fotos: los 6 pares y las 5 de prueba)

- Vision encuentra caras en **9 de 11** fotos; falla en los dos planos generales, con caras de unos
  pocos píxeles. Ahí se usa el centro de la región de atención.
- «La cara más grande» no basta: en el par 4 la mayor era una cara del público, desenfocada.
  **La nitidez** (energía de bordes de la cara, `FIND_EDGES`) separa bien a los jugadores del
  público (66,8 frente a 35,9). Con nitidez, tamaño, cercanía al centro y pertenencia a la región de
  atención, las 11 fotos dan un punto razonable; en el par 3 elige al defensor de primer plano y no
  al que lleva el balón, que la persona usuaria corrige con un clic.

## Decisión

1. **Foco opcional** (apagado por defecto) en `/efectos`: casilla «Foco de luz», tamaño y fuerza,
   **clic sobre la foto para moverlo** (con marcador), y «Volver a la cara principal».
2. **Render:** tras el mapa de degradado se superpone un resplandor blanco en Superponer, como en el
   PSD. Con una fuente blanca, Superponer vale `min(1, 2 × base)` y una máscara radial (256 niveles
   por una tabla; caída `exp(-(r/σ)^2,4)` ajustada a la capa del PSD, σ = 0,236 del lado largo) decide
   dónde se nota. Solo Pillow. Por defecto, tamaño 0,236 y fuerza 0,67, publicados por
   `GET /effects/palettes`.
3. **API:** `POST /effects/focus` (imagen → `{x, y, source, faces}`, con `source` `face`,
   `saliency` o `center`) y `POST /effects/render` acepta `focus_x`, `focus_y`, `focus_size` y
   `focus_strength` (las dos coordenadas juntas o ninguna). El frontend pide el punto al elegir la
   foto, en segundo plano; si falla, el foco se puede colocar a mano.
4. **Elección de la cara principal** (`app/services/effects/focus.py`): la mayor cara **enfocada**,
   cercana al centro y dentro de la región de atención; sin caras, el centro de esa región; sin
   Vision (otra plataforma) o si falla, un punto fijo ligeramente por encima del centro. Vision
   corre en un hilo, sobre una copia reducida (1280 px) y es de mejor esfuerzo: nunca rompe el
   efecto.
5. **Dependencia nueva justificada:** `pyobjc-framework-Vision` solo en macOS; mypy la trata como sin
   tipos y se importa en diferido.

## Consecuencias

- La detección solo existe en macOS; en otra plataforma el foco arranca en un punto fijo y se mueve
  a mano. La app ya solo se soporta en macOS (AGENTS.md).
- La «cara principal» es una heurística: con varias caras nítidas puede elegir otra que la deseada.
  El clic corrige y «Volver a la cara principal» restaura la detección.
- El foco es blanco y circular, como el del PSD; color, forma elíptica o varios focos quedan fuera
  (B-39).
- Tests: foco (centro, caída con la distancia, fuerza 0, bordes, API con y sin foco, validación),
  elección de cara (nitidez, región de atención, sin caras, sin Vision, fallo de Vision) y
  endpoint; frontend: store (detección al elegir foto, envío del foco, no renderiza con el foco
  apagado, resultado tardío ignorado, fallo de la detección) y pantalla.
