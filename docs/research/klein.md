# FLUX.2 [klein] — investigación para el motor FAST (Fase 4)

> Creada: 2026-12-04 · Última revisión: 2026-12-04
> Reglas: cada afirmación lleva fuente y fecha de consulta; lo no comprobado se marca `[no verificado]`; lo medido en nuestro M4 24 GB se marcará `[medido]`.

## Conclusión provisional

**La variante FLUX.2 [klein] 4B (destilada) cumple los requisitos del motor FAST**: edición por imagen + instrucción, licencia Apache 2.0 y pesos abiertos sin gating. En Apple Silicon hay dos rutas reales: **mflux (MLX)**, que ya soporta edición con imágenes de referencia y cuantización, y **diffusers (PyTorch MPS)**, viable en teoría pero con un pico de memoria demasiado alto para un Mac de 24 GB según mediciones ajenas. La medida en **nuestro** M4 24 GB queda pendiente de benchmark.

## 1. Variante y capacidades (verificado en fuentes oficiales)

La familia FLUX.2 [klein] se publicó el **15/01/2026** ([blog de BFL](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence), consultado 2026-12-04; [GitHub black-forest-labs/flux2, news 15.01.2026](https://github.com/black-forest-labs/flux2), consultado 2026-12-04).

Datos de `FLUX.2 [klein] 4B` (destilado), de la [model card de Hugging Face](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B), [docs.bfl.ai](https://docs.bfl.ai/flux_2/flux2_overview), [help.bfl.ai](https://help.bfl.ai/articles/7592221790-how-do-i-generate-quickly-with-flux-2-klein) y el README de GitHub (todos consultados 2026-12-04):

- **Generación y edición unificadas**: texto a imagen, edición con una imagen de referencia (I2I) y edición multi-referencia (hasta **4** imágenes) en un mismo modelo. La tabla del README de GitHub confirma las tres capacidades para las cinco variantes de la familia.
- **Destilado de pasos y de guidance**: 4 pasos de inferencia, `guidance 1.0` (los modelos Base, sin destilar, admiten guidance > 1.0 y ~50 pasos).
- **Resolución**: de 64×64 a 4 MP, dimensiones múltiplos de 16 (help.bfl.ai). Encaja con nuestros límites de entrada por lado (64 px mínimo); nuestro máximo de lado 4096 px excede el tope de 4 MP salvo formatos muy alargados — punto a reflejar en B-01/B-02.
- **Sin prompt upsampling** (hay que escribir instrucciones detalladas) y **sin negative prompt** según la documentación de mflux para FLUX.2.
- **Componentes del checkpoint** (lecturas de HF del 2026-10-31 citadas por [modelfit.io](https://modelfit.io/image/flux-2-klein/), consultado 2026-12-04): transformer 7,75 GB bf16 + text encoder Qwen3-4B ~8 GB + VAE 0,17 GB ≈ **16 GB** descargados. El README de mflux también cita ~15 GB para el 4B.
- **VRAM**: hay cifras oficiales contradictorias que hay que aclarar en el benchmark: ~13 GB en el blog y la model card, ~8 GB en el README de GitHub, 8,4 GB en la tabla de [bfl.ai/models](https://bfl.ai/models/flux-2-klein) (probablemente solo el transformer, excluyendo el text encoder y las activaciones) `[por aclarar]`.

Variantes que NO usamos: 9B (licencia no comercial), 9B KV, cuantizadas FP8/NVFP4 (colaboración con NVIDIA; un apunte comunitario indica que fp8 no funciona en MPS).

## 2. Licencia (verificado)

- **4B (destilado y Base): Apache 2.0**, con uso comercial permitido y gratuito ([blog de BFL](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence), [docs.bfl.ai](https://docs.bfl.ai/flux_2/flux2_overview), help.bfl.ai; consultados 2026-12-04).
- **9B: FLUX Non-Commercial License v2.1** (renombrada sin cambios de fondo respecto a FLUX [dev]); para ella son obligatorios los filtros de contenido y solo es no comercial ([LICENSE.md en HF](https://huggingface.co/black-forest-labs/FLUX.2-klein-base-9b-fp8/blob/main/LICENSE.md), consultado 2026-12-04).
- Para el 4B se **recomienda** (no obliga) implementar los filtros NSFW/contenido protegido de la model card. Pendiente de decisión (posible ADR si los integramos).
- Pesos **sin gating**: descargables sin token ni aceptación en HF (la model card no menciona gate; modelfit.io lo confirma leído el 2026-10-31).

## 3. Python y wheels en macOS arm64 (B-05 — verificado, cierra B-05)

Comprobado en **PyPI, consultado 2026-12-04** (matriz real de wheels):

- `torch 2.15.0`: wheels `macosx_14_0_arm64` para **cp311–cp315** → Python 3.13 soportado.
- `mlx 0.32.5`: wheels `macosx_14_0/15_0/26_0/27_0_arm64` para **cp310–cp315** → Python 3.13 soportado.
- Documentación oficial de [MLX](https://ml-explore.github.io/mlx/build/html/install.html): Apple Silicon, Python **nativo ≥ 3.10**, macOS ≥ 14.

**Decisión: mantener Python 3.13** del ADR 0001; la "consecuencia" de reevaluar en la Fase 4 queda resuelta sin cambio. `diffusers` es Python puro (sin problema de wheels); la model card pide instalarlo desde `git+https://github.com/huggingface/diffusers.git` para tener `Flux2KleinPipeline` — habrá que fijar la versión mínima que lo incluya.

## 4. Rutas de runtime en Apple Silicon

### 4a. mflux (MLX) — ruta recomendada a priori

[README de mflux](https://github.com/mflux-community/mflux) y [README del modelo FLUX.2](https://github.com/mflux-community/mflux/blob/main/src/mflux/models/flux2/README.md) (consultados 2026-12-04):

- Soporta `flux2-klein-4b`, `flux2-klein-9b`, `flux2-klein-9b-kv`, variantes Base y **edición condicionada por imagen**: `mflux-generate-flux2-edit --image-paths img1.jpg img2.jpg` (API Python: `Flux2KleinEdit`). PR #323 (FLUX.2 Klein, 2026-01).
- Cuantización al cargar (`-q 4`…`-q 8`), `--low-ram`, `mflux-save` para guardar el modelo cuantizado, LoRA y entrenamiento LoRA sobre las variantes Base.
- **Text encoder pequeño (experimental)**: sustituye el Qwen3-4B por `Qwen/Qwen3-0.6B` + adaptador de 220M. Pesos cargados: 16,0 → 10,0 GB bf16; 8,6 → 5,8 GB con `-q 8`; 4,6 → 3,6 GB con `-q 4` (medido por el equipo de mflux en M4 Pro 64 GB). Límite de prompt: 256 tokens (el nativo admite 512). Descarga ~2,4 GB en vez de ~8 GB.
- **VAE por tiras** con pico de decodificación bajo (1,6 GB a 1024²; 5,6 GB a 2048²) y `--small-decoder` (VAE destilada oficial de BFL, Apache 2.0) disponible.
- Medición ajena en **M4 32 GB** (1024², 4 pasos, blog japonés del 2026-09-29, `mflux 0.20.0` + MLX 0.32.3): sin cuantizar pico **26,3 GB** (no cabe en 24); **4-bit + `--mlx-cache-limit-gb 2`** → pico **19,7 GB** y ~**50 s/imagen** estable (una sola imagen: 18 GB). La cuantización por sí sola no acelera ni ahorra casi nada: el límite de caché de MLX es lo que estabiliza la segunda imagen en adelante.

### 4b. diffusers (PyTorch MPS) — de momento descartada para 24 GB

- `Flux2KleinPipeline` existe en diffusers y **admite edición con imagen/es de referencia** (`image` individual o lista; la salida por defecto toma el tamaño de la referencia única) y hay `Flux2KleinInpaintPipeline` para inpaint con máscara ([docs de diffusers](https://github.com/huggingface/diffusers), consultados 2026-12-04 con Context7).
- Medición ajena en **M4 32 GB** (mismo blog del 2026-09-29, `diffusers 0.40.0` + `torch 2.14.0`): **~57 s/imagen** a 1024² con **pico de memoria GPU ~25,7 GB y 3,7 GB de swap**. En nuestro M4 de 24 GB ese pico no cabe.
- La model card oficial solo documenta CUDA y `enable_model_cpu_offload()`; el uso en MPS no está documentado oficialmente por BFL ni por diffusers para este pipeline `[no verificado oficialmente]`.
- fp8 no funciona en MPS (apunte comunitario; convertir a bf16 en CPU como referencia).

### 4c. Otras rutas (contexto)

- **flux-2-swift-mlx** (Swift, comunidad): medición publicada en M2 Ultra 96 GB — 25,6 s a 1024², pico 17,8 GB bf16 ([modelfit.io](https://modelfit.io/image/flux-2-klein/), 2026-02-11). No nos sirve por el stack FastAPI/Python.
- ComfyUI, Draw Things, Imago: apps/CLI, no integrables directamente; los citamos solo como referencia de ecosistema.

## 5. Riesgos específicos de nuestro M4 24 GB

1. El text encoder Qwen3-4B (~8 GB) + transformer + activaciones de 1024² no caben de facto en 24 GB sin cuantizar. Candidatos a combinar: `-q 4`/`-q 8` + `--mlx-cache-limit-gb` + `--low-ram` + `--small-text-encoder` + `--small-decoder`. Verificar cuánto es la calidad y el pico real en 24 GB.
2. La ruta diffusers/MPS probablemente sea inviable a 1024² en 24 GB; si mflux falla, la alternativa sería 512² o buscar offloading, pero eso es Fase 5, no FAST.
3. `guidance` fijo a 1.0 en destilados (sin negative prompt): la UI de parámetros (B-02) deberá ocultar/ajustar esos controles para este motor.
4. La calidad de la edición con instrucciones cortas puede decepcionar (sin prompt upsampling; los prompts deben ser descriptivos).
5. **Primera medición propia `[medido]`** (2026-12-04, M4 24 GB, entorno del backend con grupo `ml`, mflux 0.24.0 + MLX 0.32.5): configuración `-q 4 --mlx-cache-limit-gb 2 --low-ram --small-text-encoder` a **512², 4 pasos** → denoising **16 s** (~3,5 s/paso tras el primero) y **pico de memoria MLX 8,42 GB**. Genera correctamente desde los pesos locales (`--model models/FLUX.2-klein-4B --base-model flux2-klein-4b`). El benchmark formal a 1024² (bf16 vs q8 vs q4) queda pendiente en §6.

**Tamaño real del checkpoint upstream: ~23,7 GB, no ~16 GB**: el transformer va **duplicado** en el repo de HF (raíz `flux-2-klein-4b.safetensors`, 7,75 GB, layout mflux + `transformer/diffusion_pytorch_model.safetensors`, 7,75 GB, layout diffusers). Comprobado con la [API de árbol de HF](https://huggingface.co/api/models/black-forest-labs/FLUX.2-klein-4B/tree/main?recursive=true) el 2026-12-04. Afecta al espacio en disco y al tiempo de descarga, no a la memoria de inferencia.

## 6. Benchmark (hecho)

Ejecutado el 2026-12-04 en el M4 24 GB: **[docs/research/benchmarks/2026-12-04-klein4b.md](benchmarks/2026-12-04-klein4b.md)**. Resumen: **viable sin límites relevantes** a 1024² — pico 9–10,5 GB en todas las configs (bf16 incluida, con `--low-ram`), 44–51 s T2I, ~2 min edición, estable en segundas imágenes con caché limitada y determinista por seed. Configuración recomendada para el motor FAST: `-q 4 --small-text-encoder --low-ram --mlx-cache-limit-gb 2`. Parámetros del destilado para B-01/B-02: 4 pasos fijos, guidance 1,0, sin negative prompt, 64 px→4 MP múltiplos de 16, prompt ≤ 256 tokens con TE pequeño.

## Fuentes

| Fuente | Consultado |
|---|---|
| [Blog BFL: FLUX.2 [klein]](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence) | 2026-12-04 |
| [docs.bfl.ai — overview FLUX.2](https://docs.bfl.ai/flux_2/flux2_overview) | 2026-12-04 |
| [help.bfl.ai — guía rápida de klein](https://help.bfl.ai/articles/7592221790-how-do-i-generate-quickly-with-flux-2-klein) | 2026-12-04 |
| [bfl.ai/models/flux-2-klein](https://bfl.ai/models/flux-2-klein) | 2026-12-04 |
| [Model card HF FLUX.2-klein-4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) | 2026-12-04 |
| [GitHub black-forest-labs/flux2](https://github.com/black-forest-labs/flux2) | 2026-12-04 |
| [LICENSE.md FLUX NCL v2.1](https://huggingface.co/black-forest-labs/FLUX.2-klein-base-9b-fp8/blob/main/LICENSE.md) | 2026-12-04 |
| [mflux — README general](https://github.com/mflux-community/mflux) y [README FLUX.2](https://github.com/mflux-community/mflux/blob/main/src/mflux/models/flux2/README.md) | 2026-12-04 |
| [docs de diffusers (Flux2 pipelines)](https://github.com/huggingface/diffusers) | 2026-12-04 |
| [PyPI: wheels de torch 2.15.0 y mlx 0.32.5](https://pypi.org/) | 2026-12-04 |
| [Docs de MLX: instalación](https://ml-explore.github.io/mlx/build/html/install.html) | 2026-12-04 |
| [modelfit.io — Klein en Mac](https://modelfit.io/image/flux-2-klein/) | 2026-12-04 |
| Blog japonés de medición en M4 32 GB (2026-09-29) | 2026-12-04 |
