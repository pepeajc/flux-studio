# Sistema de diseño

> Dirección visual y piezas de interfaz reutilizables. Decisión y alternativas: [ADR 0004](decisions/0004-neutral-ui-and-own-components.md).
> Los tokens viven en `frontend/src/assets/main.css`; este documento explica cómo usarlos.

## Principios

1. **La interfaz no tiene color propio.** Toda la interfaz usa grises neutros (R = G = B), como las herramientas de edición fotográfica, para no alterar cómo se juzga una imagen. El color se reserva para **estado** (éxito, aviso, error) y **selección** (acento).
2. **Herramienta, no web.** El riel y la barra superior son fijos y solo hace scroll el área de contenido. La densidad es compacta y el contenido va alineado a la izquierda.
3. **Elevación por tono, sin sombras.** Las capas, de fondo a superficie: `canvas` → `panel` → `raised` → `line`.
4. **Un solo elemento llamativo por pantalla.** En Ajustes es el medidor de memoria unificada; el resto de la pantalla queda sobrio.
5. **Honestidad en los datos.** Lo desconocido se muestra como «Pendiente de verificar», nunca como un guion ni con un valor inventado. Los porcentajes solo se muestran si los da el backend.

## Tokens

| Grupo | Tokens | Notas |
|---|---|---|
| Superficies | `--color-canvas`, `--color-panel`, `--color-raised`, `--color-line` | Oscuro por defecto; claro con `prefers-color-scheme: light` |
| Texto | `--color-text`, `--color-text-muted` | |
| Estado | `--color-accent` (selección, foco), `--color-success`, `--color-warning`, `--color-danger` | `--color-accent-contrast` para texto sobre acento |
| Espaciado | `--space-1` … `--space-8` | Base de 4 px |
| Radios | `--radius-control` (4 px), `--radius-panel` (6 px) | El radio depende de la jerarquía, no es uno solo para todo |
| Tipografía | `--font-sans` (la del sistema, SF Pro en macOS), `--font-mono`, `--text-xs` … `--text-display` | Escala compacta; `.tabular` para cifras |
| Layout | `--rail-width`, `--topbar-height`, `--content-max` | |

Reglas:

- Nada de colores, tamaños ni espaciados sueltos en los componentes; usa siempre un token.
- Sin etiquetas en mayúsculas, sin numeraciones decorativas y sin gradientes de adorno.
- Foco visible (`:focus-visible` con el acento) y `prefers-reduced-motion` respetado de forma global.

## Componentes (`frontend/src/components/`)

| Componente | Uso |
|---|---|
| `ui/UiButton` | Botones; variantes `default`, `primary` (una por pantalla como mucho) y `ghost` |
| `ui/UiBadge` | Estados cortos; tonos `neutral`, `accent`, `success`, `warning` y `danger`; `dot` para estados en vivo |
| `ui/UiSegmented` | Elección exclusiva entre pocas opciones (motor, vista, zoom); es un grupo de radios nativo, con flechas de teclado |
| `ui/UiPanel` | Sección con título, descripción y acciones opcionales |
| `ui/AsyncState` | **Obligatorio** para datos remotos: carga, error con «Reintentar», vacío y éxito (el slot recibe `data`) |
| `layout/AppRail` | Navegación principal |
| `layout/EngineStatus` | Estado del motor en la barra superior: API, después el modelo cargado; enlaza a Modelos |
| `layout/AppIcon` | Iconos de línea de 20 px, sin librería |

Componentes de funcionalidad en `frontend/src/modules/<feature>/` (p. ej. `models/ModelEntry`, `system/MemoryMeter`, `editor/BeforeAfter`).

## Editor

Layout del plan (§8): lienzo en el centro, controles a la derecha (20 rem) y estado del trabajo abajo. La ruta usa `meta.fullBleed`: sin margen interior y cada panel gestiona su propio scroll.

- **Lienzo:** fondo `canvas`, sin marco; la imagen manda. Barra con Vista (Original, Resultado, Comparar), Zoom (Ajustar, 100 %) y tamaño real en px.
- **Comparador:** mide exactamente lo que la imagen (*container queries*). Original a la izquierda y resultado a la derecha, con etiquetas sobre la imagen. Divisoria blanca; con foco de teclado, en color de acento.
- **Botón principal:** «Editar imagen», el único `primary` de la pantalla junto con «Descargar resultado» cuando hay resultado. Si está deshabilitado, debajo se explica siempre el motivo.
- **Avisos** (motor simulado, parámetros ignorados): bloque con borde izquierdo `warning`, no modal.

## Historial

- **Hoja de contactos:** cuadrícula de marcos 4:3 con la imagen ajustada sobre el tono `panel`, sin sombras ni tarjetas; el marco solo se perfila al pasar el ratón. Si no hay resultado, se muestra el original al 45 % de opacidad.
- Debajo: la instrucción (2 líneas como máximo), la fecha, el estado (Completada, Falló, Interrumpida, Cancelada, En curso) y «Simulado» cuando lo es.
- **Detalle:** el comparador a la izquierda (mismo componente que en el editor) y el panel de datos a la derecha; por debajo de 960 px se apilan. La descarga va al final de los datos.

## Pronósticos

- Vista previa a la izquierda ocupando el alto disponible y controles a la derecha (19 rem); por debajo de 960 px se apilan.
- Los colores de los equipos son el **contenido**, no el cromo: la interfaz sigue siendo gris y el único `primary` es «Descargar PNG».
- Selectores de formato (16:9, 1:1, 3:5) y de corte (Diagonal, Rayo, Onda); dos selectores de color nativos para el fondo, con «Restablecer colores».
- Los selectores muestran el logo del equipo seleccionado; los equipos sin logo no aparecen.
- La vista previa se escala para encajar en el panel en los tres formatos (el 3:5 vertical también); no se muestra al tamaño de exportación.
- Sin progreso inventado: mientras se compone, la imagen anterior queda atenuada con un indicador discreto en el pie.

## Textos

- Español, en minúsculas salvo la primera letra, voz activa y sin relleno. Los botones dicen lo que hacen: «Comprobar ahora», «Reintentar».
- Los errores explican qué pasó y cómo arreglarlo (p. ej. «Arranca el backend con `make dev`»), sin disculpas.
- Los estados vacíos invitan a actuar o explican qué aparecerá ahí.
- Los perfiles conservan su nombre de producto: Quality, Fast y Training.
