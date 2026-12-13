# B-24 — ¿Sirve un adaptador entrenado sobre Klein Base en FAST (destilado)?

**Fecha:** 2026-12-12 · **Equipo:** M4 24 GB · **Veredicto:** transferencia **parcial y poco fiable**; la regla de ADR 0011 se mantiene.

## Método

1. **Material con un efecto inequívoco.** 27 fotos de baloncesto de la persona usuaria (menos `jugada-1/2`, reservadas para pruebas; se descartó una de 299×168) convertidas a acuarela con QUALITY (`scripts/b24_style.py`, seed 42, 16 pasos, ~8 min por imagen; la primera, 123 s). Estilo consistente en las 27.
2. **Adaptador.** LoRA txt2img sobre Klein Base (`a3b4f48`), 512², rank 16, 27 imágenes × 10 épocas = 270 pasos, misma descripción en todas («A watercolor illustration of a basketball game: …»), desde la app (`scripts/b24_build_lora.py`). Completado sin incidencias.
3. **Prueba sobre FAST** (`scripts/b24_transfer.sh`): CLI de mflux sobre el destilado (q4, TE pequeño, 4 pasos, 768×432, seed 42), sin adaptador y con el adaptador a 1,0 y 1,5. mflux confirma «All LoRA weights applied successfully».
4. **Control** (`scripts/b24_control.sh`): el mismo adaptador sobre su propio base (50 pasos).

Resultados en `models/benchmarks/b24/transfer/` (ignorado por Git).

## Resultados (un prompt de baloncesto + uno de zorro, seed 42)

| Caso | FAST sin LoRA | FAST + LoRA (1,0 y 1,5) | Klein Base + LoRA (control) |
|---|---|---|---|
| Prompt sin «watercolor» (partido, zorro) | foto | **foto**; solo cambian detalles (jugadores, composición) | foto |
| Prompt con «watercolor» | acuarela con figuras ingenuas sobre papel blanco | acuarela con figuras **más detalladas y realistas**, fondo en manchas abstractas | acuarela que pinta todo el estadio y el público, como el dataset; figuras peores |

## Lectura

- **El adaptador aprendió un estilo condicionado por la palabra «watercolor»**: ni en su propio base cambia una foto a acuarela sin ella. Una descripción idéntica en todo el dataset deja el estilo atado al texto.
- **Sobre FAST se aplica y deja huella**, pero no reproduce lo que hace en su base: aporta el detalle de las figuras y no el fondo pintado del dataset. Es un efecto distinto, no el aprendido.
- Con 4 pasos de destilación y pesos distintos, no hay garantía de que un adaptador cualquiera transfiera igual. Dos prompts, una seed y un estilo no bastan para afirmar lo contrario; tampoco para descartarlo del todo.

## Decisión

No se relaja ADR 0011: cada adaptador sigue aplicándose solo sobre su base exacta. Si más adelante se necesita velocidad con un adaptador, la vía fiable es entrenar sobre el destilado (txt2img), que la regla ya admite.

## Limitaciones

Una seed, dos prompts, un solo adaptador y estilo, valoración visual sin métrica. Adaptador de edición sobre FAST: no probado (el destilado no admite entrenar edición).
