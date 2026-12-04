import { describe, expect, it } from 'vitest'

import { resolveEngine } from '../engineResolution'
import { modelFixture } from '@/__tests__/fixtures'
import type { RuntimeStatus } from '@/types/api'

function models(quality: RuntimeStatus, fast: RuntimeStatus) {
  return [
    modelFixture({
      id: 'q',
      name: 'Kontext',
      profile: 'quality',
      runtime: { status: quality, detail: null },
    }),
    modelFixture({
      id: 'f',
      name: 'Klein',
      profile: 'fast',
      runtime: { status: fast, detail: null },
    }),
  ]
}

describe('resolveEngine', () => {
  it('Auto prefers Quality when it is usable', () => {
    const { model, reason } = resolveEngine('auto', models('available', 'available'))

    expect(model?.id).toBe('q')
    expect(reason).toContain('Kontext')
  })

  it('Auto falls back to Fast and says why', () => {
    const { model, reason } = resolveEngine('auto', models('not_installed', 'loaded'))

    expect(model?.id).toBe('f')
    expect(reason).toBe('Auto usará Klein porque Kontext no está instalado.')
  })

  it('Auto resolves to nothing when no engine is installed', () => {
    expect(resolveEngine('auto', models('not_installed', 'not_installed'))).toEqual({
      model: null,
      reason: 'Ningún motor está instalado todavía.',
      simulated: false,
    })
  })

  it('falls back to the simulated engine only when no real model is usable', () => {
    expect(resolveEngine('auto', models('not_installed', 'not_installed'), true).simulated).toBe(
      true,
    )
    expect(resolveEngine('auto', models('available', 'not_installed'), true).simulated).toBe(false)
  })

  it('an explicit choice never falls back to another profile', () => {
    const { model, reason } = resolveEngine('quality', models('not_installed', 'loaded'))

    expect(model).toBeNull()
    expect(reason).toBe('Kontext no está instalado.')
  })

  it('an explicit choice uses its model when usable', () => {
    expect(resolveEngine('fast', models('not_installed', 'available')).model?.id).toBe('f')
  })

  it('handles an empty registry', () => {
    expect(resolveEngine('fast', []).model).toBeNull()
    expect(resolveEngine('auto', []).model).toBeNull()
  })
})
