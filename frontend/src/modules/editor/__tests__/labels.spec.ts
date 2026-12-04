import { describe, expect, it } from 'vitest'

import { formatDuration } from '../labels'

describe('formatDuration', () => {
  it('keeps one decimal under 10 s', () => {
    expect(formatDuration(3240)).toBe('3,2 s')
  })

  it('rounds from 10 s up', () => {
    expect(formatDuration(42_600)).toBe('43 s')
  })
})
