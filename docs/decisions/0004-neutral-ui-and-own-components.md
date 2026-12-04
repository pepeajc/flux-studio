# 0004 — Interfaz en gris neutro y componentes propios, sin librería de UI

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Fase:** 1

## Contexto

La Fase 1 pide un sistema de diseño básico. Es una herramienta de edición de imágenes, solo para macOS y sin conexión. El plan pide expresamente no añadir librerías de UI sin una necesidad demostrada (§11, Tarea 3).

## Decisión

- **Paleta neutra (R = G = B)** con color solo para estado y selección, y tema oscuro por defecto. Es la práctica de las herramientas de edición fotográfica: una interfaz con color sesga la percepción del color de la imagen.
- **Tipografía del sistema** (SF Pro): aspecto nativo, sin dependencias ni descargas y funciona sin conexión.
- **Componentes propios mínimos** (`UiButton`, `UiBadge`, `UiPanel`, `AsyncState`) sobre tokens CSS. No se usa ninguna librería de componentes ni de iconos.
- Layout de herramienta: el riel y la barra superior son fijos y solo hace scroll el contenido.

Detalle en [design.md](../design.md).

## Alternativas consideradas

- **Librería de componentes** (PrimeVue, Vuetify, Naive UI…): resuelve mucho, pero impone su estética, pesa bastante y hoy no hace falta. Se puede reconsiderar si el editor (Fase 2) necesita controles complejos (sliders, comparador, zoom).
- **Tailwind**: añade tooling y una segunda forma de expresar tokens; los tokens CSS bastan a este tamaño.
- **Fuente propia** (Inter, IBM Plex…): exige empaquetarla para funcionar sin conexión y no aporta frente a la fuente nativa en una app solo para macOS.

## Consecuencias

- Cada control nuevo se construye a mano, sobre tokens. Si la Fase 2 exige controles complejos, se evaluará una librería *headless* (sin estilos) antes que una con estética propia, con un ADR.
- El modo claro existe, pero es secundario; revisar su contraste si se usa de verdad.
