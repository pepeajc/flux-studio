import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'

import { CUSTOM_PALETTE, useEffectsStore } from '../effects'
import { effectPalettesFixture, savedPaletteFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'

function pngBlob(): Blob {
  return new Blob([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], { type: 'image/png' })
}

function photo(name = 'jugada.jpg'): File {
  return new File([new Uint8Array(2048)], name, { type: 'image/jpeg' })
}

// jsdom cannot decode images: report a valid size instead.
vi.mock('@/modules/editor/imageInput', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/modules/editor/imageInput')>()
  return {
    ...original,
    loadImage: (file: File) =>
      original.loadImage(file, () => Promise.resolve({ width: 1240, height: 698 })),
  }
})

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

const faceSuggestion = {
  x: 0.4,
  y: 0.2,
  source: 'face' as const,
  faces: 2,
  candidates: [] as { x: number; y: number; size: number }[],
}

async function loadedStore() {
  vi.spyOn(api, 'getEffectPalettes').mockResolvedValue(effectPalettesFixture)
  vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([])
  const render = vi.spyOn(api, 'renderEffect').mockResolvedValue(pngBlob())
  const suggest = vi.spyOn(api, 'suggestEffectFocus').mockResolvedValue(faceSuggestion)
  const store = useEffectsStore()
  await store.load()
  return { store, render, suggest }
}

describe('effects store', () => {
  it('starts on the first palette with its intensity and renders nothing without a photo', async () => {
    const { store, render } = await loadedStore()
    await vi.advanceTimersByTimeAsync(300)

    expect(store.paletteId).toBe('ambar')
    expect(store.intensity).toBe(0.66)
    expect(render).not.toHaveBeenCalled()
    expect(store.previewUrl).toBeNull()
  })

  it('renders as soon as a photo is chosen', async () => {
    const { store, render } = await loadedStore()
    const file = photo()

    await store.setFile(file)

    expect(render).toHaveBeenCalledWith({ image: file, intensity: 0.66, palette: 'ambar' })
    expect(store.previewUrl).toMatch(/^blob:/)
    expect(store.rendering).toBe(false)
  })

  it('re-renders after a pause when the palette changes, adopting its intensity', async () => {
    const { store, render } = await loadedStore()
    await store.setFile(photo())
    render.mockClear()

    store.select('indigo')
    await nextTick()
    expect(render).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(200)

    expect(render).toHaveBeenCalledTimes(1)
    expect(render.mock.calls[0]![0]).toMatchObject({ palette: 'indigo', intensity: 0.5 })
  })

  it('sends the three colours, starting from the current palette, when it is custom', async () => {
    const { store, render } = await loadedStore()
    await store.setFile(photo())
    render.mockClear()

    store.select(CUSTOM_PALETTE)
    expect(store.customColors).toEqual({
      shadows: '#123303',
      midtones: '#da6e04',
      highlights: '#fffdfc',
    })
    store.customColors.midtones = '#ff0000'
    await vi.advanceTimersByTimeAsync(200)

    expect(render).toHaveBeenCalledTimes(1)
    const payload = render.mock.calls[0]![0]
    expect(payload.colors).toEqual({
      shadows: '#123303',
      midtones: '#ff0000',
      highlights: '#fffdfc',
    })
    expect(payload.palette).toBeUndefined()
  })

  it('collapses a burst of slider changes into one render', async () => {
    const { store, render } = await loadedStore()
    await store.setFile(photo())
    render.mockClear()

    for (const value of [0.2, 0.3, 0.4, 0.5]) {
      store.intensity = value
      await nextTick()
    }
    await vi.advanceTimersByTimeAsync(200)

    expect(render).toHaveBeenCalledTimes(1)
    expect(render.mock.calls[0]![0].intensity).toBe(0.5)
  })

  it('rejects a file that is not an image without calling the API', async () => {
    const { store, render } = await loadedStore()

    await store.setFile(new File(['x'], 'nota.txt', { type: 'text/plain' }))

    expect(store.loadError).toMatch(/Formato no admitido/)
    expect(store.image).toBeNull()
    expect(render).not.toHaveBeenCalled()
  })

  it('shows the API error and drops the stale preview when a render fails', async () => {
    const { store, render } = await loadedStore()
    await store.setFile(photo())
    render.mockRejectedValueOnce(new ApiError('http', 'La imagen no se pudo procesar.', 422))

    await store.render()

    expect(store.renderError).toBe('La imagen no se pudo procesar.')
    expect(store.previewUrl).toBeNull()
    expect(store.rendering).toBe(false)
  })

  it('only keeps the latest result when renders overlap', async () => {
    const { store, render } = await loadedStore()
    await store.setFile(photo())
    let resolveFirst: (blob: Blob) => void = () => {}
    render.mockImplementationOnce(() => new Promise<Blob>((resolve) => (resolveFirst = resolve)))
    render.mockResolvedValueOnce(pngBlob())
    const createUrl = vi.spyOn(URL, 'createObjectURL')
    createUrl.mockClear()

    const first = store.render()
    await store.render()
    resolveFirst(pngBlob())
    await first

    expect(createUrl).toHaveBeenCalledTimes(1)
  })

  describe('spotlight', () => {
    it('is off by default and takes its size and strength from the backend defaults', async () => {
      const { store, render } = await loadedStore()
      await store.setFile(photo())

      expect(store.focusEnabled).toBe(false)
      expect(store.focusSize).toBe(0.236)
      expect(store.focusStrength).toBe(0.67)
      expect(store.focusRatio).toBe(1)
      expect(render.mock.calls[0]![0].foci).toBeUndefined()
    })

    it('moves to the detected face when a photo is chosen', async () => {
      const { store, suggest } = await loadedStore()
      const file = photo()

      await store.setFile(file)
      await vi.advanceTimersByTimeAsync(0)

      expect(suggest).toHaveBeenCalledWith(file)
      expect(store.suggestion).toEqual(faceSuggestion)
      expect([store.focusX, store.focusY]).toEqual([0.4, 0.2])
    })

    it('sends the spotlight once enabled and re-renders when it moves', async () => {
      const { store, render } = await loadedStore()
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)
      render.mockClear()

      store.focusEnabled = true
      await vi.advanceTimersByTimeAsync(200)
      expect(render).toHaveBeenCalledTimes(1)
      expect(render.mock.calls[0]![0].foci).toEqual([
        { x: 0.4, y: 0.2, size: 0.236, strength: 0.67, ratio: 1, color: '#ffffff' },
      ])

      store.moveFocus(0.7, 0.6)
      await vi.advanceTimersByTimeAsync(200)
      expect(render).toHaveBeenCalledTimes(2)
      expect(render.mock.calls[1]![0].foci?.[0]).toMatchObject({ x: 0.7, y: 0.6 })
    })

    it('starts white and sends its own colour per spotlight, even in the batch', async () => {
      const { store, render } = await loadedStore()
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)
      expect(store.focusColor).toBe('#ffffff')

      store.focusEnabled = true
      store.focusColor = '#ff8800'
      store.addFocus()
      await vi.advanceTimersByTimeAsync(200)
      const foci = render.mock.calls[render.mock.calls.length - 1]![0].foci
      expect(foci?.map((spot) => spot.color)).toEqual(['#ff8800', '#ffffff'])

      store.selectFocus(0)
      expect(store.focusColor).toBe('#ff8800')

      const batch = vi.spyOn(api, 'renderEffectBatch').mockResolvedValue(new Blob(['zip']))
      store.addBatchFiles([photo()])
      await store.renderBatch()
      expect(batch.mock.calls[0]![0].spotlight?.color).toBe('#ff8800')
    })

    it('sends the player protection only when it is on, and re-renders when it changes', async () => {
      const { store, render } = await loadedStore()
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(200)
      expect(render.mock.calls[render.mock.calls.length - 1]![0].protect_subject).toBeUndefined()

      store.protectSubject = 0.8
      await vi.advanceTimersByTimeAsync(200)
      expect(render.mock.calls[render.mock.calls.length - 1]![0].protect_subject).toBe(0.8)

      const batch = vi.spyOn(api, 'renderEffectBatch').mockResolvedValue(new Blob(['zip']))
      store.addBatchFiles([photo()])
      await store.renderBatch()
      expect(batch.mock.calls[0]![0].protect_subject).toBe(0.8)
    })

    it('does not re-render when the spotlight changes while it is off', async () => {
      const { store, render } = await loadedStore()
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)
      render.mockClear()

      store.moveFocus(0.1, 0.9)
      store.focusSize = 0.4
      await vi.advanceTimersByTimeAsync(300)

      expect(render).not.toHaveBeenCalled()
    })

    it('keeps the point inside the photo and goes back to the detected face', async () => {
      const { store } = await loadedStore()
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)

      store.moveFocus(1.4, -0.3)
      expect([store.focusX, store.focusY]).toEqual([1, 0])

      store.resetFocus()
      expect([store.focusX, store.focusY]).toEqual([0.4, 0.2])
    })

    it('keeps working when the detection fails', async () => {
      const { store, suggest } = await loadedStore()
      suggest.mockRejectedValueOnce(new ApiError('network', 'Sin conexión'))

      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)

      expect(store.suggestion).toBeNull()
      expect(store.loadError).toBeNull()
      expect(store.previewUrl).toMatch(/^blob:/)
    })

    it('adds up to five spotlights, each with its own place, size and shape', async () => {
      const { store, render } = await loadedStore()
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)
      store.focusEnabled = true

      store.addFocus()
      store.moveFocus(0.8, 0.7)
      store.focusSize = 0.1
      store.focusRatio = 2
      for (let i = 0; i < 6; i++) store.addFocus()
      expect(store.foci).toHaveLength(5)

      store.selectFocus(1)
      expect([store.focusX, store.focusY, store.focusSize, store.focusRatio]).toEqual([
        0.8, 0.7, 0.1, 2,
      ])
      store.selectFocus(0)
      expect([store.focusX, store.focusY, store.focusRatio]).toEqual([0.4, 0.2, 1])

      render.mockClear()
      store.removeFocus(2)
      store.removeFocus(2)
      store.removeFocus(2)
      await vi.advanceTimersByTimeAsync(200)
      expect(render.mock.calls[render.mock.calls.length - 1]![0].foci).toEqual([
        { x: 0.4, y: 0.2, size: 0.236, strength: 0.67, ratio: 1, color: '#ffffff' },
        { x: 0.8, y: 0.7, size: 0.1, strength: 0.67, ratio: 2, color: '#ffffff' },
      ])
    })

    it('keeps at least one spotlight and selects a valid one after removing', async () => {
      const { store } = await loadedStore()
      store.removeFocus(0)
      expect(store.foci).toHaveLength(1)

      store.addFocus()
      store.addFocus()
      store.selectFocus(2)
      store.removeFocus(2)
      expect(store.selectedFocus).toBe(1)

      store.selectFocus(9)
      expect(store.selectedFocus).toBe(1)
    })

    it('the face buttons and the snap act on the selected spotlight only', async () => {
      const { store, suggest } = await loadedStore()
      suggest.mockResolvedValue({
        ...faceSuggestion,
        candidates: [
          { x: 0.4, y: 0.2, size: 0.12 },
          { x: 0.7, y: 0.5, size: 0.1 },
        ],
      })
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)
      store.addFocus()

      store.nextFace() // the new one was by hand: it goes to the first face
      expect([store.focusX, store.focusY, store.activeFace]).toEqual([0.4, 0.2, 0])
      store.selectFocus(0)
      expect([store.focusX, store.focusY, store.activeFace]).toEqual([0.4, 0.2, 0])
    })

    it('lists the detected faces, switches to the next one and goes back to the first', async () => {
      const { store, suggest } = await loadedStore()
      suggest.mockResolvedValue({
        ...faceSuggestion,
        candidates: [
          { x: 0.4, y: 0.2, size: 0.12 },
          { x: 0.7, y: 0.5, size: 0.1 },
          { x: 0.1, y: 0.8, size: 0.1 },
        ],
      })
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)

      expect(store.activeFace).toBe(0)
      store.nextFace()
      expect([store.focusX, store.focusY, store.activeFace]).toEqual([0.7, 0.5, 1])
      store.nextFace()
      store.nextFace()
      expect(store.activeFace).toBe(0)
      store.nextFace()
      store.resetFocus()
      expect([store.focusX, store.focusY, store.activeFace]).toEqual([0.4, 0.2, 0])
    })

    it('does nothing when there is a single face or none', async () => {
      const { store } = await loadedStore()
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)

      store.nextFace()

      expect([store.focusX, store.focusY]).toEqual([0.4, 0.2])
      expect(store.activeFace).toBeNull()
    })

    it('snaps a click near a face to its centre and leaves a far click where it is', async () => {
      const { store, suggest } = await loadedStore()
      suggest.mockResolvedValue({
        ...faceSuggestion,
        candidates: [
          { x: 0.4, y: 0.2, size: 0.12 },
          { x: 0.7, y: 0.5, size: 0.1 },
        ],
      })
      await store.setFile(photo())
      await vi.advanceTimersByTimeAsync(0)

      store.moveFocus(0.71, 0.52) // within 70 % of the face's height
      expect([store.focusX, store.focusY, store.activeFace]).toEqual([0.7, 0.5, 1])

      store.moveFocus(0.9, 0.9)
      expect([store.focusX, store.focusY, store.activeFace]).toEqual([0.9, 0.9, null])
    })

    it('ignores a detection that arrives after another photo was chosen', async () => {
      const { store, suggest } = await loadedStore()
      let resolveFirst: (value: typeof faceSuggestion) => void = () => {}
      suggest.mockImplementationOnce(() => new Promise((resolve) => (resolveFirst = resolve)))
      suggest.mockResolvedValueOnce({
        x: 0.8,
        y: 0.3,
        source: 'saliency',
        faces: 0,
        candidates: [],
      })

      await store.setFile(photo('a.jpg'))
      await store.setFile(photo('b.jpg'))
      await vi.advanceTimersByTimeAsync(0)
      resolveFirst(faceSuggestion)
      await vi.advanceTimersByTimeAsync(0)

      expect([store.focusX, store.focusY]).toEqual([0.8, 0.3])
    })
  })

  describe('saved palettes', () => {
    it('lists them and loads one into the custom colours with its intensity', async () => {
      const { store } = await loadedStore()
      vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([savedPaletteFixture()])
      await store.load()

      store.select('saved:mia-1')

      expect(store.savedPalettes.map((p) => p.name)).toEqual(['Atardecer'])
      expect(store.isCustom).toBe(true)
      expect(store.customColors).toEqual({
        shadows: '#112233',
        midtones: '#aa5500',
        highlights: '#ffeedd',
      })
      expect(store.intensity).toBe(0.55)
      expect(store.activeSavedId).toBe('mia-1')
    })

    it('stops being the saved palette as soon as a colour is touched', async () => {
      const { store } = await loadedStore()
      vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([savedPaletteFixture()])
      await store.load()
      store.select('saved:mia-1')
      await vi.advanceTimersByTimeAsync(0)

      store.customColors.midtones = '#000000'
      await vi.advanceTimersByTimeAsync(0)

      expect(store.activeSavedId).toBeNull()
    })

    it('saves the current colours with a trimmed name and refreshes the list', async () => {
      const { store } = await loadedStore()
      const created = savedPaletteFixture({ id: 'nueva' })
      const create = vi.spyOn(api, 'createSavedPalette').mockResolvedValue(created)
      vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([created])
      store.select('custom')
      store.customColors = { shadows: '#000000', midtones: '#ff0000', highlights: '#ffffff' }
      store.intensity = 0.4

      expect(await store.saveCurrent('  Roja  ')).toBe(true)

      expect(create).toHaveBeenCalledWith({
        name: 'Roja',
        colors: { shadows: '#000000', midtones: '#ff0000', highlights: '#ffffff' },
        intensity: 0.4,
      })
      expect(store.savedPalettes).toHaveLength(1)
      expect(store.activeSavedId).toBe('nueva')
    })

    it('refuses an empty name without calling the API and shows API errors', async () => {
      const { store } = await loadedStore()
      const create = vi.spyOn(api, 'createSavedPalette')

      expect(await store.saveCurrent('   ')).toBe(false)
      expect(create).not.toHaveBeenCalled()
      expect(store.saveError).toContain('nombre')

      create.mockRejectedValue(new ApiError('http', 'Paleta no válida', 422))
      expect(await store.saveCurrent('Roja')).toBe(false)
      expect(store.saveError).toBe('Paleta no válida')
    })

    it('deletes one and refreshes the list', async () => {
      const { store } = await loadedStore()
      vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([savedPaletteFixture()])
      await store.load()
      store.select('saved:mia-1')
      const remove = vi.spyOn(api, 'deleteSavedPalette').mockResolvedValue()
      vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([])

      await store.deleteSaved('mia-1')

      expect(remove).toHaveBeenCalledWith('mia-1')
      expect(store.savedPalettes).toEqual([])
      expect(store.activeSavedId).toBeNull()
    })
  })
})

describe('effects store batch', () => {
  async function batchStore() {
    vi.spyOn(api, 'getEffectPalettes').mockResolvedValue(effectPalettesFixture)
    vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([])
    const store = useEffectsStore()
    await store.load()
    return store
  }

  it('sends every photo with the current palette and a spotlight without position', async () => {
    const store = await batchStore()
    const render = vi.spyOn(api, 'renderEffectBatch').mockResolvedValue(new Blob(['zip']))
    store.addBatchFiles([photo('a.png'), photo('b.png')])
    store.focusEnabled = true

    const zip = await store.renderBatch()

    expect(zip).not.toBeNull()
    const payload = render.mock.calls[0]![0]
    expect(payload.images.map((file) => file.name)).toEqual(['a.png', 'b.png'])
    expect(payload.palette).toBe(store.paletteId)
    expect(payload.spotlight).toEqual({
      size: store.focusSize,
      strength: store.focusStrength,
      ratio: 1,
      color: '#ffffff',
    })
  })

  it('goes without spotlight when it is off and keeps the error when the request fails', async () => {
    const store = await batchStore()
    const render = vi
      .spyOn(api, 'renderEffectBatch')
      .mockRejectedValue(new ApiError('http', 'rota.png: no es una imagen'))
    store.addBatchFiles([photo('rota.png')])

    expect(await store.renderBatch()).toBeNull()

    expect(render.mock.calls[0]![0].spotlight).toBeUndefined()
    expect(store.batchError).toBe('rota.png: no es una imagen')
    expect(store.batchBusy).toBe(false)
  })

  it('caps the batch and lets photos be removed', async () => {
    const store = await batchStore()
    store.addBatchFiles(Array.from({ length: 31 }, (_, i) => photo(`${i}.png`)))

    expect(store.batchFiles).toHaveLength(30)
    expect(store.batchError).toContain('30')

    store.removeBatchFile(0)
    expect(store.batchFiles).toHaveLength(29)
    expect(store.batchError).toBeNull()
  })
})
