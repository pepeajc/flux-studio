import type { ModelInfo, ModelProfile } from '@/types/api'

/** What the user asks for. `auto` is resolved by policy, never silently (plan §2). */
export type ModelPreference = 'auto' | 'quality' | 'fast'

export const MODEL_PREFERENCES: readonly ModelPreference[] = ['auto', 'quality', 'fast']

/** Auto tries QUALITY first because the product prioritizes quality, then FAST. */
const AUTO_ORDER: readonly ModelProfile[] = ['quality', 'fast']

export interface EngineResolution {
  /** Model that would run, or null when none is usable. */
  model: ModelInfo | null
  /** Plain-language reason, always shown next to the selector. */
  reason: string
}

function isUsable(model: ModelInfo): boolean {
  return model.runtime.status === 'available' || model.runtime.status === 'loaded'
}

function byProfile(models: readonly ModelInfo[], profile: ModelProfile): ModelInfo | undefined {
  return models.find((m) => m.profile === profile)
}

/**
 * Client-side preview of which model an edit would use. The backend makes the final call
 * (phase 5); this only explains it up front so the UI never switches models silently.
 */
export function resolveEngine(
  preference: ModelPreference,
  models: readonly ModelInfo[],
): EngineResolution {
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
