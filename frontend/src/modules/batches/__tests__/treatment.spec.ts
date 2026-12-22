import { describe, expect, it } from 'vitest'

import { savedPaletteFixture } from '@/__tests__/fixtures'
import {
  draftFromTreatment,
  emptyDraft,
  formatEstimate,
  OWN_COLORS,
  SAVED_PREFIX,
  treatmentFromDraft,
  treatmentSummary,
} from '../treatment'
import { effectPalettesFixture } from '@/__tests__/fixtures'

const defaults = { palette: 'ambar', intensity: 0.66, focusSize: 0.24, focusStrength: 0.67 }
const saved = [savedPaletteFixture()]

describe('treatment drafts', () => {
  it('a new draft is the first palette without angle', () => {
    expect(treatmentFromDraft(emptyDraft(defaults), saved)).toEqual({
      angle: null,
      effect: { palette: 'ambar', colors: null, intensity: 0.66, foci: [], protect_subject: 0 },
    })
  })

  it('asks for nothing when there is neither angle nor effect', () => {
    expect(treatmentFromDraft({ ...emptyDraft(defaults), effectOn: false }, saved)).toBeNull()
  })

  it('keeps the angle alone', () => {
    const draft = { ...emptyDraft(defaults), effectOn: false, angle: 'left45' as const }
    expect(treatmentFromDraft(draft, saved)).toEqual({ angle: 'left45', effect: null })
  })

  it('sends a saved palette as its three colours and a spotlight without position', () => {
    const draft = {
      ...emptyDraft(defaults),
      palette: `${SAVED_PREFIX}mia-1`,
      focusOn: true,
      focusColor: '#ffcc00',
    }
    const effect = treatmentFromDraft(draft, saved)!.effect!
    expect(effect.palette).toBeNull()
    expect(effect.colors).toEqual(saved[0]!.colors)
    expect(effect.foci).toEqual([{ size: 0.24, strength: 0.67, ratio: 1, color: '#ffcc00' }])
  })

  it('round-trips a stored treatment, recognising a saved palette', () => {
    const treatment = {
      angle: 'high30' as const,
      effect: {
        palette: null,
        colors: { ...saved[0]!.colors, shadows: '#112233'.toUpperCase() },
        intensity: 0.4,
        foci: [{ size: 0.3, strength: 0.5, ratio: 1, color: '#FFFFFF' }],
        protect_subject: 0.8,
      },
    }
    const draft = draftFromTreatment(treatment, saved, defaults)
    expect(draft.palette).toBe(`${SAVED_PREFIX}mia-1`)
    expect(draft).toMatchObject({ angle: 'high30', intensity: 0.4, focusOn: true, focusSize: 0.3 })
    expect(treatmentFromDraft(draft, saved)!.effect!.protect_subject).toBe(0.8)
  })

  it('keeps unknown colours as own colours', () => {
    const colors = { shadows: '#000000', midtones: '#777777', highlights: '#ffffff' }
    const draft = draftFromTreatment(
      { angle: null, effect: { palette: null, colors, intensity: 0.5, protect_subject: 0 } },
      saved,
      defaults,
    )
    expect(draft.palette).toBe(OWN_COLORS)
    expect(treatmentFromDraft(draft, saved)!.effect!.colors).toEqual(colors)
  })
})

describe('treatment labels', () => {
  it('summarises angle, palette, intensity and extras', () => {
    const summary = treatmentSummary(
      {
        angle: 'left45',
        effect: {
          palette: 'ambar',
          intensity: 0.66,
          foci: [{ size: 0.2, strength: 0.5, ratio: 1, color: '#FFFFFF' }],
          protect_subject: 1,
        },
      },
      effectPalettesFixture.palettes,
      saved,
    )
    expect(summary).toBe(
      'Ángulo 45° a la izquierda · Ámbar 66 % · foco de luz · protege al jugador',
    )
  })

  it('formats estimates in seconds, minutes or hours', () => {
    expect(formatEstimate(2)).toBe('~2 s')
    expect(formatEstimate(780)).toBe('~13 min')
    expect(formatEstimate(780 * 10)).toBe('~2 h 10 min')
  })
})
