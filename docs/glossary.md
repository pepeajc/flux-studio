# Glosario

Vocabulario común para código, UI y documentación. Usa estos nombres; si necesitas uno nuevo, añádelo aquí.

| Término | Significado |
|---|---|
| **Perfil** | Rol de un modelo en el producto: `QUALITY`, `FAST`, `TRAINING` o `ANGLES`. El frontend trabaja con perfiles, no con nombres de modelo. |
| **QUALITY** | Perfil prioritario para edición por instrucciones. Motor: FLUX 3 Image Klein q4 (ADR 0007); FLUX.1 Kontext [dev] se evaluó y se descartó. |
| **FAST** | Perfil ligero para iterar. Motor: FLUX.2 Klein 4B destilado (Apache 2.0, verificado en la Fase 4). |
| **TRAINING** | Modelo base para entrenar LoRAs; separado de los de inferencia. Hoy es FLUX.2 Klein Base 4B, que en el editor solo se usa para aplicar los adaptadores entrenados sobre él (ADR 0011). |
| **ANGLES** | Perfil del motor de cambio de ángulo de cámara: Qwen-Image-Edit-2511 con Lightning y el LoRA de ángulos de fal (ADR 0013). Solo se elige a mano (nunca Auto), con uno de 8 **ángulos predefinidos** (45° a izquierda o derecha, 30° desde abajo o desde arriba, 60° desde arriba y tres combinados); no usa la instrucción ni admite LoRA propios. ~13 min por edición en el M4. |
| **Auto** | Preferencia de motor que resuelve el backend: prioriza QUALITY, cae a FAST de forma explicada, nunca en silencio. |
| **Model preference** | Lo que pide el usuario: `auto`, `quality`, `fast`, `angles` o `cloud`. Distinto del modelo realmente usado. |
| **Nube** | Preferencia explícita que ejecuta FAST en Cloudflare Workers AI (ADR 0015). Nunca la elige Auto; la imagen sale del equipo y no admite LoRA ni ángulos. |
| **Provider** | Implementación concreta de un motor (carga, inferencia, liberación) detrás de una interfaz común. |
| **Model Registry** | Catálogo de `ModelDefinition` con capacidades, requisitos y licencia. |
| **ModelDefinition / ModelRuntime** | Descripción estática de un modelo / su estado en ejecución (cargado, backend, dtype, memoria). |
| **Verificación** | `unverified` / `verified`: si los datos de un modelo (licencia, origen, memoria, capacidades) se comprobaron en fuentes oficiales y en el M4. Lo no verificado es `null` y en la interfaz se muestra «Pendiente de verificar». |
| **Estado de runtime** | Estado de un modelo en este equipo: `not_installed`, `available`, `loading`, `loaded` o `error`. |
| **Uso previsto** (`target_capabilities`) | Para qué pretende el producto usar un modelo; solo queda confirmado cuando está verificado. |
| **Memoria unificada** | En Apple Silicon, RAM compartida por CPU, GPU, macOS, aplicaciones y modelo. «Disponible» = estimación de psutil de lo utilizable sin swap. |
| **Motor simulado** | Provider de solo desarrollo del backend (`MockProvider`) que recorre los estados reales de un trabajo y devuelve la imagen marcada como «Resultado simulado». |
| **GenerationEngine** | Interfaz del frontend para ejecutar una edición; su implementación es `apiEngine` (API + SSE). |
| **EditProvider** | Interfaz del backend que implementa cada motor: simulado, Klein (FAST) y FLUX 3 Image Klein (QUALITY). |
| **Slot residente** | `ResidentSlot`: garantiza que solo un motor real tenga los pesos en memoria y que todo el trabajo de MLX vaya por un único hilo. |
| **Interrumpida** (`interrupted`) | Edición que estaba en curso cuando se paró el backend. No se relanza sola (ADR 0006). |
| **Miniatura** | WebP de 384 px como máximo, generado para la entrada y el resultado; se usa en el Historial. |
| **Instrucción** (*prompt*) | Texto que describe el cambio que se quiere en la imagen. |
| **Tamaño de trabajo** | Lado mayor máximo de la copia reducida que recibe el motor (ADR 0014). El original se guarda intacto y la copia nunca se amplía; «Automático» usa los megapíxeles del motor. |
| **Semilla** (*seed*) | Número que fija la aleatoriedad: con la misma semilla, instrucción y motor se repite el resultado. |
| **Job** | Trabajo asíncrono con estado y progreso (`queued` → … → `completed`/`failed`/`cancelled`). |
| **Generation** | Resultado de una edición: entrada, salida, prompt, modelo usado, parámetros, duración. |
| **Asset** | Archivo gestionado por la app (imagen de entrada, salida, thumbnail) con hash y metadatos. |
| **Dataset** | Colección de imágenes con captions para entrenar un LoRA. Modos: `txt2img` (imagen + caption) y `edit` (contexto + objetivo + instrucción como caption). Sus imágenes son assets `input`. |
| **DatasetItem** | Un elemento de un dataset: imagen objetivo, caption y (en modo edición) imagen de contexto. |
| **Export (layout de mflux)** | Copia derivada del dataset en `storage/dataset_exports/{id}/` con el formato que espera `mflux-train` (`NN.txt + NN.png|jpg` en txt2img; `NN_in.txt + NN_in.png + NN_out.png` en edición). Se reconstruye al exportar y se borra con el dataset. |
| **LoRA / adaptador** | Pesos de ajuste ligados a una arquitectura y revisión exacta de modelo base. |
| **Intensidad (LoRA)** | Factor con el que se aplica un adaptador a una edición (`scale`, de 0 a 2): 1 = tal como se entrenó, 0 = sin efecto. mflux la fusiona en los pesos al cargar, así que cambiarla recarga el motor. |
| **Trainable base** | Modelo base que `mflux-train` puede ajustar: `flux2-klein-4b` (destilado, solo txt2img) y `flux2-klein-base-4b` (txt2img + edición). Cada uno publica su repositorio y revisión de HF verificados. |
| **TrainingRun** | Un lanzamiento de `mflux-train`: receta (config JSON), dataset, base con revisión y el Job que sigue su progreso. Un run reanudado es un run nuevo con la misma receta. |
| **Checkpoint** | Zip reanudable que mflux escribe cada `save_frequency` pasos (y al cancelar): adaptador + optimizador + iterador + pérdidas. El último de un run permite `resume`. |
| **Recipe** | Los hiperparámetros del run (rank, learning rate, épocas, batch, resolución…) materializados en el `config.json` que se guarda con el run y viaja dentro de sus checkpoints. |
| **MPS / MLX** | Backends de ejecución en Apple Silicon: PyTorch Metal Performance Shaders / framework de Apple. |
| **Pronóstico** (*matchup*) | Imagen de un enfrentamiento NBA: fondo dividido en diagonal con los colores de los dos equipos, sus logos y marco. Se compone con Pillow, sin IA, en 16:9, 1:1 o 3:5; no se guarda (B-37, ADR 0016). |
| **Logo normalizado** | PNG del equipo recortado al contenido, sin fondo y centrado en 1024×1024. Vive fuera de Git en `storage/pronostico_logos/`; sin él, el equipo se lista pero no se puede generar. |
| **Mapa de degradado** | Efecto de color que recolorea una foto según su brillantez con una paleta de paradas (sombras → luces) y la mezcla con el original según una intensidad. Se calcula con Pillow, sin IA y sin guardar nada (B-29, ADR 0017). |
| **Paleta (de efecto)** | Conjunto ordenado de colores del mapa de degradado: una de las seis predefinidas o tres colores propios (sombras, medios y luces). |
| **Foco (de luz)** | Resplandor blanco suave en modo Superponer que se coloca sobre una foto con efecto. Por defecto va en la cara del personaje principal, detectada con Apple Vision, y se puede mover con un clic (B-29, ADR 0018). |
| **Preset (de edición)** | Combinación guardada con nombre de ángulo y/o efecto de color (paleta, intensidad, focos, proteger al jugador) que se aplica igual a todas las imágenes de un lote. No confundir con *Recipe* (hiperparámetros de entrenamiento) (B-40, ADR 0019). |
| **Lote** (*batch*) | Grupo de imágenes que llega de ContentCreator con un preset y una `external_ref` por imagen; cada imagen es un trabajo de la cola y su resultado se guarda como asset (B-40, ADR 0019). No es el lote de pronósticos (ADR 0016), que vive en memoria. |
| **Retoque** (*rerun*) | Volver a procesar una imagen de un lote, con el preset o con un ángulo/efecto solo para ella (`override`); el resultado nuevo sustituye al anterior. |
