# 0016 — Pronósticos NBA dentro de la app: composición determinista con Pillow

- **Estado:** Aceptado
- **Fecha:** 2026-12-13
- **Fase:** B-37 (fuera de fase: la fase activa es ninguna)

## Contexto

El plan del generador de pronósticos NBA (`/home/jajimenez/Escritorio/nba/PLAN_GENERADOR_PRONTICOS.md`)
nació como proyecto aparte: una imagen 768×431 por enfrentamiento, con fondo dividido en diagonal
con los colores de los dos equipos, sus logos y un marco limpio. La persona usuaria pidió que
formara parte de Flux Studio, con una imagen más grande y tres formatos (16:9, 1:1 y 3:5), logos
cargados desde `nba/Logos` y **sin persistencia** (descarga directa).

Piezas que ya existían en la app: Pillow como dependencia del backend (validación y miniaturas),
`FileStore` para archivos fuera de Git, endpoints REST bajo `/api/v1` con contratos Pydantic y
tipos TS generados, y una UI propia con tokens neutros. La composición no necesita ML: es
determinista y tarda décimas de segundo.

Los logos NBA son **marcas registradas** y el repositorio es público.

## Alternativas consideradas

1. **Mantenerlo como proyecto aparte** (`nba/`): rápido, pero fuera de la app y con su propia UI o
   línea de comandos. Descartado por petición explícita de la persona usuaria.
2. **Generar con un modelo de imagen** (FAST/QUALITY o nube): deforma logos y texto, gasta cuota y
   no es determinista. Descartado.
3. **Integrarlo en la app con Pillow (elegida)**: pantalla propia, render bajo demanda y descarga
   directa. Reutiliza la pila existente sin dependencias nuevas.
4. **Guardar los pronósticos en el Historial** junto a las ediciones: mezcla composiciones sin IA
   con ediciones reales y obliga a migración y limpieza. Descartado para la versión 1.

## Decisión

1. **Pantalla «Pronósticos»** (`/pronosticos`, en el riel): elegir equipo izquierdo y derecho,
   formato y descargar el PNG. Vista previa grande y regeneración automática al cambiar la
   selección; solo se listan los equipos con logo instalado.
2. **Renderizador determinista con Pillow** (`app/services/pronosticos/renderer.py`): fondo
   dividido en diagonal al 43,5–57,7 % del ancho —o con corte de **rayo** (tres tramos, como un
   relámpago) u **onda** en S (una curva suave, sin cerrarse)—, textura suave con ruido sembrado
   por la pareja, logos recortados al contenido y
   normalizados con contorno blanco tipo pegatina y sombra (dilatados en un lienzo ampliado, para
   que no se recorten) y marco negro con línea blanca interior. Los tamaños de salida son
   1920×1080 (16:9), 1080×1080 (1:1) y 1080×1800 (3:5); la geometría va en coordenadas relativas,
   así que los tres comparten diseño. Los logos usan el 72 % de su hueco en 16:9, el 85 % en 1:1 y
   el 100 % en 3:5. Los colores de fondo se pueden sustituir por `#RRGGBB`
   (`left_color`/`right_color`); si no se envían, el backend ajusta el contraste de parejas
   parecidas.
3. **Catálogo de 30 equipos en el backend** (`app/services/pronosticos/teams.json`): nombre,
   abreviatura, color de fondo y color alternativo para parejas de poco contraste. Los colores son
   editables y no se muestrean de los logos.
4. **Logos fuera de Git.** Los PNG normalizados viven en `storage/pronostico_logos/`
   (`FLUX_STUDIO_PRONOSTICO_LOGOS_DIR`). `scripts/sync_pronostico_logos.py` los copia desde
   `nba/assets/logos` (generados una vez con `nba/normalize_logos.py` y cairosvg). Un equipo sin
   logo se lista con `has_logo=false` y el render responde 409 `not_installed`; nunca se inventa
   un logo.
5. **Sin persistencia ni migración.** `POST /pronosticos/render` devuelve el PNG en la respuesta;
   el navegador lo muestra con un object URL y lo descarga desde el mismo blob. No se escribe en
   SQLite, en `assets/` ni en el Historial.
6. **API fina y tipada:** `GET /pronosticos/teams` (equipos y formatos), `GET /pronosticos/logos/{slug}`
   para los selectores y `POST /pronosticos/render`. Los schemas alimentan los tipos TS generados
   (ADR 0008).

## Consecuencias

- La función no depende de mflux/MLX ni de la memoria del equipo: funciona en cualquier plataforma
  donde arranque el backend, y es instantánea comparada con una edición.
- **Licencia:** los logos son marcas registradas; uso personal. Al no versionarse ni distribuirse
  con la app, el riesgo se limita al equipo local. Distribuir las imágenes o los logos exige
  revisar permisos.
- Sin historial no hay forma de recuperar un pronóstico descargado; si hace falta, el paso
  siguiente es una galería propia (no el Historial de ediciones).
- El lote completo (406 parejas con logo, 812 con local/visitante), el texto «VS»/fecha y los
  encabezados con escudo quedan fuera de esta versión (B-38).
- Tests sin red: catálogo, render de los tres formatos, determinismo, equipo desconocido, equipo
  sin logo, mismo equipo y formato inválido; en el frontend, store y pantalla con la API simulada.

## Actualización (B-38, 2026-12-16): lote con ZIP

Modo «Lote» en la pantalla: se marcan equipos y se generan **todas las parejas una vez** (A-B,
sin B-A: 29 equipos con logo = 406 imágenes) en el formato y corte elegidos, con los colores de
cada equipo. Es un hilo de fondo (`services/pronosticos/batch.py`) que escribe un ZIP temporal
(~0,3 s por imagen: unos 2 min para 406) y se sigue con sondeo; no usa la cola de trabajos ni el
Historial, para mantener «sin persistencia». Un lote a la vez; el ZIP se borra al descartarlo, al
empezar otro o al apagar la app. Alternativa descartada: encolarlo en `JobManager`, que traería
migración y mezcla con las ediciones de IA para una tarea de décimas de segundo. El texto «VS»,
la fecha y el escudo variable siguen fuera.

**Fondos degradados (2026-12-16):** opción `gradient` (por defecto apagada, así que las imágenes
anteriores no cambian). Cada lado pasa del color del equipo aclarado un 22 % arriba al mismo
color oscurecido un 40 % abajo, con la misma textura encima; vale para una pareja y para el lote.
Sin colores de fin propios por ahora: sale del color de cada lado.

**Texto central y ambas órdenes (2026-12-17):** texto libre opcional (hasta 3 líneas y 80
caracteres, p. ej. «VS» y una fecha) centrado sobre el corte y dibujado **encima de los logos**,
con contorno de contraste y sombra para leerse sobre cualquier color. Se ajusta con tamaño
(30–300 %), desplazamiento horizontal y vertical (±50 %) y color; si una línea no cabe, se encoge
hasta el 90 % del ancho. Tipografía: Impact (o Arial Black/Bold) del sistema macOS y, si no
existen, la de Pillow; no se incluye ninguna fuente en el repositorio. En el lote, el mismo texto
va en todas las imágenes. La opción `both_orders` genera también B-A (n·(n-1): 870 con los 30
equipos; hasta el 2026-12-17 eran 812, con los 29 que tenían logo) con nombres de archivo distintos. Sin dependencias
nuevas ni migración. Sigue fuera el escudo variable (B-31).
