import { describe, expect, it } from 'vitest'

import { formatBytes, formatPercent } from '../format'

const GIB = 1024 ** 3

describe('formatBytes', () => {
  it('reports RAM in binary GB like macOS does', () => {
    expect(formatBytes(24 * GIB)).toBe('24 GB')
  })

  it('keeps one decimal under 10 GB, with the Spanish decimal comma', () => {
    expect(formatBytes(6.25 * GIB)).toBe('6,3 GB')
  })

  it('drops decimals from 10 GB up', () => {
    expect(formatBytes(12.6 * GIB)).toBe('13 GB')
  })

  it('falls back to MB under 1 GB', () => {
    expect(formatBytes(512 * 1024 ** 2)).toBe('512 MB')
  })
})

describe('formatPercent', () => {
  it('rounds and adds a spaced percent sign', () => {
    expect(formatPercent(74.6)).toBe('75 %')
  })
})
