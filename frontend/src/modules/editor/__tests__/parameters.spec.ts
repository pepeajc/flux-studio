import { describe, expect, it } from 'vitest'

import { flux3Fixture, kleinBaseFixture, kleinFixture, modelFixture } from '@/__tests__/fixtures'
import {
  clampParameter,
  DEFAULT_PARAMETERS,
  effectiveSpecs,
  engineDefaults,
  engineLimitsHint,
  fixedParametersSummary,
  GENERIC_PARAMETERS,
  MAX_SEED,
  pinParameters,
  randomSeed,
  unsupportedParameters,
  type EditorParameterSpec,
  type GenerationParameters,
} from '../parameters'

const steps = GENERIC_PARAMETERS.find((s) => s.key === 'steps')!
const guidance = GENERIC_PARAMETERS.find((s) => s.key === 'guidance')!
const klein = kleinFixture()
const unverified = modelFixture()

describe('generic fallback (no verified engine)', () => {
  it('exposes the provisional specs for both profiles', () => {
    expect(effectiveSpecs(null)).toEqual(GENERIC_PARAMETERS)
    expect(effectiveSpecs(unverified)).toEqual(GENERIC_PARAMETERS)
  })

  it('reports no unsupported parameters', () => {
    expect(unsupportedParameters(null)).toEqual([])
    expect(unsupportedParameters(unverified)).toEqual([])
  })

  it('pins nothing', () => {
    const parameters: GenerationParameters = { seed: null, steps: 10, guidance: 2 }
    expect(pinParameters(parameters, unverified)).toEqual(parameters)
    expect(fixedParametersSummary(unverified)).toBeNull()
    expect(engineLimitsHint(unverified)).toBeNull()
  })
})

describe('engine spec from the backend (verified FAST engine)', () => {
  it('exposes the published ranges instead of the provisional ones', () => {
    const specs = effectiveSpecs(klein)
    expect(specs.map((s) => [s.key, s.min, s.max, s.adjustable])).toEqual([
      ['steps', 4, 4, false],
      ['guidance', 1, 1, false],
    ])
  })

  it('pins the fixed values and clamps the adjustable ones', () => {
    const parameters: GenerationParameters = { seed: 7, steps: 28, guidance: 3.5 }
    expect(pinParameters(parameters, klein)).toEqual({ seed: 7, steps: 4, guidance: 1 })
  })

  it('keeps user values for adjustable parameters', () => {
    const spec = { key: 'steps', min: 1, max: 100, step: 1, adjustable: true } as const
    const model = kleinFixture({
      engine_spec: {
        max_prompt_tokens: null,
        max_megapixels: null,
        dimension_multiple: null,
        parameters: [{ ...spec, default: 28 }],
      },
    })

    expect(pinParameters({ seed: null, steps: 50, guidance: 2 }, model).steps).toBe(50)
    expect(pinParameters({ seed: null, steps: 500, guidance: 2 }, model).steps).toBe(100)
  })

  it('summarizes what the engine fixes', () => {
    expect(fixedParametersSummary(klein)).toBe('Pasos = 4 · Fidelidad a la instrucción = 1,0')
  })

  it('hints the verified engine limits', () => {
    expect(engineLimitsHint(klein)).toBe(
      'Límites del motor: instrucciones hasta ~256 tokens · salida máxima 4 MP.',
    )
  })
})

describe('engine spec without guidance (verified QUALITY engine)', () => {
  const flux3 = flux3Fixture()

  it('shows only the steps, fixed at 16', () => {
    expect(effectiveSpecs(flux3).map((s) => [s.key, s.min, s.max, s.adjustable])).toEqual([
      ['steps', 16, 16, false],
    ])
    expect(fixedParametersSummary(flux3)).toBe('Pasos = 16')
  })

  it('reports guidance as not applying', () => {
    expect(unsupportedParameters(flux3)).toEqual(['Fidelidad a la instrucción'])
  })

  it('pins the steps and leaves guidance untouched', () => {
    const parameters: GenerationParameters = { seed: 3, steps: 4, guidance: 1 }
    expect(pinParameters(parameters, flux3)).toEqual({ seed: 3, steps: 16, guidance: 1 })
  })

  it('hints the measured output limit', () => {
    expect(engineLimitsHint(flux3)).toBe(
      'Límites del motor: instrucciones hasta ~4096 tokens · salida máxima 1,05 MP.',
    )
  })
})

describe('clampParameter', () => {
  it('keeps values inside the range', () => {
    expect(clampParameter(steps, 500)).toBe(steps.max)
    expect(clampParameter(steps, -3)).toBe(steps.min)
  })

  it('snaps to the step', () => {
    expect(clampParameter(guidance, 3.3)).toBe(3.5)
  })

  it('falls back to the default for non-numbers', () => {
    expect(clampParameter(steps, Number.NaN)).toBe(DEFAULT_PARAMETERS.steps)
  })
})

describe('randomSeed', () => {
  it('returns an integer in the 32-bit range', () => {
    const seed = randomSeed()
    expect(Number.isInteger(seed)).toBe(true)
    expect(seed).toBeGreaterThanOrEqual(0)
    expect(seed).toBeLessThanOrEqual(MAX_SEED)
  })
})

describe('EditorParameterSpec typing', () => {
  it('keeps the meta labels with any spec', () => {
    const spec: EditorParameterSpec = { ...guidance }
    expect(spec.label).toBe('Fidelidad a la instrucción')
  })
})

describe('engineDefaults', () => {
  it('takes every published default and leaves the seed alone', () => {
    const current = { seed: 9, steps: 28, guidance: 3.5 }

    expect(engineDefaults(current, kleinBaseFixture())).toEqual({ seed: 9, steps: 50, guidance: 1 })
    expect(engineDefaults(current, null)).toBe(current)
  })
})
