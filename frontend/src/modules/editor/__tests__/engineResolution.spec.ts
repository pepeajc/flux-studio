import { describe, expect, it } from 'vitest'

import { resolveEngine, resolveLoraEngine } from '../engineResolution'
import {
  cloudFixture,
  flux3Fixture,
  kleinBaseFixture,
  kleinFixture,
  loraFixture,
  modelFixture,
} from '@/__tests__/fixtures'
import type { RuntimeStatus } from '@/types/api'

function models(quality: RuntimeStatus, fast: RuntimeStatus) {
  return [
    modelFixture({
      id: 'q',
      name: 'FLUX 3',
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
    expect(reason).toContain('FLUX 3')
  })

  it('Auto falls back to Fast and says why', () => {
    const { model, reason } = resolveEngine('auto', models('not_installed', 'loaded'))

    expect(model?.id).toBe('f')
    expect(reason).toBe('Auto usará Klein porque FLUX 3 no está instalado.')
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
    expect(reason).toBe('FLUX 3 no está instalado.')
  })

  it('an explicit choice uses its model when usable', () => {
    expect(resolveEngine('fast', models('not_installed', 'available')).model?.id).toBe('f')
  })

  it('handles an empty registry', () => {
    expect(resolveEngine('fast', []).model).toBeNull()
    expect(resolveEngine('auto', []).model).toBeNull()
  })

  it('Nube uses only the cloud model, even when a local Fast is available', () => {
    const { model, reason } = resolveEngine('cloud', [kleinFixture(), cloudFixture()])

    expect(model?.id).toBe('flux2-klein-4b-cloudflare')
    expect(reason).toContain('se procesa en la nube')
  })

  it('Nube does not fall back to another engine', () => {
    const { model, reason } = resolveEngine('cloud', [kleinFixture()])

    expect(model).toBeNull()
    expect(reason).toBe('No hay ningún motor en la nube registrado.')
  })

  it('an explicit Fast choice never uses the cloud model', () => {
    expect(resolveEngine('fast', [cloudFixture()]).model).toBeNull()
  })

  it('Nube never reports the simulated fallback', () => {
    expect(resolveEngine('cloud', [], true).simulated).toBe(false)
  })
})

describe('resolveLoraEngine', () => {
  const lora = loraFixture()

  it('uses only the engine of the adapter base, whatever Auto would pick', () => {
    const base = kleinBaseFixture()
    const resolution = resolveLoraEngine(lora, [flux3Fixture(), kleinFixture(), base])

    expect(resolution.model).toBe(base)
    expect(resolution.simulated).toBe(false)
    expect(resolution.reason).toContain('«Acuarelas» solo se aplica a su modelo base')
  })

  it('names the missing engine and never falls back to another real one', () => {
    const resolution = resolveLoraEngine(lora, [
      kleinFixture(),
      kleinBaseFixture({ runtime: { status: 'not_installed', detail: '' } }),
    ])

    expect(resolution.model).toBeNull()
    expect(resolution.reason).toBe(
      'FLUX.2 Klein Base 4B, el único motor compatible con este LoRA, no está instalado.',
    )
  })

  it('falls back to the simulated engine only when the backend offers it', () => {
    expect(resolveLoraEngine(lora, [], true)).toMatchObject({ model: null, simulated: true })
    expect(resolveLoraEngine(lora, [], false)).toMatchObject({ model: null, simulated: false })
  })
})
