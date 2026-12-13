# 0015 — Motor FAST en la nube: FLUX.2 Klein 4B en Cloudflare Workers AI

- **Estado:** Aceptado
- **Fecha:** 2026-12-12
- **Fase:** B-32 (fuera de fase: la fase activa es ninguna)

## Contexto

Los motores reales de la app (FAST, QUALITY, Klein Base y ángulos) dependen de mflux/MLX y de
Apple Silicon. En un equipo x86_64 sin GPU suficiente no se pueden usar. La evaluación de la
nube (B-32, `scripts/cloudflare_spike.py`) verificó con llamadas reales que **Cloudflare Workers
AI sirve FLUX.2 Klein 4B**, el mismo modelo destilado que FAST:

- edita con hasta 4 imágenes de referencia, **cada una de menos de 512×512**;
- salida de 256 a 1920 px, 4 pasos fijos, `guidance` y `seed`;
- cuota gratuita recurrente de 10.000 neuronas/día (sin tarjeta), con *zero data retention*;
- licencia: términos de BFL (no Apache 2.0 como los pesos locales).

La app ya tiene dos piezas que encajan: el contrato `EditProvider` y la copia de trabajo de
resolución limitada (ADR 0014).

## Alternativas consideradas

1. **No integrar nada** y usar el simulador + el spike manual. Coste cero, pero no se puede usar
   la app para editar de verdad en este equipo.
2. **Cloudflare Workers AI (elegida).** Único proveedor gratuito con edición real y el mismo
   modelo que FAST; API síncrona sencilla.
3. **BFL FLUX 3 Klein de pago** (~$0,01/imagen). Mejor encaje para QUALITY, pero exige tarjeta y
   una integración distinta; queda como siguiente paso si la calidad del 4B no basta.
4. **ModelScope Qwen-Image-Edit gratis.** Requiere cuenta de Alibaba con verificación real, es
   no comercial, asíncrono y desde China; no incluye el LoRA de ángulos. Descartado por ahora.
5. **Auto → nube.** Descartado: rompería la premisa local-first y sacaría imágenes del equipo sin
   una elección explícita.

## Decisión

1. **Preferencia explícita `cloud`**, nunca elegida por Auto. La UI la muestra como **«Nube»** con
   un aviso de privacidad, cuota y límite de referencia. Si no hay credenciales, la petición
   responde 409 `not_installed`; no cae al simulador.
2. **Provider** `CloudflareProvider` (`app/services/inference/cloudflare.py`) implementa
   `EditProvider`:
   - multipart a `/accounts/{id}/ai/run/@cf/black-forest-labs/flux-2-klein-4b`;
   - **reutiliza `resize_for_work`** para dejar la referencia por debajo de 512 px, conservando
     el tamaño de trabajo elegido para calcular la **salida** (256–1920, múltiplos de 16);
   - 4 pasos y `guidance` 1,0 fijos; `seed` se envía;
   - respuesta base64 JPEG → PNG con Pillow;
   - cancelación por sondeo mientras la petición está en vuelo;
   - reintento con espera en 5xx/timeout; 401/403 → `auth`, 429 → `quota`, 400 → `invalid_input`.
3. **Progreso honesto:** `ProgressReporter.running()` pasa el trabajo a `running` sin
   `step`/`total_steps`; la UI muestra «Editando» sin barra (nunca inventa pasos).
4. **Catálogo:** `flux2-klein-4b-cloudflare`, perfil FAST, `cloud=true`, `engine_spec` con 4 pasos
   y guidance 1,0 fijos, salida máxima 1920²; licencia BFL y notas de privacidad/cuota.
5. **Credenciales** por entorno. Con cuenta y token presentes, el motor aparece en el catálogo y
   se puede ocultar con `FLUX_STUDIO_CLOUDFLARE_PROVIDER_ENABLED=false`; la elección explícita
   `cloud` es el opt-in real. Se aceptan también `CLOUDFLARE_ACCOUNT_ID` y `CLOUDFLARE_API_TOKEN`
   sin prefijo (por ejemplo desde `local.env` en la raíz). Nunca se registran.
6. **Sin LoRA ni ángulos en la nube:** esas capacidades siguen siendo locales; la API responde 409
   con un mensaje claro.

## Consecuencias

- En este equipo la app pasa a ser «FAST en la nube»: útil y real, pero no sustituye QUALITY,
  LoRA ni el motor de ángulos.
- Las imágenes salen del equipo cuando se elige Nube. Cloudflare declara retención cero, pero es
  un cambio de privacidad que la UI avisa antes de editar.
- Dependencia de red, de la cuota diaria y de la licencia BFL. Auto sigue siendo local.
- **Filtros de contenido:** B-34 (2026-12-12) mostró que Cloudflare rechaza ediciones de personas
  reales (`content`), incluso en escenas de acción y de forma intermitente. La nube no es fiable
  para retratos o primeros planos; no se intenta eludir el filtro. La app lo muestra como error
  `content` con un mensaje accionable.
- El proveedor es la base para añadir BFL/QUALITY o ModelScope después sin tocar la cola.
- Tests sin red con `httpx.MockTransport`; verificado además con una llamada real desde la app
  (1200×800 → 1024×688, sin pasos inventados).
