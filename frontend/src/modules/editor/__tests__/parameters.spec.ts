import { describe, expect, it } from 'vitest'

import {
  clampParameter,
  DEFAULT_PARAMETERS,
  MAX_SEED,
  NUMBER_PARAMETERS,
  randomSeed,
  unsupportedParameters,
  type NumberParameterSpec,
} from '../parameters'

const steps = NUMBER_PARAMETERS.find((s) => s.key === 'steps')!
const guidance = NUMBER_PARAMETERS.find((s) => s.key === 'guidance')!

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

describe('unsupportedParameters', () => {
  const qualityOnly: NumberParameterSpec = {
    ...steps,
    label: 'Solo Quality',
    supportedBy: ['quality'],
  }

  it('lists parameters the profile ignores', () => {
    expect(unsupportedParameters('fast', [qualityOnly, guidance])).toEqual(['Solo Quality'])
    expect(unsupportedParameters('quality', [qualityOnly, guidance])).toEqual([])
  })

  it('reports nothing when no engine is resolved', () => {
    expect(unsupportedParameters(null, [qualityOnly])).toEqual([])
  })

  it('the provisional parameters apply to both inference profiles', () => {
    expect(unsupportedParameters('quality')).toEqual([])
    expect(unsupportedParameters('fast')).toEqual([])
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
