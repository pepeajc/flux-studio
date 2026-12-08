# Entrenamiento LoRA — investigación para el LoRA Studio (Fase 6)

> Creada: 2026-12-06 · Última revisión: 2026-12-06
> Reglas: cada afirmación lleva fuente y fecha; lo no comprobado se marca `[no verificado]`;
> lo medido en nuestro M4 24 GB se marcará `[medido]` y enlazará a su benchmark.

## Conclusión provisional

**La ruta local viable es `mflux-train` (mflux 0.24.0, ya instalado)**: entrena LoRAs nativamente
en MLX con modos txt2img y edición, checkpoints reanudables y claves de LoRA compatibles con
ComfyUI/ai-toolkit. Dos límites importantes para la app: (1) el entrenamiento de **edición** solo
funciona sobre los modelos **base** de FLUX.2 klein (4B/9B), no sobre el destilado que ya tenemos;
(2) **FLUX 3 Image Klein (nuestro motor QUALITY) no es entrenable en mflux** — solo admite *cargar*
LoRAs. ai-toolkit (el entrenador de referencia del ecosistema) soporta Apple Silicon solo de forma
experimental, con informes de fallos de convergencia en MPS; queda como opción remota, no local.
La viabilidad de memoria en **nuestro M4 de 24 GB está sin medir**: la documentación de mflux sitúa
el entrenamiento de edición de klein en máquinas de 32–36 GB `[pendiente de medir en el M4]`.

## 1. Herramientas vigentes (verificado)

### mflux 0.24.0 — `mflux-train` (ruta local principal)

Verificado en **Context7** (docs de `mflux-community/mflux`, consultado 2026-12-06) y en el
**código instalado** en `backend/.venv` (`mflux 0.24.0`, inspeccionado 2026-12-06):

- Modelos con adaptador de entrenamiento en `models/common/training/runner.py`: **FLUX.2**
  (txt2img, incluye los klein destilados), **FLUX.2-klein-base** (txt2img **y edición**),
  z_image, z_image_turbo, ernie_image, ernie_image_turbo, krea2, krea2_raw. Cualquier otro
  modelo cae en `ValueError("Flux1 training is no longer supported.")`.
- **El modo edición solo acepta FLUX.2-klein-base** (4B o 9B): `if training_spec.is_edit and
  not is_flux2_base: raise ValueError(...)`. El destilado klein-4B que tenemos instalado sirve
  para txt2img, no para entrenar edición.
- **FLUX 3 Image Klein no es entrenable**: el README del modelo dice «Not ported from the
  reference implementation: … and LoRA training. `mflux-train` is not available for this
  model», y el runner lo confirma (sin adaptador). Sí admite **cargar** LoRAs
  (`--lora` en `mflux-generate-flux3[-edit]`; ejemplo comunitario
  `ausboss/FLUX-3-Image-Klein-Outpaint-LoRA`).

### ai-toolkit (ostris) — descartada como ruta local, válida en remoto

- Soporta FLUX.2/Klein, Qwen-Image, Z-Image, Krea… y es el entrenador de referencia del
  ecosistema (MIT; README de GitHub y guías de terceros, consultados 2026-12-06).
- Apple Silicon es soporte **experimental** (`run_mac.zsh`), y hay problemas reales
  documentados en MPS: convergencia inestable entrenando FLUX.2-dev en un Mac
  ([issue #871](https://github.com/ostris/ai-toolkit/issues/871), 2026-06-08) y un LoRA de
  Krea2 con todos los `lora_B` a cero entrenado localmente en Mac
  ([issue #925](https://github.com/ostris/ai-toolkit/issues/925), 2026-07-01; ese caso
  también se reprodujo en Windows, así que no es exclusivo de MPS).
- Conclusión: no lo usamos localmente; sus claves/estructura son el formato de intercambio
  de facto, y su Modal/RunPod documentan el entrenamiento remoto si algún día hace falta.

## 2. Receta de mflux (verificada en los README de mflux, 2026-12-06)

- Comando: `mflux-train --config train.json` (validar con `--dry-run`), reanudar con
  `--resume checkpoint.zip`. El modo (txt2img o edición) se detecta por la estructura del
  directorio de datos.
- Dataset txt2img: pares `NN.txt` + `NN.png|jpg` con el caption en el .txt; previews
  opcionales `preview*.txt` (solo texto en txt2img; en edición cada preview lleva además
  `preview*.png`).
- Dataset de edición: tripletes `NN_in.txt` + `NN_in.png` (contexto/referencia) +
  `NN_out.png` (objetivo).
- Config JSON: `model`, `data`, `seed`, `steps`, `guidance`, `max_resolution`,
  `training_loop{num_epochs, batch_size, timestep_low, timestep_high}`, `optimizer{name,
  learning_rate}` (AdamW 1e-4…2e-4 en los ejemplos), `checkpoint{output_path,
  save_frequency}`, `monitoring{plot_frequency, generate_image_frequency}`,
  `lora_layers.targets[{module_path, blocks{start,end}, rank}]` (rank 16 en todos los
  ejemplos) y las llaves de memoria `quantize`, `low_ram`, `gradient_checkpointing`,
  `cache_limit_gb`. Con `model_path` se entrena una copia local del modelo.
- `gradient_checkpointing: true` reevalúa activaciones por bloque hacia atrás y hace los
  pasos ~30 % más lentos, pero baja el pico a «pesos + un par de bloques»; es lo que hace
  que el entrenamiento de edición de klein quepa en 32–36 GB.
- **Las claves del LoRA guardado son las de ComfyUI** (`diffusion_model.blocks.N...`), las
  mismas que escribe ai-toolkit: el adaptador carga en mflux, ComfyUI y ai-toolkit.

## 3. Compatibilidad con nuestros motores

| Motor | Modelo base | Entrenar en mflux | Cargar LoRA | Licencia |
|---|---|---|---|---|
| FAST | `FLUX.2-klein-4B` (destilado, instalado) | Sí (txt2img) | Sí (`--lora-paths`, incluso LyCORIS LoKr) | Apache 2.0 |
| FAST (edición) | `FLUX.2-klein-base-4B` (**no instalado**) | Sí (txt2img + edición) | Sí | Apache 2.0 |
| QUALITY | `flux-3-image-klein` (destilado, instalado) | **No** | Sí (`--lora`) | FLUX Kommunity v1.0 |

- `black-forest-labs/FLUX.2-klein-base-4B`: **Apache 2.0, sin gating**; repositorio de
  **23,74 GB** (usados: 23.744.541.917 bytes) con el transformer bf16 de 3,87 B parámetros
  (~7,75 GB) y el text encoder Qwen3-4B (model card y API de HF, consultados 2026-12-06;
  revisión `a3b4f4849157f664bdbc776fd7453c2783562f4d`). BFL lo recomienda explícitamente
  para «fine-tuning, LoRA training» (el destilado pierde señal de entrenamiento).
- El destilado klein-4B tiene la misma arquitectura que el base, así que un LoRA entrenado
  sobre base-4B debería cargar en él; el efecto semántico de aplicarlo al destilado está
  **`[no verificado]`**.
- Un adaptador entrenado sobre klein-base-4B debe **registrar el modelo base y su revisión**
  (exigencia del plan §7): los pesos del base, su revisión de HF y la receta exacta van en
  el registro del TrainingRun.
- FLUX 3 klein: si algún día queremos un LoRA para QUALITY, las opciones son usar un LoRA
  comunitario (con su licencia, revisarla) o entrenar en remoto; local no se puede con mflux.

## 4. Memoria y tiempo — lo que dicen las fuentes y lo que falta medir

Mediciones documentadas por el proyecto mflux (READMEs, consultados 2026-12-06; **ajenas**,
no en el M4):

- Entrenamiento de **edición** de FLUX.2 klein: cabe en máquinas de **32–36 GB** con
  `gradient_checkpointing: true` (y `quantize: 8` + `low_ram` en las más justas).
- Anima (28 bloques, 512 px): pico **11 GB** con gc + `cache_limit_gb 2`; 13,2 GB con límite
  de caché y sin gc; **17,9 GB** sin límite de caché (MLX retiene buffers liberados).
- Fibo2 bf16 (M5 Max, 512², gc + caché 2): pico **21,6 GB**, ~2,4 s/paso.

**Medido en nuestro M4 24 GB** (`[medido]`, benchmarks
[`benchmarks/2026-12-06-lora-train-fase-a.md`](benchmarks/2026-12-06-lora-train-fase-a.md) y
[`benchmarks/2026-12-06-lora-train-fase-b.md`](benchmarks/2026-12-06-lora-train-fase-b.md)):

- **txt2img sobre klein-4B destilado a 512²: viable sin límites.** Pico ~11,6 GB (con q8 o
  bf16, con o sin gradient checkpointing: el pico casi no cambia a 512²), 14,6–17,5 s/paso,
  sin swap. El bucle completo funciona: el adaptador entrenado carga y aplica al destilado
  (`--lora-paths`, scale 1.0).
- **txt2img y edición sobre klein-base-4B a 512²: viable sin límites** (pesos descargados,
  22 GB, revisión `a3b4f48`). Editar: pico 11,6 GB, 30,5 s/paso, sin swap — muy por debajo
  del rango de 32–36 GB que documenta mflux (que probablemente mide a mayor resolución o sin
  la config ahorrativa completa). El bucle de
  edición completo funciona: el adapter de edición carga y aplica en
  `mflux-generate-flux2-edit`. Un LoRA de edición real (cientos de pasos) ≈ 2–4 h.
- **1024² también cabe** (2026-12-08,
  [`benchmarks/2026-12-08-lora-train-1024.md`](benchmarks/2026-12-08-lora-train-1024.md)):
  misma huella máxima (~11,5 GB) y sin swap, pero 3–4,5× más lento: edición 134 s/paso
  (~11 h para 300 pasos), txt2img destilado 58 s/paso (~4,8 h).

## 5. Implicaciones de diseño para la Fase 6

- El backend ya tiene todo el aparato de jobs/SSE: un **TrainingRun** puede seguir el mismo
  patrón (cola, progreso real por pasos, cancelación, checkpoints reanudables).
- Los datasets encajan con el layout de mflux (imágenes + captions en el mismo directorio):
  el gestor de datasets de la app debe poder exportar ese layout de un vistazo (B-12 se
  decide al modelarlos).
- Cada adaptador guardado registra: modelo base (nombre + revisión), receta (config JSON),
  seeds y licencia heredada.
- No prometer entrenamiento local hasta el benchmark de memoria del M4 (plan §7).
