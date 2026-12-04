import { describe, expect, it } from 'vitest'

import { formatDuration, resultFileName } from '../labels'

describe('resultFileName', () => {
  it.each([
    ['foto.jpg', 'foto-editada.png'],
    ['retrato.final.webp', 'retrato.final-editada.png'],
    ['sin-extension', 'sin-extension-editada.png'],
    ['.png', 'imagen-editada.png'],
  ])('%s → %s', (input, expected) => {
    expect(resultFileName(input)).toBe(expected)
  })
})

describe('formatDuration', () => {
  it('keeps one decimal under 10 s', () => {
    expect(formatDuration(3240)).toBe('3,2 s')
  })

  it('rounds from 10 s up', () => {
    expect(formatDuration(42_600)).toBe('43 s')
  })
})
