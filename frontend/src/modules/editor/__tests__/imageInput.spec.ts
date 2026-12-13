import { describe, expect, it, vi } from 'vitest'

import {
  checkDimensions,
  checkFile,
  loadImage,
  MAX_FILE_BYTES,
  MAX_SIDE_PX,
  type DimensionReader,
} from '../imageInput'

function file(type: string, bytes = 1024, name = 'foto.png') {
  return new File([new Uint8Array(bytes)], name, { type })
}

describe('checkFile', () => {
  it.each(['image/png', 'image/jpeg', 'image/webp', 'image/avif'])('accepts %s', (type) => {
    expect(checkFile(file(type))).toBeNull()
  })

  it.each(['image/gif', 'image/svg+xml', 'application/pdf', ''])('rejects %s', (type) => {
    expect(checkFile(file(type))?.kind).toBe('type')
  })

  it('rejects files over the size limit and says by how much', () => {
    const error = checkFile(file('image/png', MAX_FILE_BYTES + 1))

    expect(error?.kind).toBe('size')
    expect(error?.message).toContain(`${MAX_FILE_BYTES / 1024 ** 2} MB`)
  })
})

describe('checkDimensions', () => {
  it('accepts sizes inside the limits', () => {
    expect(checkDimensions(1024, 768)).toBeNull()
    expect(checkDimensions(MAX_SIDE_PX, 64)).toBeNull()
  })

  it('rejects a side over the maximum', () => {
    expect(checkDimensions(MAX_SIDE_PX + 1, 100)?.message).toContain(`${MAX_SIDE_PX + 1} × 100 px`)
  })

  it('rejects tiny images', () => {
    expect(checkDimensions(32, 500)?.kind).toBe('dimensions')
  })
})

describe('loadImage', () => {
  it('returns the image with its real size and a preview URL', async () => {
    const input = file('image/jpeg')
    const result = await loadImage(input, async () => ({ width: 1200, height: 800 }))

    expect(result).toEqual({
      ok: true,
      image: { file: input, url: expect.stringMatching(/^blob:/), width: 1200, height: 800 },
    })
  })

  it('does not decode a file that already failed the cheap checks', async () => {
    const read = vi.fn<DimensionReader>()
    const result = await loadImage(file('image/gif'), read)

    expect(result.ok).toBe(false)
    expect(read).not.toHaveBeenCalled()
  })

  it('reports files that claim to be images but do not decode', async () => {
    const result = await loadImage(file('image/png'), () => Promise.reject(new Error('bad')))

    expect(result).toMatchObject({ ok: false, error: { kind: 'decode' } })
  })

  it('applies the dimension limits after decoding', async () => {
    const result = await loadImage(file('image/png'), async () => ({
      width: MAX_SIDE_PX + 1,
      height: 6000,
    }))

    expect(result).toMatchObject({ ok: false, error: { kind: 'dimensions' } })
  })
})
