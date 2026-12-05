# Flux Studio — Plan técnico de producto e implementación

**Versión:** 1.0  
**Fecha:** 3 de diciembre de 2026  
**Equipo objetivo inicial:** Apple Silicon M4, 24 GB de memoria unificada  
**Objetivo:** aplicación local para editar imágenes con modelos FLUX y, en una fase posterior, preparar datasets y entrenar adaptadores LoRA.

---

## 1. Visión y alcance

Flux Studio será una aplicación local con interfaz web. El usuario podrá cargar una imagen, escribir una instrucción, seleccionar un motor de edición, ejecutar la tarea, comparar el resultado con el original y guardar el historial.

La aplicación separará claramente:

- **Frontend:** experiencia de usuario y gestión del estado de la interfaz.
- **Backend:** API, trabajos asíncronos, gestión de modelos, inferencia y almacenamiento.
- **Modelos:** pesos y adaptadores descargados localmente; nunca dentro del repositorio Git.
- **Datos:** imágenes, resultados, datasets, metadatos y base de datos.

### Decisiones de producto

| Decisión | Valor |
|---|---|
| Nombre | Flux Studio |
| Plataforma inicial | macOS local |
| Hardware de referencia | Apple M4, 24 GB unificada |
| Frontend | Vue 3 + TypeScript + Vite |
| Estado | Pinia |
| Navegación | Vue Router |
| Backend | Python + FastAPI |
| Persistencia | SQLite + filesystem |
| Comunicación | REST + Server-Sent Events (SSE) para progreso |
| Modelo predeterminado | Auto |
| Prioridad | Calidad |
| Entrenamiento previsto | LoRA |

## 2. Estrategia de modelos

La aplicación tendrá un registro de modelos y una interfaz común para los motores. No se debe acoplar la lógica del frontend a una arquitectura concreta.

### Perfiles iniciales

1. **QUALITY — FLUX.1 Kontext [dev]**
   - > **Actualización (2026-12-05, ADR 0007):** tras medir en el M4, QUALITY usa **FLUX 3 Image Klein** (q4, mflux). Kontext [dev] se evaluó y se descartó (unas 3× más lento, más memoria y licencia no comercial).
   - Motor prioritario para edición guiada por instrucciones.
   - Investigar ejecución viable en Apple Silicon: compatibilidad real, cuantización disponible, memoria máxima y calidad.
   - No asumir que una cuantización o implementación de terceros es compatible hasta probarla.

2. **FAST — FLUX.2 Klein 4B**
   - Alternativa más ligera para iteración y edición rápida.
   - Verificar la variante exacta, capacidades de edición, requisitos y licencia antes de integrarla.

3. **TRAINING — modelo base compatible con LoRA**
   - Mantener separado el modelo de inferencia del modelo elegido para entrenamiento.
   - Investigar y validar por separado el soporte LoRA de cada arquitectura.
   - No asumir que una LoRA entrenada para Kontext funciona en Klein, ni a la inversa.

### Política del selector Auto

- Priorizar QUALITY, porque la preferencia del producto es calidad.
- Consultar compatibilidad del modelo, disponibilidad de pesos, backend de ejecución y memoria estimada.
- Si el modelo prioritario no puede cargarse con seguridad, ofrecer FAST como alternativa.
- Explicar al usuario por qué se ha elegido el motor y permitir cambiarlo manualmente.
- No cambiar de modelo silenciosamente si ello puede alterar el resultado.
- Cargar un modelo bajo demanda y descargar el anterior antes de cargar otro, salvo que pruebas futuras demuestren que mantener ambos es seguro.

### Nota sobre Apple Silicon

Los 24 GB son memoria unificada compartida por macOS, aplicaciones y modelo. La viabilidad depende de resolución, dtype, cuantización, implementación, componentes cargados y memoria libre. La aplicación debe medir recursos y mostrar errores accionables; no debe prometer que Kontext funcionará a resolución o velocidad determinadas antes de hacer benchmarks en el equipo real.

Evaluar dos rutas técnicas:

- PyTorch + Diffusers + MPS.
- MLX o implementaciones optimizadas para Apple Silicon, solo si existe soporte mantenido para el modelo y las operaciones necesarias.

Elegir por resultados reproducibles, no por preferencia teórica.

## 3. Arquitectura lógica

```text
Vue 3 + TypeScript
  ├── Editor
  ├── Model Manager
  ├── History
  ├── Dataset Manager (fase posterior)
  ├── LoRA Studio (fase posterior)
  └── Settings
        │ REST + SSE
        ▼
FastAPI
  ├── API routers
  ├── Job Manager
  ├── Model Registry / Model Manager
  ├── Inference Service
  ├── Training Service (fase posterior)
  ├── Storage Service
  └── Resource Monitor
        │
        ├── QUALITY: Kontext provider
        ├── FAST: Klein provider
        └── TRAINING: provider compatible con LoRA

SQLite + filesystem local
```

### Principios

- Monolito modular inicialmente; no microservicios.
- Una sola cola de trabajos local y un solo trabajo pesado de modelo a la vez en la primera versión.
- El proceso de inferencia no debe bloquear el event loop de FastAPI.
- Frontend independiente de los nombres y detalles internos de los modelos.
- Contratos API tipados y versionados bajo `/api/v1`.
- Rutas de almacenamiento configurables; los pesos no se guardan en SQLite.
- Errores, logs y estados de trabajo visibles para el usuario.

## 4. Estructura del repositorio

```text
flux-studio/
├── frontend/
│   ├── src/
│   │   ├── app/                 # bootstrap, providers y configuración
│   │   ├── components/          # componentes compartidos
│   │   ├── modules/
│   │   │   ├── editor/
│   │   │   ├── models/
│   │   │   ├── history/
│   │   │   ├── datasets/        # fase posterior
│   │   │   └── training/        # fase posterior
│   │   ├── layouts/
│   │   ├── router/
│   │   ├── stores/
│   │   ├── services/            # cliente API y SSE
│   │   ├── styles/
│   │   ├── types/
│   │   └── views/
│   ├── tests/
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/v1/
│   │   ├── core/                # config, logging, errores
│   │   ├── domain/              # entidades y contratos
│   │   ├── schemas/             # modelos Pydantic
│   │   ├── services/
│   │   │   ├── inference/
│   │   │   ├── models/
│   │   │   ├── storage/
│   │   │   └── training/        # fase posterior
│   │   ├── workers/
│   │   └── main.py
│   ├── tests/
│   └── pyproject.toml
├── storage/                     # datos runtime; ignorado por Git
│   ├── inputs/
│   ├── outputs/
│   ├── thumbnails/
│   └── datasets/
├── models/                      # pesos y LoRAs; ignorado por Git
├── scripts/
├── docs/
├── .env.example
├── .gitignore
└── README.md
```

No crear todas las carpetas vacías por adelantado si no se usan. Introducir cada módulo al implementar su fase.

## 5. Contratos iniciales de API

Prefijo: `/api/v1`.

| Método | Ruta | Uso |
|---|---|---|
| GET | `/health` | Estado del backend |
| GET | `/system/resources` | Memoria disponible y plataforma |
| GET | `/models` | Modelos registrados y estado |
| POST | `/models/{model_id}/load` | Solicitar carga de modelo |
| POST | `/models/unload` | Descargar modelo activo |
| GET | `/models/active` | Modelo activo |
| POST | `/generations` | Crear trabajo de edición |
| GET | `/jobs/{job_id}` | Estado y resultado de trabajo |
| GET | `/jobs/{job_id}/events` | Progreso por SSE |
| POST | `/jobs/{job_id}/cancel` | Solicitar cancelación, si el motor lo permite |
| GET | `/history` | Historial paginado |
| GET | `/history/{generation_id}` | Detalle de una generación |

### Creación de generación

`POST /api/v1/generations` recibirá `multipart/form-data` o una referencia a una imagen ya subida. Campos previstos:

- `image`: imagen de entrada.
- `prompt`: instrucción de edición.
- `model_preference`: `auto`, `quality` o `fast`.
- `parameters`: parámetros admitidos por el provider, validados en backend.

Respuesta inicial: `job_id`, `status` y URL de consulta. La respuesta final incluirá identificadores de imagen, modelo realmente utilizado, parámetros, duración y errores si los hubiera.

### Estados de trabajo

`queued`, `preparing`, `loading_model`, `running`, `saving`, `completed`, `failed`, `cancelled`.

Los estados terminales son `completed`, `failed` y `cancelled`.

## 6. Modelo de datos inicial

SQLite para metadatos; filesystem para binarios.

- **ModelDefinition:** id, nombre, familia, perfil, variante, origen, licencia, capacidades, requisitos conocidos.
- **ModelRuntime:** model_id, estado, backend, dtype/quantization, memoria estimada y fecha de última carga.
- **Job:** id, tipo, estado, progreso, mensaje, timestamps y error normalizado.
- **Generation:** id, job_id, input_asset_id, output_asset_id, prompt, model_id, parámetros, duración y fecha.
- **Asset:** id, tipo, ruta relativa, mime type, tamaño, dimensiones, hash y fecha.

Dataset, TrainingRun y LoRAAdapter se incorporarán en la fase de entrenamiento, no en el MVP.

## 7. Plan de implementación por fases

### Fase 0 — Base de desarrollo

- Crear monorepo y repositorio Git.
- Crear Vue con Vite, TypeScript, Router, Pinia, Vitest, ESLint y Prettier.
- Crear backend FastAPI con configuración y endpoint health.
- Configurar CORS solo para el origen local de desarrollo.
- Crear scripts de desarrollo y documentación de instalación.

**Aceptación:** frontend y backend arrancan por separado; Vue puede consultar `/health`; tests básicos pasan.

### Fase 1 — Shell de producto y contratos

- Definir navegación: Editor, History, Models y Settings.
- Crear sistema de diseño básico y layout responsive de escritorio.
- Implementar cliente API tipado.
- Definir tipos frontend alineados con schemas Pydantic.
- Implementar pantalla de estado del sistema y modelos.

**Aceptación:** navegación funcional, estados loading/error/empty y comunicación real con API.

### Fase 2 — Editor sin IA (vertical slice)

- Carga y validación de imagen.
- Preview de imagen original.
- Campo de prompt.
- Selector Auto/Quality/Fast.
- Panel de parámetros comunes y avanzados.
- Comparador original/resultado con resultado simulado solo durante desarrollo.
- Descarga del resultado.

**Aceptación:** flujo completo de interfaz usando un provider mock; tests de componentes y servicios.

### Fase 3 — Backend de trabajos y almacenamiento

- Subida segura de archivos, límites de tamaño y validación MIME/formato.
- Almacenamiento local y thumbnails.
- Job Manager asíncrono.
- SSE para progreso.
- SQLite y persistencia de historial.
- Recuperación de trabajos incompletos al reiniciar, con política explícita.

**Aceptación:** el usuario puede crear un trabajo mock, ver progreso, consultar resultado y encontrarlo en historial tras reiniciar.

### Fase 4 — Motor FAST

- Verificar la variante exacta de FLUX.2 Klein 4B y sus capacidades de edición.
- Verificar licencia y condiciones de uso.
- Probar compatibilidad de PyTorch/MPS y/o MLX en el M4.
- Descargar pesos fuera del repositorio.
- Implementar provider con carga diferida, inferencia, liberación y errores normalizados.
- Medir memoria, tiempo y calidad con un conjunto fijo de imágenes/prompts.

**Aceptación:** una edición real completa en el equipo objetivo, repetible y documentada.

### Fase 5 — Motor QUALITY

- Verificar acceso y licencia de FLUX.1 Kontext [dev].
- Investigar implementación compatible con Apple Silicon.
- Probar cuantización/offloading disponibles y sus limitaciones.
- Medir memoria máxima, tiempo, resolución y calidad.
- Implementar provider Kontext.
- Conectar política Auto con detección de capacidad y fallback explicable.

**Aceptación:** ejecución real estable dentro de límites documentados; si no es viable, Auto informa y ofrece FAST sin bloquear la aplicación.

### Fase 6 — LoRA Studio

- Investigar herramientas y recetas vigentes compatibles con la arquitectura elegida.
- Crear gestor de datasets: imágenes, captions, etiquetas, validación y splits.
- Definir TrainingRun, configuración, logs y checkpoints.
- Ejecutar primero una prueba pequeña con un modelo base y una LoRA compatibles.
- Registrar arquitectura y revisión exacta del modelo base en cada adaptador.
- No prometer entrenamiento local en M4 hasta completar benchmark de memoria y tiempo.

**Aceptación:** dataset reproducible, entrenamiento de prueba completado y adaptador aplicado únicamente al modelo compatible.

## 8. Diseño de interfaz

Dirección visual: herramienta profesional de edición, no panel técnico de nodos.

### Editor principal

- Barra superior: nombre del proyecto, estado del motor y ajustes.
- Panel central: imagen, zoom y comparador antes/después.
- Panel lateral: prompt, selector de motor, parámetros y botón de ejecutar.
- Pie o panel inferior: trabajos recientes y estado de generación.

### Principios UX

- Mostrar siempre qué modelo se va a utilizar; en Auto, mostrar el modelo resuelto antes o durante la ejecución.
- Mostrar progreso real cuando el motor lo proporcione; no inventar porcentajes.
- Diferenciar errores de memoria, modelo no instalado, licencia/acceso y fallo de inferencia.
- Mantener prompt y ajustes al cambiar de modelo, pero mostrar qué parámetros no son compatibles.
- No bloquear la navegación mientras se ejecuta un trabajo.

## 9. Calidad, seguridad y mantenimiento

- TypeScript estricto y Python con type hints.
- Validación Pydantic en API.
- Tests unitarios para selección de modelo, estados de jobs y almacenamiento.
- Tests de integración para upload, generación mock e historial.
- No exponer la API a la red local por defecto; escuchar en localhost.
- Validar nombres y rutas de archivo; nunca aceptar rutas arbitrarias del cliente.
- Limitar tamaño, formato y número de imágenes.
- No registrar prompts o rutas privadas innecesariamente.
- Mantener `.env`, modelos, outputs, datasets y base de datos fuera de Git.
- Documentar licencias de pesos, código y adaptadores.

## 10. Criterios de terminado del MVP

El MVP se considera terminado cuando:

1. La aplicación arranca localmente con instrucciones reproducibles.
2. Vue se comunica con FastAPI.
3. Se puede cargar una imagen y escribir un prompt.
4. Se puede elegir Auto, Quality o Fast.
5. Se puede ejecutar al menos un modelo real compatible con el M4, o recibir un diagnóstico claro si no está disponible.
6. Se ve el progreso y el resultado.
7. Se puede comparar y descargar el resultado.
8. El historial persiste después de reiniciar.
9. La memoria y el modelo activo son visibles.
10. Tests y documentación cubren el flujo principal.

---

# 11. Primera sesión: instrucciones para el IDE

Ejecutar las tareas en orden. No implementar todas las fases de golpe.

## Tarea 1 — Inspeccionar el entorno

Antes de instalar dependencias, comprobar versiones de macOS, Node, npm, Python y Git. Comprobar que el directorio de trabajo está vacío o identificar archivos existentes para no sobrescribirlos.

## Tarea 2 — Crear el frontend

Desde la raíz del proyecto:

```bash
npm create vue@latest frontend
```

Seleccionar:

- TypeScript: Yes
- JSX: No
- Vue Router: Yes
- Pinia: Yes
- Vitest: Yes
- End-to-End Testing: No por ahora
- ESLint: Yes
- Prettier: Yes

Después:

```bash
cd frontend
npm install
npm run dev
```

## Tarea 3 — Verificar frontend

- Confirmar que Vite arranca y se abre la aplicación.
- Ejecutar tests y lint.
- Revisar la estructura generada antes de reorganizarla.
- No añadir todavía librerías UI, gráficas o de edición de imágenes sin necesidad demostrada.

## Tarea 4 — Crear backend mínimo

- Crear entorno virtual Python en `backend/.venv`.
- Crear proyecto FastAPI con `pyproject.toml`.
- Añadir `/api/v1/health`.
- Configurar CORS para `http://localhost:5173` solo en desarrollo.
- Añadir test del endpoint health.
- Documentar comandos de arranque.

## Tarea 5 — Primera integración

- Añadir variable `VITE_API_BASE_URL` en frontend.
- Crear `services/api.ts`.
- Consultar `/api/v1/health` desde una vista de diagnóstico.
- Mostrar estados de conexión.

**No descargar todavía modelos FLUX ni instalar PyTorch.** Primero validar la aplicación y la API. La instalación de ML debe hacerse en una fase aislada, porque las versiones y los requisitos de macOS/MPS pueden condicionar las dependencias.

## Instrucción general para el agente de código

Trabaja fase por fase. Antes de modificar archivos, inspecciona el repositorio y resume el plan inmediato. Haz cambios pequeños, ejecuta tests/lint relevantes y comunica archivos modificados, comandos ejecutados, resultados y bloqueos. No inventes compatibilidad de modelos, cifras de memoria ni benchmarks: verifica la documentación oficial y prueba en el Apple M4 objetivo. No avances a la siguiente fase sin confirmar los criterios de aceptación de la actual.
