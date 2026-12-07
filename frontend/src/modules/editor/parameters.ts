import type { ModelInfo, ParameterSpecInfo } from '@/types/api'

// The backend publishes what each engine accepts (`GET /models` → engine_spec, B-02), so the
// editor only needs labels for the keys and a generic fallback for models still unverified
// (provisional values from ADR 0005; no real model uses them).

export interface GenerationParameters {
  /** null = pick a random seed on each run. */
  seed: number | null
  steps: number
  guidance: number
}

export interface EditorParameterSpec {
  key: Exclude<keyof GenerationParameters, 'seed'>
  label: string
  help: string
  min: number
  max: number
  step: number
  /** false: the engine pins it; the UI hides the control and shows the fixed value. */
  adjustable: boolean
}

const PARAMETER_META: Record<EditorParameterSpec['key'], { label: string; help: string }> = {
  steps: {
    label: 'Pasos',
    help: 'Más pasos suelen dar más detalle y tardan más.',
  },
  guidance: {
    label: 'Fidelidad a la instrucción',
    help: 'Valores altos siguen la instrucción más al pie de la letra.',
  },
}

/** PROVISIONAL fallback (ADR 0005): used when the resolved model has no verified engine_spec. */
export const GENERIC_PARAMETERS: readonly EditorParameterSpec[] = [
  { key: 'steps', ...PARAMETER_META.steps, min: 1, max: 100, step: 1, adjustable: true },
  { key: 'guidance', ...PARAMETER_META.guidance, min: 0, max: 10, step: 0.5, adjustable: true },
]

export const MAX_SEED = 2 ** 32 - 1

export const DEFAULT_PARAMETERS: GenerationParameters = { seed: null, steps: 28, guidance: 3.5 }

/** What the UI can show for the resolved model: its published spec, or the provisional set. */
export function effectiveSpecs(model: ModelInfo | null): readonly EditorParameterSpec[] {
  const spec = model?.engine_spec
  if (!spec) return GENERIC_PARAMETERS
  return spec.parameters.map((parameter) => ({
    key: parameter.key,
    ...PARAMETER_META[parameter.key],
    min: parameter.min,
    max: parameter.max,
    step: parameter.step,
    adjustable: parameter.adjustable,
  }))
}

/** Labels of the parameters the engine's spec does not include at all (they will not apply). */
export function unsupportedParameters(model: ModelInfo | null): string[] {
  const spec = model?.engine_spec
  if (!spec) return []
  const published = new Set(spec.parameters.map((parameter) => parameter.key))
  return (Object.keys(PARAMETER_META) as EditorParameterSpec['key'][])
    .filter((key) => !published.has(key))
    .map((key) => PARAMETER_META[key].label)
}

/** Human-readable summary of the values the engine pins (e.g. "Pasos = 4 · Fidelidad = 1"). */
export function fixedParametersSummary(model: ModelInfo | null): string | null {
  const spec = model?.engine_spec
  if (!spec) return null
  const fixed = spec.parameters.filter((parameter) => !parameter.adjustable)
  if (fixed.length === 0) return null
  return fixed
    .map(
      (parameter) =>
        `${PARAMETER_META[parameter.key].label} = ${formatValue(parameter.key, parameter.default)}`,
    )
    .join(' · ')
}

/** Engine limits worth telling the user up front (verified engines only). */
export function engineLimitsHint(model: ModelInfo | null): string | null {
  const spec = model?.engine_spec
  if (!spec) return null
  const parts: string[] = []
  if (spec.max_prompt_tokens !== null) {
    parts.push(`instrucciones hasta ~${spec.max_prompt_tokens} tokens`)
  }
  if (spec.max_megapixels !== null) {
    parts.push(`salida máxima ${String(spec.max_megapixels).replace('.', ',')} MP`)
  }
  return parts.length > 0 ? `Límites del motor: ${parts.join(' · ')}.` : null
}

function formatValue(key: EditorParameterSpec['key'], value: number): string {
  if (key === 'guidance') return value.toFixed(1).replace('.', ',')
  return String(value)
}

/**
 * Adjusts the current parameters to what the resolved engine accepts: pinned parameters take
 * the engine's fixed value, adjustable ones are clamped to the published range (plan §8: user
 * values are kept when switching engines, but a fixed parameter has nothing to keep).
 */
export function pinParameters(
  parameters: GenerationParameters,
  model: ModelInfo | null,
): GenerationParameters {
  const spec = model?.engine_spec
  if (!spec) return parameters
  const pinned = { ...parameters }
  for (const parameter of spec.parameters) {
    pinned[parameter.key] = pinValue(parameter, parameters[parameter.key])
  }
  return pinned
}

/**
 * The engine's own defaults for every parameter it publishes. Used when the user picks an engine
 * on purpose (a LoRA fixes it): values tuned for another engine are not carried over.
 */
export function engineDefaults(
  parameters: GenerationParameters,
  model: ModelInfo | null,
): GenerationParameters {
  const spec = model?.engine_spec
  if (!spec) return parameters
  const defaults = { ...parameters }
  for (const parameter of spec.parameters) defaults[parameter.key] = parameter.default
  return defaults
}

function pinValue(parameter: ParameterSpecInfo, current: number): number {
  if (!parameter.adjustable) return parameter.default
  const clamped = Math.min(parameter.max, Math.max(parameter.min, current))
  const steps = Math.round((clamped - parameter.min) / parameter.step)
  return parameter.min + steps * parameter.step
}

export function clampParameter(spec: EditorParameterSpec, value: number): number {
  if (Number.isNaN(value)) return DEFAULT_PARAMETERS[spec.key]
  const clamped = Math.min(spec.max, Math.max(spec.min, value))
  return Math.round(clamped / spec.step) * spec.step
}

export function randomSeed(): number {
  return Math.floor(Math.random() * (MAX_SEED + 1))
}

/** Old name kept for imports that predate the spec-driven rework. */
export type NumberParameterSpec = EditorParameterSpec
