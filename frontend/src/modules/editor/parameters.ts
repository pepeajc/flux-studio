import type { ModelProfile } from '@/types/api'

// PROVISIONAL. Generic diffusion parameters so the editor flow can be built in phase 2.
// Ranges and defaults are placeholders, not verified values for any FLUX model. When real
// providers exist (phases 4–5) the backend will publish a parameter spec per model and this
// file goes away. See docs/STATUS.md and ADR 0005.

export interface GenerationParameters {
  /** null = pick a random seed on each run. */
  seed: number | null
  steps: number
  guidance: number
}

interface NumberParameterSpec {
  key: Exclude<keyof GenerationParameters, 'seed'>
  label: string
  help: string
  min: number
  max: number
  step: number
  advanced: boolean
  /** Profiles whose engine accepts this parameter. */
  supportedBy: readonly ModelProfile[]
}

export const MAX_SEED = 2 ** 32 - 1

export const DEFAULT_PARAMETERS: GenerationParameters = { seed: null, steps: 28, guidance: 3.5 }

export const NUMBER_PARAMETERS: readonly NumberParameterSpec[] = [
  {
    key: 'steps',
    label: 'Pasos',
    help: 'Más pasos suelen dar más detalle y tardan más.',
    min: 1,
    max: 100,
    step: 1,
    advanced: true,
    supportedBy: ['quality', 'fast'],
  },
  {
    key: 'guidance',
    label: 'Fidelidad a la instrucción',
    help: 'Valores altos siguen la instrucción más al pie de la letra.',
    min: 0,
    max: 10,
    step: 0.5,
    advanced: true,
    supportedBy: ['quality', 'fast'],
  },
]

/**
 * Labels of the parameters the given profile ignores. Settings are kept when the engine
 * changes (plan §8), so the UI lists what will not apply instead of resetting anything.
 */
export function unsupportedParameters(
  profile: ModelProfile | null,
  specs: readonly NumberParameterSpec[] = NUMBER_PARAMETERS,
): string[] {
  if (profile === null) return []
  return specs.filter((spec) => !spec.supportedBy.includes(profile)).map((spec) => spec.label)
}

export function clampParameter(spec: NumberParameterSpec, value: number): number {
  if (Number.isNaN(value)) return DEFAULT_PARAMETERS[spec.key]
  const clamped = Math.min(spec.max, Math.max(spec.min, value))
  return Math.round(clamped / spec.step) * spec.step
}

export function randomSeed(): number {
  return Math.floor(Math.random() * (MAX_SEED + 1))
}

export type { NumberParameterSpec }
