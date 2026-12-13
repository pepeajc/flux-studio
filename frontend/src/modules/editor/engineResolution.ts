import type { LoraSummary, ModelInfo, ModelProfile } from '@/types/api'

/** What the user asks for. `auto` is resolved by policy, never silently (plan §2).
 *  `angles` is the camera-angle engine (ADR 0013): only explicit, never reached by Auto.
 *  `cloud` is the opt-in remote engine (ADR 0015): only explicit, never reached by Auto. */
export type ModelPreference = 'auto' | 'quality' | 'fast' | 'angles' | 'cloud'

export const MODEL_PREFERENCES: readonly ModelPreference[] = [
  'auto',
  'quality',
  'fast',
  'angles',
  'cloud',
]

/** Auto tries QUALITY first because the product prioritizes quality, then FAST. */
const AUTO_ORDER: readonly ModelProfile[] = ['quality', 'fast']

export interface EngineResolution {
  /** Model that would run, or null when none is usable. */
  model: ModelInfo | null
  /** Plain-language reason, always shown next to the selector. */
  reason: string
  /** No real model is usable, but the backend's development-only simulated engine will run. */
  simulated: boolean
}

function isUsable(model: ModelInfo): boolean {
  return model.runtime.status === 'available' || model.runtime.status === 'loaded'
}

function byProfile(models: readonly ModelInfo[], profile: ModelProfile): ModelInfo | undefined {
  // Cloud models are FAST too, but they are only reached through the explicit `cloud` choice.
  return models.find((m) => m.profile === profile && !m.cloud)
}

/**
 * Client-side preview of which model an edit would use. The backend makes the final call
 * (phase 5); this only explains it up front so the UI never switches models silently.
 */
export function resolveEngine(
  preference: ModelPreference,
  models: readonly ModelInfo[],
  simulatedAvailable = false,
): EngineResolution {
  const { model, reason } = resolveModel(preference, models)
  // An explicit cloud choice never silently falls back to the local simulator.
  const simulated = model === null && simulatedAvailable && preference !== 'cloud'
  return { model, reason, simulated }
}

function resolveModel(
  preference: ModelPreference,
  models: readonly ModelInfo[],
): Omit<EngineResolution, 'simulated'> {
  if (preference === 'cloud') {
    const model = models.find((m) => m.cloud)
    if (!model) return { model: null, reason: 'No hay ningún motor en la nube registrado.' }
    if (!isUsable(model)) return { model: null, reason: `${model.name} no está configurado.` }
    return { model, reason: `Se usará ${model.name}: la imagen se procesa en la nube.` }
  }
  if (preference !== 'auto') {
    const model = byProfile(models, preference)
    if (!model) return { model: null, reason: 'No hay ningún modelo registrado para este perfil.' }
    if (!isUsable(model)) return { model: null, reason: `${model.name} no está instalado.` }
    return { model, reason: `Se usará ${model.name}.` }
  }

  const [preferred, fallback] = AUTO_ORDER.map((profile) => byProfile(models, profile))
  if (preferred && isUsable(preferred)) {
    return { model: preferred, reason: `Auto usará ${preferred.name}, el motor de más calidad.` }
  }
  if (fallback && isUsable(fallback)) {
    const why = preferred ? `${preferred.name} no está instalado` : 'no hay motor Quality'
    return { model: fallback, reason: `Auto usará ${fallback.name} porque ${why}.` }
  }
  return { model: null, reason: 'Ningún motor está instalado todavía.' }
}

/**
 * With a LoRA the adapter decides: it only runs on the model it was trained on (plan §7,
 * ADR 0011). Never Auto, never another engine.
 */
export function resolveLoraEngine(
  lora: Pick<LoraSummary, 'engine_id' | 'dataset_name'>,
  models: readonly ModelInfo[],
  simulatedAvailable = false,
): EngineResolution {
  const model = models.find((m) => m.id === lora.engine_id)
  if (!model) {
    return {
      model: null,
      reason: 'Ningún motor registrado puede aplicar este LoRA.',
      simulated: simulatedAvailable,
    }
  }
  if (!isUsable(model)) {
    return {
      model: null,
      reason: `${model.name}, el único motor compatible con este LoRA, no está instalado.`,
      simulated: simulatedAvailable,
    }
  }
  return {
    model,
    reason: `El LoRA «${lora.dataset_name}» solo se aplica a su modelo base: se usará ${model.name}.`,
    simulated: false,
  }
}
