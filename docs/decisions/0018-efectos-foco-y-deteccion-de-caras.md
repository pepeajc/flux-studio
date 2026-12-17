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

## Actualización (B-39, 2026-12-17): foco de color

Cada foco tiene un `color` (`#RRGGBB`, blanco por defecto, así que lo anterior no cambia). La
mezcla sigue siendo Superponer pero con ese color como capa de origen: en las sombras
`2 · base · color` y en las luces `1 − 2 · (1 − base) · (1 − color)`; con blanco sale exactamente
`min(255, 2 · base)` de antes (hay un test nivel a nivel). Varios focos del **mismo** color se
combinan como hasta ahora (gana el más fuerte); con colores **distintos**, cada foco se mezcla
sobre lo anterior, en el orden de la lista. Se guarda dentro del efecto de la edición sin
migración (las filas antiguas se leen como blancas). En `/efectos` hay un selector «Color del
foco» con «Blanco»; el foco automático del editor sigue siendo blanco y, al «Repetir», no
recupera el color de un foco guardado con otro. Dos efectos del PSD siguen sin medirse: no hay
focos de color en los pares de la persona usuaria, así que no hay valores por defecto que
verificar: el color es una opción de creación, no una réplica.

## Actualización (B-39, 2026-12-17): proteger al jugador principal

Cierra la «máscara de zona» de B-39 con el enfoque elegido por la persona usuaria: en vez de
pintar una zona, el efecto de color **no se aplica sobre el jugador principal**. Apple Vision
(`VNGenerateForegroundInstanceMaskRequest`, macOS 14+) separa a las personas del fondo en el
equipo, sin modelo propio ni red; de todos los sujetos que encuentra, es el principal el que tiene
la cara principal de `detect_focus` (si ese punto cae en el fondo, el mayor). La máscara blanda de
Vision se reescala a la foto y se usa para devolverle sus colores originales:
`protect_subject` (0–1) es cuánto los conserva (0 = el efecto cubre todo, que es lo de antes).

- **Los focos van encima de la protección**: el jugador protegido sigue iluminado por el foco de
  luz, que es lo que suele querer quien protege al jugador.
- **Si no se detecta a nadie o no hay Vision, no hay máscara** y el efecto cubre toda la foto, sin
  error (en `/efectos` se nota a simple vista).
- Con contacto entre jugadores Vision los junta en un solo sujeto: se protegen los dos. Un jugador
  de fondo sin separar (p. ej. el segundo del par 2) no entra.
- **Coste:** unos 0,1–0,6 s la primera vez por foto y 0,05 s después, porque la máscara se guarda
  en una caché en memoria de las 8 últimas fotos (mover un deslizador renderiza la misma foto una
  y otra vez). No se guarda nada en disco.
- **API:** campo `protect_subject` (0–1, 0 por defecto) en `POST /effects/render`, en
  `/effects/render-batch` y dentro del efecto de una edición (`GenerationEffect`; las filas
  antiguas se leen como 0, sin migración). En `/efectos` es un deslizador «Proteger al jugador»
  (también vale para el lote); en el editor, la casilla «Proteger al jugador principal» (todo o
  nada).
- **Dependencias:** ninguna nueva en `pyproject.toml`; `Quartz` (leer el búfer de píxeles) y
  `Foundation` ya llegan con `pyobjc-framework-vision`. Se añaden a la lista de módulos sin stubs de
  mypy. Rechazado: dibujar la zona a mano (más interfaz y no sirve en el lote ni en el editor) y
  una zona geométrica (no sigue al jugador).
- Tests: la mezcla con una máscara simulada (todo, la mitad, sin sujeto, sin protección sin
  llamar a Vision, el foco ilumina al protegido), API, lote, persistencia con la edición y caché.
  La segmentación real depende de macOS y solo se probó a mano con las fotos de los pares.
