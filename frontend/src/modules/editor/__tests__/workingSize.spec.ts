import { describe, expect, it } from 'vitest'

import { kleinFixture, modelFixture } from '@/__tests__/fixtures'
import { effectiveWorkingSide, MAX_WORKING_SIDE, suggestedWorkingSide } from '../workingSize'

const oneMegapixel = modelFixture({
  engine_spec: {
    max_prompt_tokens: null,
    max_megapixels: 1,
    dimension_multiple: 16,
    parameters: [],
  },
})

const hugeEngine = modelFixture({
  engine_spec: {
    max_prompt_tokens: null,
    max_megapixels: 1000,
    dimension_multiple: 16,
    parameters: [],
  },
})

describe('suggestedWorkingSide', () => {
  it('fits the engine megapixels without upscaling', () => {
    // 2 MP input, 1 MP engine → longest side 2000 × sqrt(1/2) ≈ 1414.
    expect(suggestedWorkingSide(2000, 1000, oneMegapixel)).toBe(1414)
  })

  it('leaves images that already fit untouched', () => {
    expect(suggestedWorkingSide(800, 600, kleinFixture())).toBe(800)
  })

  it('falls back to 2048 px when the engine has no verified spec', () => {
    expect(suggestedWorkingSide(6000, 4000, modelFixture())).toBe(2048)
  })

  it('never exceeds the backend hard cap', () => {
    expect(suggestedWorkingSide(20000, 10000, hugeEngine)).toBe(MAX_WORKING_SIDE)
  })

  it('returns null without a usable image size', () => {
    expect(suggestedWorkingSide(0, 600, kleinFixture())).toBeNull()
  })
})

describe('effectiveWorkingSide', () => {
  it('uses the suggestion in auto mode', () => {
    expect(effectiveWorkingSide('auto', 2000, 1000, oneMegapixel)).toBe(1414)
  })

  it('honors an explicit preset', () => {
    expect(effectiveWorkingSide(512, 2000, 1000, oneMegapixel)).toBe(512)
  })

  it('never upscales a smaller image', () => {
    expect(effectiveWorkingSide(4096, 800, 600, oneMegapixel)).toBe(800)
  })

  it('clamps an explicit preset to the backend hard cap', () => {
    expect(effectiveWorkingSide(8192, 12000, 8000, oneMegapixel)).toBe(MAX_WORKING_SIDE)
  })
})
