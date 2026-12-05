# Fixtures de benchmark — FLUX.2 [klein] 4B

> Creado: 2026-12-04 · Para todos los modelos que se midan en este repositorio.
> Las imágenes se guardan fuera de Git (`models/benchmarks/`, ignorado); aquí queda la receta para reproducirlas.

## Configuración común

- Resoluciones: 1024×1024 (referencia) y 512×512 (humo).
- Seed: 42 (una imagen) · 42 y 43 (estabilidad de caché, dos imágenes seguidas).
- Modelo destilado: 4 pasos, guidance por defecto del destilado (1.0).
- Instrucciones en inglés (idioma nativo del modelo) y descriptivas (klein no tiene prompt upsampling).

## T2I

| Campo | Valor |
|---|---|
| Prompt | `A red fox resting in fresh snow under soft winter light, detailed fur, gentle bokeh, natural color grading.` |
| Resolución | 1024×1024 |
| Seed | 42 |

Imagen generada de referencia (fixture de edición): `models/benchmarks/fox-t2i-1024-seed42.png` — generada con la configuración q4 + text encoder pequeño del benchmark de 2026-12-04. **El mismo archivo sirve de entrada para todas las pruebas de edición**, sea cual sea la configuración del benchmark que la generó (queda documentado).

## Edición (imagen + instrucción)

| Campo | Valor |
|---|---|
| Entrada | `models/benchmarks/fox-t2i-1024-seed42.png` |
| Instrucción | `Put a red knitted scarf around the fox's neck, keep everything else in the scene exactly the same.` |
| Resolución | la de la entrada (1024×1024) |
| Seed | 42 |

## Criterios de métrica

- **Pico de memoria**: «Peak MLX memory» que reporta mflux.
- **Tiempo por imagen**: suma de los tiempos de los 4 pasos (barra de progreso).
- **Tiempo de carga**: tiempo de pared total del comando − tiempo de denoising.
- **RSS**: pico de memoria residente del proceso vía `/usr/bin/time -l` (max resident set size, incluye lo no gestionado por MLX).
