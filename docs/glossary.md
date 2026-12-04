# Glosario

Vocabulario común para código, UI y documentación. Usa estos nombres; si necesitas uno nuevo, añádelo aquí.

| Término | Significado |
|---|---|
| **Perfil** | Rol de un modelo en el producto: `QUALITY`, `FAST` o `TRAINING`. El frontend trabaja con perfiles, no con nombres de modelo. |
| **QUALITY** | Perfil prioritario para edición por instrucciones. Candidato: FLUX.1 Kontext [dev] (pendiente de verificar en M4). |
| **FAST** | Perfil ligero para iterar. Candidato: FLUX.2 Klein 4B (variante y licencia pendientes de verificar). |
| **TRAINING** | Modelo base para entrenar LoRAs; separado de los de inferencia. |
| **Auto** | Preferencia de motor que resuelve el backend: prioriza QUALITY, cae a FAST de forma explicada, nunca en silencio. |
| **Model preference** | Lo que pide el usuario: `auto`, `quality` o `fast`. Distinto del modelo realmente usado. |
| **Provider** | Implementación concreta de un motor (carga, inferencia, liberación) detrás de una interfaz común. |
| **Model Registry** | Catálogo de `ModelDefinition` con capacidades, requisitos y licencia. |
| **ModelDefinition / ModelRuntime** | Descripción estática de un modelo / su estado en ejecución (cargado, backend, dtype, memoria). |
| **Verificación** | `unverified` / `verified`: si los datos de un modelo (licencia, origen, memoria, capacidades) se comprobaron en fuentes oficiales y en el M4. Lo no verificado es `null` y en la interfaz se muestra «Pendiente de verificar». |
| **Estado de runtime** | Estado de un modelo en este equipo: `not_installed`, `available`, `loading`, `loaded` o `error`. |
| **Uso previsto** (`target_capabilities`) | Para qué pretende el producto usar un modelo; solo queda confirmado cuando está verificado. |
| **Memoria unificada** | En Apple Silicon, RAM compartida por CPU, GPU, macOS, aplicaciones y modelo. «Disponible» = estimación de psutil de lo utilizable sin swap. |
| **Motor simulado** | Motor de solo desarrollo que recorre los estados reales de un trabajo y devuelve la imagen marcada como «Resultado simulado». Nunca entra en producción. |
| **GenerationEngine** | Interfaz del frontend para ejecutar una edición (simulado ahora, API en la Fase 3). |
| **Instrucción** (*prompt*) | Texto que describe el cambio que se quiere en la imagen. |
| **Semilla** (*seed*) | Número que fija la aleatoriedad: con la misma semilla, instrucción y motor se repite el resultado. |
| **Job** | Trabajo asíncrono con estado y progreso (`queued` → … → `completed`/`failed`/`cancelled`). |
| **Generation** | Resultado de una edición: entrada, salida, prompt, modelo usado, parámetros, duración. |
| **Asset** | Archivo gestionado por la app (imagen de entrada, salida, thumbnail) con hash y metadatos. |
| **LoRA / adaptador** | Pesos de ajuste ligados a una arquitectura y revisión exacta de modelo base. |
| **MPS / MLX** | Backends de ejecución en Apple Silicon: PyTorch Metal Performance Shaders / framework de Apple. |
