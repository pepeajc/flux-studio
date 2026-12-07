# Investigación de modelos y benchmarks

Aquí se documenta todo lo que haya que **verificar** antes de integrar un modelo: variantes, licencias, compatibilidad con Apple Silicon, memoria, velocidad y calidad. Regla de oro del plan: *no inventar compatibilidad, cifras de memoria ni benchmarks*.

## Reglas

1. Cada afirmación lleva **fuente** (enlace a documentación oficial, model card o repositorio) y **fecha de consulta**.
2. Lo no comprobado se marca **`[no verificado]`**. Lo medido en el M4 se marca **`[medido]`** y enlaza a su benchmark.
3. Un archivo por modelo o tema (`kontext.md`, `klein.md`, `lora-training.md`, `runtime-mps-vs-mlx.md`). Se crea al empezar a investigar, no antes.
4. Los benchmarks siguen el protocolo de abajo y se guardan en `docs/research/benchmarks/AAAA-MM-DD-<modelo>.md`.

## Preguntas abiertas (del plan)

### FAST — FLUX.2 Klein 4B (Fase 4)

Investigación inicial: [`klein.md`](klein.md) (2026-12-04).

- [x] Variante exacta y si admite edición guiada por imagen + instrucción → sí: FLUX.2 [klein] 4B destilado, Apache 2.0, edición con 1–4 referencias.
- [x] Licencia y condiciones de uso de los pesos → Apache 2.0 (4B, incluida Base 4B); FLUX NCL solo para las variantes 9B.
- [x] ¿Funciona en PyTorch + MPS? ¿Hay soporte MLX mantenido? → MLX vía mflux con edición y cuantización (ruta principal); diffusers/MPS existe pero con pico de memoria demasiado alto para 24 GB según mediciones ajenas.
- [x] Memoria máxima, tiempo por imagen y calidad en el M4 a resoluciones de referencia → medido: pico 9–10,5 GB y 44–51 s a 1024² (bf16 incluida), ~2 min la edición; viable. Ver [`benchmarks/2026-12-04-klein4b.md`](benchmarks/2026-12-04-klein4b.md).

### QUALITY (Fase 5) — FLUX 3 Image Klein elegido frente a Kontext [dev]

Investigación: [`kontext.md`](kontext.md) y [`flux3-klein.md`](flux3-klein.md) (2026-12-05). Decisión: ADR 0007.

- [x] Acceso y licencia → Kontext: gated, FLUX.1 [dev] NC. FLUX 3 Image Klein: gated, FLUX Kommunity v1.0. Los q4 de `mflux-community` no tienen gating (la licencia aplica igual).
- [x] Implementaciones en Apple Silicon → mflux 0.24.0 soporta los dos (Kontext marcado «legacy»); diffusers/MPS descartado (bf16 no cabe).
- [x] Cuantización → q4 pre-cuantizado en ambos; carga en mflux 0.24.0 sin problemas.
- [x] ¿Cabe en 24 GB? → sí. Edición 1024²: Kontext pico 9,8 GB y 29 min; FLUX 3 pico 5,7 GB y 9,5 min. Ver [`benchmarks/2026-12-05-quality.md`](benchmarks/2026-12-05-quality.md).
- [ ] Pruebas de calidad exigentes FAST frente a QUALITY (B-14).

### TRAINING — LoRA (Fase 6)

Investigación inicial: [`lora-training.md`](lora-training.md) (2026-12-06).

- [x] Herramientas y recetas vigentes por arquitectura → ruta local: `mflux-train` (mflux 0.24.0; txt2img para FLUX.2 y klein-base-4B/9B, edición solo sobre klein-base; FLUX 3 no entrenable, solo carga LoRAs). ai-toolkit: experimental en Apple Silicon, descartada localmente (issues #871/#925); válida en remoto.
- [x] Viabilidad de entrenar en el M4 (memoria/tiempo) frente a hacerlo en remoto → **viable sin límites a 512²** (Fases A y B, `benchmarks/2026-12-06-lora-train-fase-{a,b}.md`): txt2img (destilado y base) y **edición** (base-4B) caben en 24 GB con pico ~11,6 GB y sin swap; edición ≈ 2× el tiempo de txt2img. 1024² de entrenamiento sin medir.
- [x] Compatibilidad LoRA ↔ modelo base (arquitectura y revisión exacta) → klein-base-4B: Apache 2.0, sin gating, 23,74 GB, revisión `a3b4f48`; los adaptadores registrarán modelo y revisión. Aplicar un LoRA de base al destilado: carga probable, efecto `[no verificado]`.

### Runtime

- [ ] PyTorch + diffusers + MPS frente a MLX: soporte de operaciones, estabilidad y rendimiento con resultados reproducibles. (Primeros datos de terceros en `klein.md` §4; falta medir en el M4.)
- [x] Versión de Python compatible con los wheels de ML en macOS arm64 (ver ADR 0001) → resuelta: torch 2.15.0 y mlx 0.32.5 publican wheels arm64 para cp311–cp315; se mantiene Python 3.13 (PyPI, 2026-12-04). Cierra **B-05**.

## Protocolo de benchmark

Cada benchmark registra:

- **Equipo:** chip, memoria, versión de macOS y memoria libre al empezar.
- **Software:** versiones de Python, torch/mlx, diffusers y del modelo (repo + revisión/commit).
- **Configuración:** dtype, cuantización, offloading, resolución, pasos, guidance y seed.
- **Conjunto fijo:** las mismas imágenes y prompts para todos los modelos (se guardarán en `docs/research/benchmarks/fixtures.md`, con las imágenes fuera de Git si pesan).
- **Métricas:** pico de memoria, tiempo de carga, tiempo por imagen, errores, y valoración cualitativa con capturas.
- **Conclusión:** viable / viable con límites / no viable, con los límites documentados.
