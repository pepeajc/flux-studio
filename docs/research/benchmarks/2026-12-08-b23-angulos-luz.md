# B-23 — Línea base sin LoRA: cambio de ángulo y de luz (FAST vs QUALITY)

**Fecha:** 2026-12-08 · **Equipo:** M4 24 GB, enchufado · **Vía:** API real (`make start`)
**Script:** `scripts/b23_angles.py` (`--suite angle` y `--suite light`) · seed 42
**Resultados:** `models/benchmarks/b23/{baseline,light}/` (ignorado por Git: incluye las fotos de prueba)

## Objetivo

La persona usuaria quiere, a partir de una foto de una jugada de baloncesto, obtener versiones
**de la misma jugada** (mismos jugadores y posturas, nítida) desde cámaras a unos **±30°** y con
una **luz elegible** (empezando por neón naranja y azul). Antes de entrenar un LoRA medimos lo
que ya hacen los motores sin adaptador.

## Fixtures

Dos fotos de prensa de partidos NBA, 1024×576 JPEG, aportadas por la persona usuaria **solo para
pruebas locales** (no se versionan ni se distribuyen sus derivados):

| Fixture | Escena | SHA-256 |
|---|---|---|
| `jugada-1.jpg` | Bandeja con 4–5 jugadores, cámara a media altura | `c278fb50…a150b823` |
| `jugada-2.jpg` | Mate colgado del aro, 5 jugadores, cámara alta frontal | `bd7a8b5a…9098e213` |

## Protocolo

- **Ángulo** (32 ediciones): 4 movimientos (órbita izquierda, órbita derecha, más alta, más
  baja) × 2 redacciones (`deg`: «30 degrees»; `desc`: descriptiva) × 2 fixtures × 2 motores.
  La instrucción pide conservar jugadores, posturas, balón y **luz**.
- **Luz** (16 ediciones): 4 luces (`neon` naranja/azul, `spot` focos en pabellón oscuro,
  `sunset`, `cold`) × 2 fixtures × 2 motores. La instrucción pide conservar la cámara y todo lo
  demás. Prompts exactos en el script.
- FAST: 4 pasos; QUALITY: 16 pasos. Resolución de salida = la de entrada (0,59 MP).

## Tiempos `[medido]`

| Motor | Mediana por edición (1024×576) | n |
|---|---|---|
| FAST (`flux2-klein-4b`) | **54 s** | 21 |
| QUALITY (`flux3-image-klein`) | **4 min 17 s** | 23 |

Se excluyen 3 ediciones (`jugada-2-high-desc-fast`, `jugada-2-low-deg-fast`,
`jugada-1-right-desc-quality`) cuyo tiempo de servidor (2 min 29 s – 49 min) incluye **reposo
del Mac**: el reloj monotónico del script (que se para en reposo) midió 54 s y 4 min 13 s.
`pmset -g log` confirma «Idle Sleep» con AC entre trabajos: era el fallo **B-25** (cerrado).

## Resultados — ángulo

| | FAST | QUALITY |
|---|---|---|
| Conserva la jugada (acción, nº de jugadores, posturas, balón) | ❌ La sustituye por un 1 contra 1 genérico con el balón en el suelo, en las 16 | ✅ Casi idéntica en las 16 |
| Conserva la luz | ❌ Oscurece el pabellón | ✅ (aclara algo el azul de la cancha en `jugada-2`) |
| Identidades | Parcial: equipación del jugador principal; el resto cambia (un Spur pasa a vestir de Mavericks) | ✅ Equipaciones y dorsales; las caras varían ligeramente |
| Cambio de cámara | ✅ Real en alta (`high-desc`: cenital) y baja; ❌ no distingue izquierda de derecha | ⚠️ 0–10° como mucho (algo de giro en `left/right-deg` de `jugada-1`); en `jugada-2` prácticamente nada |
| Artefactos | Balones duplicados, zapatillas sueltas, jugador tumbado | Ninguno visible |
| `deg` frente a `desc` | `desc` algo mejor en alta/baja | Sin diferencia clara |

**Conclusión:** ningún motor hace «la misma jugada desde ±30°». FAST mueve la cámara pero
reinventa la escena; QUALITY conserva la escena pero no mueve la cámara (coherente con B-14).
Es un hueco que justifica un LoRA de **edición**. Restricción: QUALITY (FLUX 3) **no es
entrenable** en local; el LoRA tendría que ser sobre **Klein Base**, cuyo comportamiento sin
adaptador en esta tarea está **sin medir** (siguiente paso).

## Resultados — luz

| Luz | FAST | QUALITY |
|---|---|---|
| `neon` naranja/azul | ✅ Efecto fuerte y bonito; `jugada-2` perfecta, `jugada-1` duplica un jugador | ✅ Más sutil (bordes naranja/azul, reflejos), conserva todo |
| `spot` | ❌ Reinventa la escena (jugadores de pie en un escenario negro) | ✅ Oscurece la grada con haces de luz, conserva todo |
| `sunset` | ✅ Conserva la composición; añade un balón en `jugada-2` | ✅ Viraje cálido con destello lateral |
| `cold` | ✅ en `jugada-1`; ⚠️ añade un jugador en `jugada-2` | ✅ Viraje frío, conserva todo |

**Conclusión:** la luz **no necesita LoRA**. FAST da el efecto más dramático con errores
puntuales; QUALITY es más fiel y sutil. Candidato a «luces predefinidas» en el editor (idea,
sin comprometer). La redacción de `spot` («spotlights») hace que FAST cambie de escena.

## Limitaciones

- 2 fixtures y una seed: indicativo, no estadístico.
- Evaluación visual (hojas de contactos), sin métrica de identidad ni de ángulo.
- Fotos de terceros: válidas solo como fixtures locales.

## Anexo (2026-12-09) — Qwen-Image-Edit-2511 + LoRA de ángulos de la comunidad

Sin fuentes multicámara para entrenar (la persona usuaria no tiene vídeo ni ráfagas), se probó
un LoRA de ángulos ya publicado, fuera de la app, con `scripts/b23_qwen_angles.py` (mflux 0.24 CLI,
un proceso por edición; resultados en `models/benchmarks/b23/qwen/`).

**Pesos** (verificados contra la API de HF el 2026-12-08, todos Apache 2.0, sin gating):

| Pieza | Repositorio @ revisión | Tamaño |
|---|---|---|
| Modelo base | `Qwen/Qwen-Image-Edit-2511` @ `6f3ccc0` (la que fija mflux) | 57,7 GB (transformer bf16 40,9 GB) |
| LoRA de ángulos | `fal/Qwen-Image-Edit-2511-Multiple-Angles-LoRA` @ `e306622` | 0,33 GB, rank 16 |
| Acelerador | `lightx2v/Qwen-Image-Edit-2511-Lightning` @ `107d238` (8 pasos, bf16) | 0,85 GB |

**Dos incompatibilidades de mflux 0.24 con el LoRA de fal** `[medido]`:

1. Claves `transformer.…lora_A/B` (PEFT de diffusers) no reconocidas → copia con el prefijo
   renombrado a `diffusion_model.` (`mflux-keys.safetensors`, pesos idénticos verificados).
2. El mapeo de mflux no cubre las capas de modulación (`img_mod.1`/`txt_mod.1` →
   `img_mod_linear`/`txt_mod_linear`): se aplicaban 1440 de 1680 claves y **la cámara no se movía**.
   El script añade esos dos destinos en su proceso → 1680/1680 y la cámara gira.

**Receta:** q4, `--low-ram`, caché MLX 2 GB, 8 pasos, guidance 1,0, Lightning 1,0 + ángulos 0,9,
seed 42. Prompts del LoRA (`<sks> [azimut] [elevación] [distancia]`): azimut ±45° (no hay 30°),
elevación −30°/+30°, `medium shot`.

**Tiempos y memoria** `[medido]`, 1024×576, Photoshop cerrado, backend parado:
**~13 min por edición** (77 s de carga + 8 pasos a ~73 s; mflux calcula siempre la pasada
negativa del CFG). **Pico MLX 29,6 GB en un equipo de 24 GB**: swap de hasta ~16 GB, sobre todo
al cargar. `--low-ram` libera el text encoder tras la primera edición: el modelo no se reutiliza.

**Resultados** (evaluación visual):

| Ángulo | `jugada-1` (bandeja) | `jugada-2` (mate) |
|---|---|---|
| 30° más baja | ✅✅ Contrapicado real, jugada casi idéntica | ✅✅ Contrapicado real, mate y 4 jugadores conservados |
| 30° más alta | ✅✅ Picado real, jugada casi idéntica | ❌ Casi sin cambio (la foto ya es alta) |
| 45° derecha | ✅ Vista lateral; cambian dorsales y algo las posturas de los defensores | ✅ Vista lateral; mate conservado, cambia un defensor |
| 45° izquierda | ⚠️ Gira, pero aleja mucho el plano e inventa un jugador en primer plano | ❌ Casi sin cambio |

**Conclusión:** 6 de 8 mueven la cámara **conservando la jugada** (0 de 32 con FAST y QUALITY).
Defectos: tiende a alejar el plano pese a `medium shot`, a veces cambia dorsales o añade un
jugador. Distingue izquierda y derecha. Coste alto en este equipo (29,6 GB, 13 min). Opciones:
integrarlo como motor (ADR; memoria por encima de la RAM física) o usarlo para **generar pares
sintéticos** con los que entrenar un LoRA propio sobre Klein Base (más ligero en el día a día).

## Anexo 2 (2026-12-09) — Klein Base sin LoRA, pedido de 45° a la izquierda

Medición del motor que se podría entrenar (`FLUX.2-klein-base-4B`, q4, text encoder completo,
50 pasos, fidelidad 4,0, seed 42, 512×288, sin adaptador). Pico MLX 9,20 GB. Comando y salidas en
`models/benchmarks/b23/klein-base/`.

| Foto | Jugada | Cámara | Lectura |
|---|---|---|---|
| `jugada-1` (bandeja) | ❌ Cambia jugadores y posturas: aparece otro #3 con balón | Sin giro claro | Solo conserva el pabellón y los colores |
| `jugada-2` (mate) | ✅ Mismos jugadores, posturas y mate | Reencuadre leve, no un giro de 45° | Conserva la escena |

Conclusión: **resultado mixto con 2 muestras**; no se puede concluir que Klein Base sirva como base
para conservar la jugada. El entrenamiento tendría que enseñarle el giro sin perder la escena, y
no sabemos si lo consigue. Antes de entrenar, la prueba decisiva es un LoRA pequeño con los pares
de Qwen y una evaluación con fotos que no estén en el entrenamiento.

## Anexo 3 (2026-12-10) — LoRA propio sobre Klein Base (11 pares de Qwen)

Dataset «Ángulo +45° izquierda (Qwen, B-23)» con 11 pares (`scripts/b23_build_lora.py`): fotos de
`fixtures/train/` (≥1.024 px) y su versión a 45° izquierda generada con Qwen + LoRA de ángulos.
Descartados 9 de 20 (sin giro visible o con la jugada cambiada). Entrenamiento: Klein Base q8 + gc,
rango 16, lr 1e-4, 512 px, 27 épocas = 297 pasos, semilla 4137632789.

- Lo medimos en tres tandas: la app paró cada una en un checkpoint (cancelar guarda el checkpoint)
  y se reanudó desde él. El primer run se canceló en el paso 37 por error (lo vi parado en el paso 1
  y no era así: el contador de la API iba con retraso).
- Paradas por presión de swap (9–11 GB de 12): en los pasos 162, 196, 222 y 257. Reanudado con la
  swap baja. Terminó en el paso 297; adaptador `3a29c5eaa7644916bbc21a6dd1fb8aac` (66,9 MB).
- Prueba sobre las dos fotos **no usadas en el entrenamiento** (`jugada-1`, `jugada-2`), 45° izquierda,
  50 pasos, fidelidad 4,0, seed 42, 512×288, editor con el adaptador a intensidad 1,0
  (`benchmarks/b23/lora-angle/`):
  - `jugada-1` (bandeja): ❌ se pierde la escena: otros jugadores y posturas; cambia el ángulo.
  - `jugada-2` (mate): ⚠️ se conserva la jugada y el mate; el giro es modesto, no de 45°.

**Conclusión:** con 11 pares de un solo ángulo, Klein Base aprende a cambiar el encuadre pero no a
conservar la escena de forma fiable. Mismo patrón que la medición sin LoRA (Anexo 2). No se
recomienda ampliar el entrenamiento sin más pares buenos: el coste (~3,5 h y swap al límite) no
compensa. Siguiente paso propuesto: Qwen-Image-Edit-2511 + LoRA de ángulos como motor (ADR 0013,
propuesto).

## Anexo 4 (2026-12-23) — Receta más rápida y ángulos intermedios (B-42)

`scripts/b42_angle_steps.py`, foto `jugada-1` (1024×576), seed 42, receta del anexo 1, M4 24 GB con
la app abierta sin trabajos. Resultados en `models/benchmarks/b42/`.

**Predicción negativa sin uso.** mflux calcula dos predicciones por paso (`neg + g · (pos − neg)`,
reescalada a la norma de `pos`); con fidelidad 1,0 el resultado es `pos`. Sin evaluar la segunda:

| 45° izquierda | Tiempo (carga incluida) | Diferencia media de píxel |
|---|---|---|
| Anexo 1 (dos predicciones) | 777,7 s | — |
| Una predicción | **506,8 s (−35 %)** | 0,397 sobre 255 |

Pico MLX: 30,2 GB. Una sola foto; el ahorro con fotos de 0,8–1 MP está sin medir.

**Grados escritos en la instrucción** (`front-left 30 degree view`, `front-left 15 degree view`; el
LoRA solo se entrenó con azimuts cada 45°): «30» gira menos que 45° y conserva mejor la jugada, pero
«15» gira **más** que «30» y aleja el plano. El número no controla el giro: descartado para 15°.

**Mezcla de las dos poses vecinas** (ruido predicho para `front view` y `front-left quarter view`,
con peso 1/3 y 2/3; dos predicciones por paso, 811–826 s): con 1/3 la cámara **no gira** (casi la
foto original); con 2/3 gira casi como a 45° y aparecen una cara deformada y manos duplicadas. El
giro salta de una pose a otra en vez de ser gradual. Descartado.

**Conclusión:** con este LoRA no hay pasos de 15° fiables (una foto, una seed). Lo ampliable son sus
poses entrenadas: azimut cada 45°, elevación −30/0/30/60° y tres distancias.

**Más poses entrenadas** (receta rápida, 491–507 s cada una):

| Pose | Resultado |
|---|---|
| 60° desde arriba (`high60`) | ✅ Picado claro; jugada y posturas conservadas |
| 45° izquierda + desde abajo (`left45low30`) | ✅ Contrapicado; jugada conservada, cambia el dorsal |
| 45° derecha + desde abajo (`right45low30`) | ⚠️ Buena vista de la bandeja; inventa figuras al fondo y dorsales |
| 45° izquierda + desde arriba (`left45high30`) | ⚠️ Gira bien; el balón cambia de sitio |
| 45° derecha + desde arriba | ❌ El defensor tapa al jugador con balón y las piernas se confunden |

Añadidas las cuatro primeras. Una sola foto: con otras jugadas puede cambiar.
