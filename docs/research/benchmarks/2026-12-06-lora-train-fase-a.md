# Benchmark — entrenamiento LoRA txt2img con FLUX.2 klein 4B en el M4 24 GB (Fase A)

> **Fecha:** 2026-12-06 · Protocolo de [`../README.md`](../README.md).
> Objetivo: decidir si el entrenamiento LoRA local es viable en 24 GB **antes** de diseñar
> TrainingRun y antes de descargar los pesos base (23,74 GB). Configs y logs en
> `models/benchmarks/lora-a/` (fuera de Git).

## Equipo y software

| Campo | Valor |
|---|---|
| Chip / RAM | Apple M4, 24 GB unificada |
| macOS | 27.2.1 |
| Python / mflux / MLX | 3.13 (`backend/.venv`, grupo `ml`) / 0.24.0 / 0.32.5 |
| Pesos | `models/FLUX.2-klein-4B` (destilado, local; el que usa el motor FAST) |
| Backend | **Parado durante la prueba** (competencia de memoria documentada) |
| Memoria libre al empezar | ~8 GB atribuibles al sistema (resto caché, recuperable) |

## Método

- `mflux-train` con dataset sintético de 6 PNG de 512² + captions (`models/benchmarks/lora-a/dataset`),
  12 pasos (2 épocas × 6 imágenes, batch 1), LoRA rank 16 en `attn.to_q/k/v/out` de los 5 bloques
  dobles y `attn.to_qkv_mlp_proj/to_out` de los 20 simples. Sin monitoring (no hay pérdida en el log:
  esto mide memoria/tiempo, no convergencia).
- Huella máxima con `/usr/bin/time -l` («peak memory footprint», incluye la memoria *wired* de la
  GPU; valor en KiB, convertido a GB decimal ×1024/1e9). `swaps: 0` en las tres ejecuciones.
- Configs: `train_a.json` (q8 + gc + low_ram + caché 2), `train_b.json` (q8 sin gc),
  `train_c.json` (bf16 + gc). Las tres a 512², seed 42, AdamW 1e-4, caché MLX 2 GB.

## Resultados (12 pasos)

| Config | Huella máxima | RSS máx. | s/paso | Loop | Pared |
|---|---|---|---|---|---|
| A — q8 + gc + low_ram + caché 2 | **11,59 GB** (11.321.896 KiB) | 2,17 GB | 17,5 | 3:29 | 3:47 |
| B — q8, sin gc | **11,63 GB** (11.354.688 KiB) | 1,82 GB | 14,6 | 2:55 | 3:13 |
| C — bf16 + gc | **11,58 GB** (11.338.304 KiB) | 7,78 GB | 16,5 | 3:17 | 3:34 |

Observaciones:

- **Cabe de sobra en 24 GB**: pico ~11,6 GB (menos de la mitad de la máquina), sin swap.
- El pico es **casi idéntico en las tres configs** → a 512² no lo fija el checkpointing de
  gradientes ni la cuantización, sino otra fase (probablemente carga/codificación). El gc
  ahorra pico en pasos grandes (documentado por mflux para edición/1024²), pero a 512² solo
  cuesta tiempo (+20 % en A frente a B).
- **Sin gc es el más rápido** (14,6 s/paso). La cuantización no acelera (coherente con el
  benchmark de inferencia del 2026-12-04).

## Bucle completo verificado (entrenar → cargar → generar)

`mflux-generate-flux2` con el modelo destilado local + `--lora-paths` del adapter
(`0000012_adapter.safetensors`, 67 MB, scale 1.0, *baked*): carga y aplica sin errores;
512² × 4 pasos = 15 s de denoising (3,75 s/paso), huella 11,40 GB (11.402.240 KiB).
Resultado: `models/benchmarks/lora-a/lora_loaded.png` (dataset sintético: la calidad no
es significativa; solo verifica que el adaptador entrenado es aplicable al modelo).

## Conclusión

**Viable sin límites** para txt2img a 512² sobre el modelo destilado ya instalado: pico
~11,6 GB, ~15–17 s por paso, sin swap. La Fase B (base-4B, 23,74 GB: txt2img y **edición**,
documentado por mflux para 32–36 GB) sigue siendo la incógnita que decide si el LoRA Studio
podrá entrenar edición localmente.

## Limitaciones

- Dataset sintético: las cifras valen para memoria/tiempo, no para calidad de convergencia.
- Huella medida del proceso completo (carga incluida); el pico de MLX interno no se registró
  por separado.
- Una sola ejecución por config (±10 % orientativo, como en los benchmarks previos).
