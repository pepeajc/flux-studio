# 0011 — Cada LoRA se aplica solo a su modelo base exacto

- **Estado:** Aceptado
- **Fecha:** 2026-12-07
- **Fase:** Fase 6 (criterio de aceptación: «adaptador aplicado únicamente al modelo compatible»)

## Contexto

El LoRA Studio ya entrena adaptadores y los registra con su base y su revisión de Hugging
Face (plan §7), pero el editor no los usaba. Hay dos tipos de adaptador:

- **txt2img sobre FLUX.2 Klein 4B destilado**: la misma base y la misma revisión
  (`e7b7dc27`) que el motor FAST.
- **Edición (o txt2img) sobre FLUX.2 Klein Base 4B** (`a3b4f48`): el destilado no admite
  entrenamiento de edición en mflux, así que todos los adaptadores de edición son de este
  tipo. El bucle entrenar → aplicar está verificado sobre el propio base (50 pasos, ~5 min a
  512²; `benchmarks/2026-12-06-lora-train-fase-b.md`). Aplicarlo al destilado **no** está
  verificado.

FLUX 3 Image Klein (QUALITY) no se puede entrenar en local, así que no tiene adaptadores.

mflux aplica el LoRA al construir el modelo y lo fusiona en los pesos (`bake_lora=True`):
cambiar de adaptador o de intensidad obliga a recargar.

Alternativas consideradas (decididas por la persona usuaria el 2026-12-07):

1. **Aplicar siempre sobre FAST destilado.** Rápido (4 pasos, ~25 s a 512²), pero el efecto
   de un adaptador del base sobre el destilado no está verificado y contradice el criterio del
   plan. Descartada.
2. **Experimentar primero con adaptadores del base sobre FAST.** Retrasaba la fase sin
   cambiar la regla de aceptación. Descartada de momento.
3. **Solo sobre su base exacta** (elegida): un motor nuevo para el base y FAST para los del
   destilado.

Para la interfaz: **un adaptador con intensidad** (elegida) frente a varios combinados (mflux
lo admite, pero multiplica la interfaz y las combinaciones a validar).

## Decisión

1. **El adaptador decide el motor.** `ProviderRegistry.resolve_for_lora(base_model)`: los
   del destilado van a FAST (`KleinProvider`); los del base, al motor nuevo
   `KleinBaseProvider` (`flux2-klein-base-4b`, perfil TRAINING). Ningún otro motor aplica un
   adaptador. Auto **nunca** elige Klein Base sin LoRA.
2. **Revisión exacta.** Si la revisión registrada en el adaptador no es la de la base
   instalada (`TRAINABLE_BASES`), la edición se rechaza con 409.
3. **QUALITY no admite LoRA.** Pedir `quality` con un adaptador es un 409, y pedir `fast`
   con un adaptador que no es del destilado, también: una elección explícita nunca se
   sustituye (política Auto de la Fase 5). Con LoRA, el
   frontend envía `auto` y bloquea el selector de motor, porque el motor ya está fijado.
4. **Klein Base en el editor:** q4 y **text encoder completo**. El pequeño, que sí usa FAST,
   hace que el base ignore la referencia y dibuje otra cosa (medido en el M4 el 2026-12-07:
   roto en q4 y en q8 con el pequeño; correcto en q4 y en q8 con el completo). Hasta 50 pasos (por
   defecto 50) y guidance de 1 a 4 (por defecto 1; mflux admite > 1 en las bases). Salida
   limitada a 1 MP con la referencia reescalada a ese tamaño, porque solo se midió 512².
   Al elegir un adaptador, los parámetros parten de los valores por defecto del motor (lo
   medido), no de los provisionales que caben en su rango.
5. **El motor residente recuerda su LoRA.** `MfluxEditProvider` recarga si una edición pide
   otro adaptador, otra intensidad o ninguno. Mismo adaptador e intensidad: sigue residente.
6. **Contrato:** `POST /generations` acepta `lora` = `{adapter_id, scale}` (intensidad de 0 a
   2, por defecto 1), y la respuesta y el historial lo devuelven. `GET /loras` lista los
   adaptadores con su dataset, su base y el motor compatible. La migración 3 añade
   `generations.lora_adapter_id` y `lora_scale` **sin clave foránea**: borrar un
   entrenamiento borra su adaptador, y el historial debe seguir diciendo que se usó uno.

## Consecuencias

- Editar con un adaptador de edición es lento: a ~5–6 s/paso son unos 5 min a 512² con 50
  pasos, frente a ~25 s de FAST. En la verificación vía API hubo además paradas de minutos
  entre pasos que llevaron una edición a 30,6 min; resultaron ser el reposo del Mac, no el motor
  (B-21, cerrada; seguimiento en B-22). Si en el futuro se verifica que un adaptador del base funciona bien sobre el
  destilado, este ADR se revisa con un ADR nuevo.
- Alternar entre ediciones con y sin LoRA recarga el motor cada vez (unos segundos con q4).
- Los adaptadores txt2img se aplican a una edición con la misma base: es compatible por
  arquitectura y revisión, pero cómo transfiere un estilo aprendido en txt2img a la edición
  depende del dataset y no está medido.
- Si se borra el archivo de un adaptador con una edición en cola, la edición falla con
  `not_installed`.
