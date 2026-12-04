# 0005 — Editor con motor simulado en el frontend y controles hechos a mano

- **Estado:** Aceptado; el punto 2 (simulador en el frontend) queda reemplazado por el ADR 0006
- **Fecha:** 2026-12-04
- **Fase:** 2

## Contexto

La Fase 2 pide el flujo completo del editor con un *provider* simulado. Sin embargo, la subida de archivos, los trabajos y el progreso por SSE pertenecen a la Fase 3, y los modelos reales llegan en las Fases 4 y 5.

También hay que decidir cómo construir el comparador antes/después y el zoom, ya que el ADR 0004 dejó abierta una posible librería *headless* para ellos.

## Decisión

1. **El motor simulado vive en el frontend** (`services/generation/mockEngine.ts`), detrás de la interfaz `GenerationEngine`.
   - El contrato reproduce el del plan (§5): los estados `queued`, `preparing`, `loading_model`, `running`, `saving` y los terminales; progreso por pasos solo si el motor lo da; y errores tipados (`not_installed`, `out_of_memory`, `license`, `invalid_input`, `inference`, `cancelled`).
   - En la Fase 3 se añade una implementación respaldada por `POST /generations` y SSE, y la interfaz de usuario no cambia.
2. **El simulador solo existe en desarrollo.** `getGenerationEngine()` comprueba `import.meta.env.DEV` directamente, de modo que el build de producción lo elimina por completo (verificado buscando sus textos en `dist/`). Se puede desactivar en desarrollo con `VITE_ENABLE_MOCK_ENGINE=false`. Sus resultados llevan la marca visible «Resultado simulado».
3. **Comparador y zoom hechos a mano.**
   - El comparador superpone dos imágenes y recorta la segunda con `clip-path`. Lo controla un `<input type="range">` nativo, así que funciona con ratón, táctil y teclado sin más código. Su tamaño se ajusta al de la imagen con *container queries*.
   - El zoom tiene dos modos: «Ajustar» y «100 %».
4. **Parámetros provisionales en el frontend** (`modules/editor/parameters.ts`): semilla, pasos y fidelidad a la instrucción. Los rangos y valores por defecto **no están verificados** para ningún modelo. Cuando haya motores reales, el backend publicará una especificación de parámetros por modelo y este archivo desaparecerá.

## Alternativas consideradas

- **Endpoint simulado en el backend ya en la Fase 2**: adelantaría trabajo de la Fase 3 (subida, jobs, SSE) sin poder hacerlo bien todavía.
- **Librería de comparador o zoom** (p. ej. *img-comparison-slider*, *panzoom*): el comparador son unas 40 líneas con accesibilidad nativa. Un zoom con arrastre y rueda sí justificaría una librería *headless*; se reconsiderará si hace falta.
- **Parámetros definidos ya en el backend**: obligaría a publicar valores sin verificar como si fueran contrato.

## Consecuencias

- La Fase 3 implementa `GenerationEngine` contra la API, y el editor no debería cambiar.
- Mientras no existan motores reales, el build de producción muestra el editor sin motor: el botón queda deshabilitado con el motivo.
- Pendiente: zoom con arrastre y rueda, y especificación de parámetros por modelo (Fases 4 y 5).
