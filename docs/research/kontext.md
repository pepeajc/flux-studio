# FLUX.1 Kontext [dev] — investigación para el motor QUALITY (Fase 5)

> Creada: 2026-12-05 · Última revisión: 2026-12-05
> Reglas: cada afirmación lleva fuente y fecha de consulta; lo no comprobado se marca `[no verificado]`; lo medido en nuestro M4 24 GB se marcará `[medido]`.

## Conclusión provisional

**Kontext [dev] es candidato viable a priori para QUALITY** en uso personal: edición por imagen + instrucción, licencia no comercial que permite el uso personal, y una ruta real en Apple Silicon (mflux, ya instalado) con pesos **pre-cuantizados q4 de ~9,6 GB sin gating**. Las dudas son el rendimiento (12B, ~25 pasos y secuencia el doble de larga que FLUX.1 [dev]) y que mflux lo trata como «legacy». Se compara en benchmark con **FLUX 3 Image Klein** (alternativa más reciente, ver §6) antes de implementar el provider — decisión de la persona usuaria, 2026-12-05.

## 1. Acceso y variantes (verificado)

- Repo oficial [`black-forest-labs/FLUX.1-Kontext-dev`](https://huggingface.co/black-forest-labs/FLUX.1-Kontext-dev): **gated (`auto`)** — hay que iniciar sesión en HF y aceptar la licencia. Revisión `5b73edc910e96f4bf9588a4708e2b9a6d0755123`, `lastModified` 2026-11-19 ([API de HF](https://huggingface.co/api/models/black-forest-labs/FLUX.1-Kontext-dev), consultada 2026-12-05).
- Variantes oficiales de BFL: `-onnx` (2025-06-25) y `-NVFP4` (2026-01-01), formatos NVIDIA/TensorRT sin uso en Mac. Sin GGUF oficial ([API de HF](https://huggingface.co/api/models?author=black-forest-labs&search=Kontext), consultada 2026-12-05).
- **Pesos MLX pre-cuantizados** de la comunidad mflux, creados 2026-10-10 con mflux 0.22.0: `mflux-community/flux-1-dev-kontext-mflux-{bf16,q8,q6,q5,q4,q3}`. El **q4 no está gated** (comprobado 2026-12-05: `gated: false`), lleva la misma etiqueta de licencia NC y pesa 9.618.821.914 bytes. Tamaños según su card: q3 7,5 GB, q4 9,6 GB, q5 11,7 GB, q6 13,8 GB. La cuantización va en los pesos (sin `-q`); se usa con `--model <repo o carpeta> --base-model dev-kontext` ([card del q4](https://huggingface.co/mflux-community/flux-1-dev-kontext-mflux-q4), consultada 2026-12-05).
- Kontext [pro]/[max]: solo API `[no verificado hoy]`.

**Decisión de descarga:** usamos el **q4 pre-cuantizado** en `models/FLUX.1-Kontext-dev-mflux-q4` en lugar del upstream (~57,9 GB en total, ~33,7 GB el subconjunto diffusers). Comparar bf16 frente a q4 en el M4 no es viable: el transformer bf16 solo ya ocupa ~23,8 GB. Aunque el q4 no esté gated, **la licencia NC de BFL aplica igual**.

## 2. Licencia (verificado)

[LICENSE.md](https://huggingface.co/black-forest-labs/FLUX.1-Kontext-dev/blob/main/LICENSE.md) (consultado 2026-12-05): **FLUX.1 [dev] Non-Commercial License v1.1.1**.

- §1(c): el uso no comercial incluye el «personal use for research, experiment, and testing», sin vínculo con negocio, empleo o pago. §4 prohíbe usos comerciales o de producción sin otra licencia.
- §2(d) **Salidas**: se pueden usar para cualquier fin, incluido el comercial, salvo entrenar o destilar un modelo que compita con FLUX.1 [dev] / Kontext [dev].
- §2(e) **Filtrado obligatorio**: o bien (A) implantar y mantener filtros de contenido, o bien (B) revisar las salidas antes de distribuirlas. La model card recomienda el `PixtralContentFilter` del repo black-forest-labs/flux tras generar. Para una app personal que no distribuye, la revisión manual (B) parece suficiente — lectura propia, no asesoramiento legal `[no verificado]`. Pendiente de registrar en un ADR si se elige Kontext.
- LoRAs y fine-tunes son «Derivatives» y heredan la licencia (relevante en la Fase 6).

## 3. Capacidades y parámetros

- Transformer *rectified flow* de **12B**, guidance destilado; edición por imagen + instrucción, consistencia en ediciones sucesivas ([model card](https://huggingface.co/black-forest-labs/FLUX.1-Kontext-dev); [informe técnico](https://arxiv.org/abs/2506.15742); consultados 2026-12-05).
- **Una sola imagen de referencia** en mflux (`image_path`), que se recodifica al tamaño de salida. Multi-referencia en Kontext [dev]: `[no verificado]`.
- **Resoluciones preferidas** (`PREFERED_KONTEXT_RESOLUTIONS`, ~1 MP, múltiplos de 16): 672×1568, 688×1504, 720×1456, 752×1392, 800×1328, 832×1248, 880×1184, 944×1104, 1024×1024 y sus traspuestas ([util.py de BFL](https://raw.githubusercontent.com/black-forest-labs/flux/main/src/flux/util.py), consultado 2026-12-05). diffusers ajusta la entrada a la preferida de aspecto más cercano (`_auto_resize`, `max_area=1024²`).
- **Prompt**: T5 con `max_sequence_length=512` (BFL y `ModelConfig "dev-kontext"` de mflux 0.24.0).
- **Pasos y guidance**: diffusers usa por defecto 28 pasos y `guidance_scale=3.5`; la model card usa 2,5. La CLI de mflux 0.24.0 usa guidance 2,5 y 25 pasos; su documentación sugiere 2,5–4,0. **Trampa de la API Python**: `Flux1Kontext.generate_image` usa por defecto 4 pasos y guidance 4,0, así que hay que pasar ambos explícitamente (código local de mflux 0.24.0, consultado 2026-12-05).
- Límites de subida actuales (20 MB, 64–4096 px): compatibles; la entrada se reescala a ~1 MP igualmente.

## 4. Tamaño del checkpoint (API de HF, bytes, 2026-12-05)

| Componente | Tamaño |
|---|---|
| Transformer bf16 (shards diffusers) | 23,8 GB (el `flux1-kontext-dev.safetensors` único lo duplica) |
| T5-XXL (`text_encoder_2`) | 9,5 GB |
| CLIP-L | 0,25 GB |
| VAE | 0,17 GB |
| **Repo completo** | 57,9 GB |
| **MLX q4 (mflux-community)** | **9,6 GB** |

## 5. Runtime en Apple Silicon

- **mflux 0.24.0 (instalado)**: CLI `mflux-generate-kontext` (`--image-path`, `--steps`, `--guidance`, `-q`, `--low-ram`, `--mlx-cache-limit-gb`, `--vae-tiling`); API `Flux1Kontext(quantize, model_path, model_config=ModelConfig.dev_kontext())` con el mismo sistema de callbacks que Klein (progreso y cancelación reutilizables). `--negative-prompt` se ignora. mflux califica FLUX.1 de «Legacy option», aunque «still fully supported» ([README](https://github.com/mflux-community/mflux) y [README de FLUX.1](https://github.com/mflux-community/mflux/blob/main/src/mflux/models/flux/README.md), consultados 2026-12-05).
- **Mediciones ajenas fiables en Macs de 16–32 GB: ninguna encontrada** `[no verificado — medir]`. NVIDIA indica que Kontext duplica aproximadamente la longitud de contexto respecto a FLUX.1 [dev] ([blog de NVIDIA](https://developer.nvidia.com/blog/optimizing-flux-1-kontext-for-image-editing-with-low-precision-quantization), consultado 2026-12-05). Un hilo en un M1 8 GB con diffusers/MPS reporta tiempos enormes con swap ([discusión #25](https://huggingface.co/black-forest-labs/FLUX.1-Kontext-dev/discussions/25)), no representativo de 24 GB.
- **diffusers/MPS**: solo hay ejemplos CUDA; el transformer bf16 (~24 GB) no cabe sin cuantizar. Descartado, como en la Fase 4.

## 6. Alternativa: FLUX 3 Image Klein (pendiente de investigar a fondo)

Encontrada durante esta investigación ([blog de BFL](https://bfl.ai/blog/flux-3-image-klein), consultado 2026-12-05; existencia y gating comprobados en la API de HF):

- Publicada el 2026-10-15; generador de 5,6B; texto a imagen, edición y multi-referencia (hasta 10).
- Licencia **FLUX Kommunity**: uso comercial gratuito para particulares y empresas con menos de 5 M$ de facturación anual.
- Repo `black-forest-labs/flux-3-image-klein` **gated (`auto`)**, ~43 GB con variantes; mflux 0.24.0 incluye `mflux-generate-flux3-edit`.

Se documentará en `flux3-klein.md` y se medirá junto a Kontext.

## 7. Siguiente

- [x] Benchmark en el M4 (2026-12-05): edición 1024² en 29 min, pico 9,8 GB → [`benchmarks/2026-12-05-quality.md`](benchmarks/2026-12-05-quality.md).
- [x] Comparado con FLUX 3 Image Klein: **descartado** para QUALITY (ADR 0007).
