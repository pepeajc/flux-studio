# Benchmark — entrenamiento LoRA (txt2img y edición) con FLUX.2 klein **base** 4B en el M4 24 GB (Fase B)

> **Fecha:** 2026-12-06 · Protocolo de [`../README.md`](../README.md).
> Pregunta: ¿puede el M4 24 GB entrenar edición localmente? mflux la documenta para
> máquinas de 32–36 GB. Configs y logs en `models/benchmarks/lora-b/` (fuera de Git).

## Equipo y software

| Campo | Valor |
|---|---|
| Chip / RAM | Apple M4, 24 GB unificada |
| macOS | 27.2.1 |
| Python / mflux / MLX | 3.13 (`backend/.venv`, grupo `ml`) / 0.24.0 / 0.32.5 |
| Pesos | `models/FLUX.2-klein-base-4B` (Apache 2.0, sin gating, revisión `a3b4f48`, 22 GB en disco) |
| Backend | Parado durante la prueba |

## Método

- Los mismos 12 pasos (2 épocas × 6, batch 1), LoRA rank 16 en atención de los 5 bloques dobles
  y los 20 simples, que en la Fase A; dataset sintético 512².
- `train_d.json`: txt2img sobre el **base** (steps 50, guidance 1.0).
- `train_e.json`: **modo edición** (auto-detectado por el layout `_in.txt` + `_in.png` +
  `_out.png`; dataset sintético `models/benchmarks/lora-b/edit-dataset`).
- Config común: q8 + `gradient_checkpointing` + `low_ram` + `cache_limit_gb 2` — la más
  ahorrativa documentada. Huella máxima con `/usr/bin/time -l` (KiB → GB decimal ×1024/1e9).

## Resultados (12 pasos)

| Prueba | Huella máxima | RSS máx. | s/paso | Loop | Pared |
|---|---|---|---|---|---|
| D — txt2img base-4B | **11,64 GB** (11.387.456 KiB) | 2,30 GB | 16,6 | 3:19 | 3:36 |
| E — **edición** base-4B | **11,60 GB** (11.354.664 KiB) | 1,70 GB | **30,5** | 6:06 | 6:26 |

- **Sin swaps en ambas.** El entrenamiento de edición **cabe en 24 GB** con ~11,6 GB de pico,
  muy por debajo del rango de 32–36 GB que documenta mflux (probablemente medido a mayor
  resolución o sin la config ahorrativa completa: aquí todo es a 512² con q8 + gc + low_ram +
  caché 2 — no verificado a 1024² `[no verificado]`).
- La edición cuesta **~2× el tiempo** del txt2img (30,5 frente a 16,6 s/paso): la imagen de
  referencia entra como tokens adicionales, igual que en inferencia (benchmark del 2026-12-04).

## Bucle completo de edición verificado (entrenar → cargar → editar)

`mflux-generate-flux2-edit` con el base-4B local + el adapter entrenado
(`edit_adapter.safetensors`, scale 1.0, baked): carga y aplica sin errores; edición 512²
× 50 pasos = 5:12 de denoising (6,26 s/paso), huella 11,35 GB, sin swaps. Resultado:
`models/benchmarks/lora-b/edit_lora.png` (dataset sintético: la calidad no es significativa;
solo verifica que el adaptador de edición es aplicable en inferencia).

## Conclusión

**Viable sin límites a 512²**: txt2img y edición sobre base-4B caben en 24 GB con ~11,6 GB de
pico y sin swap. Un LoRA de edición real (receta típica de unos cientos de pasos) tardaría en
torno a **2–4 h** a 30,5 s/paso; el txt2img, la mitad. Junto con la Fase A (destilado, txt2img),
el LoRA Studio puede prometer **entrenamiento local completo sobre el motor FAST** (txt2img y
edición) a 512², con el destilado ya instalado y el base-4B descargado.

## Limitaciones

- Dataset sintético: las cifras valen para memoria/tiempo, no para convergencia ni calidad.
- Resolución 512²; 1024² de entrenamiento sin medir (el pico crece con los tokens; el gc es
  el mitigador documentado).
- Una ejecución por config (±10 % orientativo).
