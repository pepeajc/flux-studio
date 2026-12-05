# FLUX 3 Image Klein — investigación como candidato QUALITY (Fase 5)

> Creada: 2026-12-05 · Última revisión: 2026-12-05
> Reglas: cada afirmación lleva fuente y fecha de consulta; lo no comprobado se marca `[no verificado]`; lo medido en nuestro M4 24 GB se marcará `[medido]`.
> Contexto: alternativa a FLUX.1 Kontext [dev] ([`kontext.md`](kontext.md)) encontrada al investigar la Fase 5. La persona usuaria decidió (2026-12-05) medir ambos antes de elegir.

## Conclusión provisional

**Candidato fuerte a priori**: es más reciente (2026-10-15) y más pequeño (5,6B) que Kontext, tiene una licencia más permisiva (Kommunity, con uso comercial de las salidas por debajo de 5 M$), admite hasta 10 referencias y mflux 0.24.0 lo soporta con el mismo sistema de callbacks que usa nuestro provider Klein. En contra:

- Solo cabe en 24 GB **cuantizado** (sin cuantizar, mflux mide un pico de 30,7 GB).
- Usa **16 pasos**.
- Espera **descripciones completas de la escena**, no instrucciones cortas: el *prompt upsampler* oficial pesa 18,8 GB y mflux no lo incluye. Esto afecta a la UX del editor.

## 1. Acceso (verificado)

- Repos oficiales `black-forest-labs/flux-3-image-klein` (destilado; sha `3b767ff9b5261d71645e2ec49d87d298d955238d`, 2026-11-19) y `-base` (sha `617a460…`, 2026-11-19): **gated (`auto`)**, ~43,3 GB cada uno. Al aceptar se acepta la FLUX Kommunity License y la [Acceptable Use Policy](https://bfl.ai/legal/usage-policy) ([model card](https://huggingface.co/black-forest-labs/flux-3-image-klein) y API de HF, consultadas 2026-12-05).
- Lo que mflux descarga del oficial: transformer 11,1 GB + text encoder 8,9 GB + VAE 0,3 GB ≈ **20,3 GB** ([README flux3 de mflux](https://github.com/mflux-community/mflux/blob/main/src/mflux/models/flux3/README.md), consultado 2026-12-05).
- **Pre-cuantizados MLX** de mflux-community, **sin gating**: q3 4,19 GB · **q4 5,33 GB** · q5 6,48 · q6 7,63 · q8 9,92 · bf16 18,51 GB. Convertidos con mflux 0.23.0 (2026-10-19); se cuantizan el text encoder, el transformer y la VAE. Se usan con `--base-model flux3-image-klein` ([card q4](https://huggingface.co/mflux-community/flux-3-image-klein-mflux-q4), consultada 2026-12-05). Carga en mflux 0.24.0 `[por comprobar en el benchmark]`. **La licencia original aplica igual.**

**Descarga elegida:** q4 en `models/flux-3-image-klein-mflux-q4`, por coherencia con Kontext q4.

## 2. Licencia (verificado)

[LICENSE.md](https://huggingface.co/black-forest-labs/flux-3-image-klein/blob/main/LICENSE.md) (consultado 2026-12-05): **FLUX Kommunity License v.1.0**.

- §1(c) uso no comercial: investigación personal, experimentación, estudio, ocio privado.
- §1(e)/§2(a) **Qualifying User** (facturación anual < 5 M$): puede usar las salidas comercialmente y ejecutar el modelo en producción solo para generarlas.
- §2(d): BFL no reclama propiedad sobre las salidas.
- §2(e) **filtrado**: (A) filtros de contenido o (B) revisión antes de distribuir, y aviso de contenido generado por IA donde lo exija la ley. Que aplique también al uso puramente no comercial: `[no verificado]` (el texto lo liga al uso comercial como Qualifying User).
- LoRAs y fine-tunes son Derivatives: permitidos con fines no comerciales; §4(b) prohíbe usar el modelo o sus salidas para mejorar modelos competidores.
- El text encoder (Qwen3-VL-4B-Instruct) es Apache 2.0.

## 3. Capacidades

Fuentes: model card, [blog de BFL](https://bfl.ai/blog/flux-3-image-klein), [código de referencia](https://github.com/black-forest-labs/flux-3-image-klein) y código de mflux 0.24.0, consultados 2026-12-05.

- Transformer de 5,6B; un solo modelo para edición por instrucción, T2I y multi-referencia (**hasta 10**; `MAX_REFERENCES = 10` en mflux).
- **Bounding boxes** en el prompt como JSON (`[top, left, bottom, right]` en rejilla 0–1000); guían, no son máscara estricta ([docs.bfl.ai](https://docs.bfl.ai/flux_3/flux3_image_bounding_boxes)).
- **Pasos y guidance**: destilado **16 pasos, sin guidance**; Base 50 pasos y guidance 3,5 (card y mflux) o «CFG 4» (README de referencia) `[discrepancia]`. Base es ~4× más lento y está pensado para fine-tuning.
- **Resolución**: oficialmente «hasta 4K». En mflux: salida en múltiplos de 16, por defecto del tamaño de la primera referencia; una referencia única se ajusta a ≤ 4 MP (64–4096 px por lado); en multi-referencia, cada una a ≤ 1 MP.
- **Prompt**: mflux admite hasta 4096 tokens (`max_sequence_length=4096`); límite oficial `[no verificado]`.
- **Prompt upsampler** recomendado por BFL («Always run a prompt upsampler»): `flux-3-image-klein-pup`, 18,8 GB, no incluido en mflux. Sin él hay que escribir la escena completa; una instrucción corta («make it blue») puede reencuadrar la imagen.
- Clasificador de seguridad: «off by default» (README) frente a «always loaded» (card) `[discrepancia]`; mflux no lo porta.

## 4. mflux 0.24.0

- CLI `mflux-generate-flux3-edit --image-paths (1–10) --prompt --steps --width --height -q --low-ram --mlx-cache-limit-gb`; `--negative-prompt` da error y `--guidance` se ignora en el destilado.
- API: `from mflux.models.flux3.variants import Flux3KleinEdit`; `Flux3KleinEdit(quantize, model_path, model_config=ModelConfig.flux3_image_klein(), …)`; `generate_image(seed, prompt, image_paths, num_inference_steps, height, width, guidance)`. No tiene text encoder pequeño.
- Callbacks: mismo `CallbackRegistry` (`call_in_loop`) que `Flux2KleinEdit`, así que el progreso y la cancelación de nuestro provider son reutilizables `[cancelación no probada]`.
- **Ojo para un modelo residente**: el modo por defecto **expulsa el text encoder tras codificar** el prompt; con el modelo residente entre ediciones habría que recargarlo o no registrar `MemorySaver`. Igual que en Klein FLUX.2.

## 5. Mediciones ajenas

- mflux, M4 Pro 64 GB, destilado, 1024², 16 pasos (README flux3, sin fecha): sin cuantizar **30,7 GB** de pico, 6,4 s/paso; q8 22,8 GB; q6 20,6 GB; **q4 18,5 GB**, 7,0 s/paso. Estas cifras son anteriores a la decodificación VAE por tiras (1,6 GB frente a 13,8 GB a 1024²), así que los picos actuales deberían ser menores `[no verificado]`.
- mflux, M1 Max 32 GB, q4, 512², T2I, 2026-10-20: 49 s y pico MLX 6,7 GB; con `--low-ram`, 53 s y 4,0 GB ([MEMORY_BENCHMARK.md](https://github.com/mflux-community/mflux/blob/main/scripts/flux3/MEMORY_BENCHMARK.md)).
- Oficial solo NVIDIA: pico de 31 GB en bf16 a 1024² en B200.
- **Sin mediciones de edición en Apple Silicon ni en M4 24 GB** → hay que medirlo.

## 6. FLUX 3.1 Image

Publicado el 2026-12-03 ([blog](https://bfl.ai/blog/flux-3-1)): **solo API**, sin pesos abiertos a 2026-12-05.

## 7. Siguiente

- [x] Benchmark en el M4 (2026-12-05): edición 1024² en 9,5 min, pico 5,7 GB → [`benchmarks/2026-12-05-quality.md`](benchmarks/2026-12-05-quality.md).
- [x] Elegido como motor QUALITY (ADR 0007) e implementado en `app/services/inference/flux3.py`.
- [ ] Calidad con instrucciones cortas y ambiguas frente a descripciones completas (B-14).
