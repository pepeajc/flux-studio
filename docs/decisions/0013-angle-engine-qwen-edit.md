# 0013 — Motor de cambio de ángulo: Qwen-Image-Edit-2511 con LoRA de la comunidad

- **Estado:** Aceptado (2026-12-10, por la persona usuaria). Parte 1 (motor en el backend) y
  parte 2 (API, historial y editor, B-26) hechas el mismo día. La instrucción de texto no se envía: la
  persona usuaria eligió ángulos predefinidos y la luz en una segunda edición con FAST o QUALITY
- **Fecha:** 2026-12-10
- **Fase:** B-23 (fuera de fase: la fase activa es ninguna)

## Contexto

La persona usuaria quiere desde una foto de una jugada de baloncesto obtener la misma jugada
desde cámaras a ±30° con los mismos jugadores. Medido en B-23 (`docs/research/benchmarks/2026-12-08-b23-angulos-luz.md`):

- FAST y QUALITY (Klein) mueven la cámara pero reinventan la jugada, o la conservan sin mover la
  cámara: 0 de 32 ediciones válidas.
- LoRA propio sobre Klein Base con 11 pares: conserva la jugada en 1 de 2 pruebas y el giro es modesto.
- Qwen-Image-Edit-2511 + LoRA de ángulos de la comunidad (fal, Apache 2.0 el modelo): 6 de 8
  ediciones mueven la cámara y conservan la jugada. Coste: ~13 min por imagen con carga incluida y
  pico de 29,6 GB de memoria en un Mac de 24 GB (con swap).

## Decisión propuesta

Añadir un motor de ángulo `qwen-edit-2511` a la cadena de proveedores, con las siguientes reglas:

1. **Solo para cambio de ángulo**, elegido explícitamente por la persona usuaria; nunca por Auto.
2. **Receta medida:** q4, `--low-ram`, 8 pasos Lightning (guidance 1,0), LoRA de ángulos a 0,9,
   ángulos `left45`, `right45`, `low30`, `high30` con distancia `medium shot`, seed 42.
3. **Parches de mflux 0.24** que hoy viven en `scripts/b23_qwen_angles.py` (prefijo `diffusion_model.`
   y mapeo de `img_mod`/`txt_mod`): deben migrar al provider, con test.
4. **Memoria:** supera la RAM física de un M4 24 GB; el provider debe comprobar memoria libre y
   avisar antes de cargar, y descargar el modelo al terminar (como `ResidentSlot`).
5. **Licencias:** Qwen-Image-Edit-2511 Apache 2.0 (verificado en su model card, revisión 6f3ccc0);
   el LoRA de fal y el Lightning hay que volver a verificar antes de integrarlos.

## Alternativas descartadas

- **Seguir con LoRA propio sobre Klein Base:** 11 pares no bastan; ampliar supone más horas de
  máquina y swap al límite sin garantía (Anexo 3).
- **Solo prompts con FAST/QUALITY:** ya medido, no cambian el ángulo sin reinventar la jugada.

## Consecuencias

- Un motor nuevo con ~57 GB de pesos en `models/` y una dependencia de mflux con parches locales.
- El uso diario de ángulos pasa a ser lento (≈13 min); conviene dejarlo como opción avanzada.
  **2026-12-23 (B-42):** ≈8,5 min en la misma edición al no calcular la predicción negativa, que con
  fidelidad 1,0 no aporta nada (anexo 4 del informe de B-23). Es otro parche local sobre mflux.
