# B-34 — Calidad del motor en la nube frente a FAST local

- **Estado:** ejecutado el 2026-12-12 con fotos reales de la NBA. **Bloqueado por el filtro de
  contenido de Cloudflare**: no se pudo completar la comparación de calidad.
- **Motores:** FLUX.2 Klein 4B en Cloudflare Workers AI (B-32, ADR 0015) frente a FLUX.2 Klein
  4B local con mflux/MLX (FAST).
- **Script:** `scripts/b34_cloud_quality.py` · casos: `scripts/b34_cases.example.json`.
- **Fotos:** tres imágenes de `/home/jajimenez/Escritorio/nba/` (primer plano de un jugador,
  plano de tiro y acción de dribbling).
- **Entorno:** Linux sin Apple Silicon ni pesos locales; FAST no se pudo ejecutar. Solo se probó
  la nube.

## Resultado

| Caso | Foto | Motor | Estado | Tiempo | Salida | Valoración |
|---|---|---|---|---|---|---|
| jugador | primer plano (1920×1080) | cloud | `failed: content` | — | — | No evaluable |
| texto | plano de tiro (2655×1494) | cloud | `failed: content` | — | — | No evaluable |
| escena | acción (1080×720) | cloud | `failed: content` | — | — | No evaluable |

- Cloudflare devolvió `400` con `AiError: Your output has been flagged. Please choose another
  prompt / input image combination` (código 3030).
- El fallo no depende de la instrucción: un prompt neutro («turn this photo into a soft
  watercolor painting») sobre el primer plano también fue bloqueado.
- **Es intermitente:** la misma foto de acción y la misma instrucción de «outdoor court at
  sunset» se completaron en una ejecución anterior de la app (1024×688, ~5,9 s) y en el spike
  (1024×688, 4,6 s), pero fallaron en la ejecución final desde la app. El filtro parece evaluar
  la salida generada, no solo la entrada.
- No se intentó eludir el filtro (recortes, desenfoques ni prompts alternativos para esquivarlo).

## Conclusión

- **La nube no es fiable para estas fotos de personas reales**: puede rechazar la edición por
  moderación de contenido, incluso en planos de acción, y de forma intermitente.
- **No hay veredicto de calidad** para B-34: no se pudo generar la comparación con FAST local.
  El motor en la nube sí funciona en escenas sin personas (verificado en B-32 y con la imagen
  sintética de la app: 1200×800 → 1024×688).
- Para retratos o close-ups de personas, la vía local (FAST/QUALITY en el M4) sigue siendo la
  opción; el filtro de Cloudflare es una limitación del proveedor, no un fallo de la app.
- La app ahora muestra este caso como error `content` con un mensaje accionable; no se reintenta
  automáticamente.

## Siguiente paso

- Repetir B-34 con fotos sin personas (producto, paisaje, objeto con texto) para medir calidad
  real de la nube. Si se necesita editar personas, valorar BFL FLUX 3 Klein (de pago) y su
  política de contenido, o quedarse en local.
- La comparación completa con FAST local requiere el M4 con el grupo `ml` y los pesos.

## Verificación técnica

- El script y el provider funcionan: la edición de la imagen sintética y la toma de acción en el
  spike completaron con `step=None`, sin inventar progreso.
- Tests del provider con `httpx.MockTransport`, incluido el nuevo `ErrorKind.CONTENT`;
  `make lint` en verde.
