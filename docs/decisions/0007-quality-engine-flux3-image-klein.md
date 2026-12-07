# 0007 — Motor QUALITY con FLUX 3 Image Klein (q4, mflux) y un único modelo residente

- **Estado:** Aceptado
- **Fecha:** 2026-12-05
- **Fase:** 5

## Contexto

El plan (§2, §7) preveía FLUX.1 Kontext [dev] como motor QUALITY. Al investigarlo apareció una alternativa más reciente de BFL con pesos abiertos: **FLUX 3 Image Klein** (2026-10-15). La persona usuaria decidió medir las dos en el M4 24 GB antes de elegir.

Ambas corren con mflux 0.24.0, que ya estaba instalado, usando los pesos pre-cuantizados a 4 bits de `mflux-community`, que se descargan sin gating. Benchmark de edición a 1024² ([`2026-12-05-quality.md`](../research/benchmarks/2026-12-05-quality.md)):

| | Kontext [dev] q4 | FLUX 3 Image Klein q4 |
|---|---|---|
| Pico MLX | 9,79 GB | 5,70 GB |
| Edición 1024² | 29 min (25 pasos) | 9,5 min (16 pasos) |
| Calidad (fixture de la bufanda) | buena, bufanda voluminosa | buena, más natural |
| Licencia | FLUX.1 [dev] NC | FLUX Kommunity v1.0 (salidas comerciales < 5 M$) |
| Referencias | 1 | hasta 10 |

Con el mismo fixture, el motor FAST (FLUX.2 Klein 4B) tarda 1 min 46 s y da una calidad parecida. Ese fixture no permite distinguir entre motores; la persona usuaria pospuso las pruebas intensivas al final de la fase (B-14).

## Decisión

1. **QUALITY = FLUX 3 Image Klein destilado**, pesos `mflux-community/flux-3-image-klein-mflux-q4` (revisión `79c0034`) en `models/flux-3-image-klein-mflux-q4`. Usa 16 pasos fijos y no tiene guidance.
2. **Salida limitada a ~1 MP**, la resolución medida. La referencia se reescala al tamaño de salida, porque mflux la codificaría hasta 4 MP y el tiempo crece con los tokens.
3. **Un solo modelo residente y un solo hilo de MLX.** Los motores reales comparten un `ResidentSlot`: cargar uno libera el otro (plan §2). Toda la carga, generación y liberación de MLX se hace en un único hilo, porque en MLX 0.32 los *streams* son por hilo (`There is no Stream(cpu, N) in current thread`, reproducido al alternar motores).
4. **Política Auto** (plan §2): Auto usa QUALITY si está instalado y cabe en memoria (memoria libre + lo que liberaría descargar FAST ≥ huella medida de QUALITY, 7,83 GB). Si no, usa FAST. Una elección explícita (`quality`/`fast`) nunca se sustituye por otro motor: si falta, la API responde 409.
5. **Base común** `mflux_engine.py` para los dos motores: carga diferida, progreso, cancelación, errores normalizados y liberación.

## Alternativas consideradas

- **FLUX.1 Kontext [dev] q4** — unas 3× más lento (29 min a 1024²), ~4 GB más de pico, licencia no comercial, una sola referencia, y mflux lo marca como «legacy». Descartado con datos.
- **Kontext o FLUX 3 sin cuantizar** — el transformer bf16 de Kontext (~24 GB) no cabe; FLUX 3 bf16 tiene un pico ajeno de 30,7 GB.
- **FLUX.2 [dev] (32B)** — demasiado grande para 24 GB.
- **Mantener FAST y QUALITY residentes a la vez** — sumarían ~16 GB de pico sin medir; el plan pide descargar uno antes de cargar el otro salvo que una prueba demuestre que es seguro.
- **`asyncio.to_thread` para MLX** — rompe con más de un motor (ver decisión 3).

## Consecuencias

- QUALITY tarda ~9,5 min a 1024² y ~1 min 50 s a 512². Como Auto prioriza QUALITY, **Auto pasa a ser lento**. La interfaz ya muestra el motor resuelto y el progreso por pasos; si en el uso real resulta molesto, se reabre la política (B-15).
- Cambiar de motor cuesta una recarga (menos de 10 s desde el SSD) y la memoria vuelve a 0 al liberar (medido).
- FLUX 3 prefiere instrucciones que describan la escena; su *prompt upsampler* oficial (18,8 GB) no se usa. Hay riesgo de reencuadres con instrucciones cortas ambiguas, aún sin probar (B-14).
- Licencia Kommunity: las salidas pueden usarse comercialmente por debajo de 5 M$, a condición de filtrar o revisar el contenido antes de distribuirlo (§2(e)). Uso personal sin distribución por ahora; si se distribuye, revisar (B-16).
- La vista previa de Auto en el frontend no conoce la memoria libre: si el backend cae a FAST por falta de memoria, la edición registra el motor real, pero el aviso previo decía QUALITY (B-15).
- Los pesos de Kontext q4 (9 GB) no los usa la app; borrados el 2026-12-06. El benchmark queda documentado en `docs/research/benchmarks/2026-12-05-quality.md`.
