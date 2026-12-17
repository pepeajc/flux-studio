import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'

import { usePronosticosStore } from '../pronosticos'
import { pronosticoTeamsFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'

function pngBlob(): Blob {
  return new Blob([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], { type: 'image/png' })
}

/** The text fields the store always sends; `text: null` means no text. */
const NO_TEXT = {
  text: null,
  text_size: 1,
  text_x: 0,
  text_y: 0,
  text_color: '#ffffff',
}

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('pronosticos store', () => {
  it('picks a default matchup and renders it on load', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()

    await store.load()
    await nextTick()

    expect(store.left).toBe('los-angeles-lakers')
    expect(store.right).toBe('boston-celtics')
    expect(render).toHaveBeenCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'diagonal',
      gradient: false,
      ...NO_TEXT,
    })
    expect(store.previewUrl).toMatch(/^blob:/)
    expect(store.rendering).toBe(false)
  })

  it('re-renders when the format changes', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()
    await store.load()
    await nextTick()

    store.aspect = '1:1'
    await nextTick()

    expect(render).toHaveBeenLastCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '1:1',
      split: 'diagonal',
      gradient: false,
      ...NO_TEXT,
    })
  })

  it('swaps the two sides and renders the new matchup', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()
    await store.load()
    await nextTick()

    store.swap()
    await nextTick()

    expect(store.left).toBe('boston-celtics')
    expect(store.right).toBe('los-angeles-lakers')
    expect(render).toHaveBeenLastCalledWith({
      left: 'boston-celtics',
      right: 'los-angeles-lakers',
      aspect: '16:9',
      split: 'diagonal',
      gradient: false,
      ...NO_TEXT,
    })
  })

  it('reports a render error and keeps no preview', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    vi.spyOn(api, 'renderPronostico').mockRejectedValue(
      new ApiError('http', 'Falta el logo normalizado de Boston Celtics.'),
    )
    const store = usePronosticosStore()

    await store.load()
    await nextTick()

    expect(store.renderError).toBe('Falta el logo normalizado de Boston Celtics.')
    expect(store.previewUrl).toBeNull()
    expect(store.rendering).toBe(false)
  })

  it('does not render without two teams that have a logo', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue({
      aspects: pronosticoTeamsFixture.aspects,
      splits: pronosticoTeamsFixture.splits,
      teams: pronosticoTeamsFixture.teams.filter((team) => team.slug === 'los-angeles-lakers'),
    })
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()

    await store.load()
    await nextTick()

    expect(store.availableTeams).toHaveLength(1)
    expect(store.canRender).toBe(false)
    expect(render).not.toHaveBeenCalled()
  })

  it('revokes the preview object URL', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const revoke = vi.spyOn(URL, 'revokeObjectURL')
    const store = usePronosticosStore()
    await store.load()
    await nextTick()
    const url = store.previewUrl

    store.releasePreview()

    expect(revoke).toHaveBeenCalledWith(url)
    expect(store.previewUrl).toBeNull()
  })

  it('renders again on a revisit when the selection did not change', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()

    await store.load()
    await nextTick()
    store.releasePreview()
    await store.load()
    await nextTick()

    expect(render).toHaveBeenCalledTimes(2)
    expect(store.previewUrl).toMatch(/^blob:/)
  })

  it('re-renders with the chosen split', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()
    await store.load()
    await nextTick()

    store.split = 'zigzag'
    await nextTick()

    expect(render).toHaveBeenLastCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'zigzag',
      gradient: false,
      ...NO_TEXT,
    })
  })

  it('sends a custom colour only when it differs from the team default', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()
    await store.load()
    await nextTick()

    store.leftColor = '#ff0000'
    await nextTick()
    expect(render).toHaveBeenLastCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'diagonal',
      gradient: false,
      ...NO_TEXT,
      left_color: '#ff0000',
    })

    store.resetColors()
    await nextTick()
    expect(render).toHaveBeenLastCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'diagonal',
      gradient: false,
      ...NO_TEXT,
    })
  })

  it('starts the new team colour when a side changes', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()
    await store.load()
    await nextTick()
    store.leftColor = '#ff0000'
    await nextTick()

    store.left = 'golden-state-warriors'
    await nextTick()

    expect(store.leftColor).toBe('#1D428A')
    expect(render).toHaveBeenLastCalledWith({
      left: 'golden-state-warriors',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'diagonal',
      gradient: false,
      ...NO_TEXT,
    })
  })
})

describe('pronosticos store batch', () => {
  const running = { id: 'b1', status: 'running' as const, total: 3, done: 1, error: null }

  async function batchStore() {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()
    await store.load()
    await nextTick()
    return store
  }

  it('counts the pairs of the chosen teams and picks all or none', async () => {
    const store = await batchStore()

    store.selectAllBatchTeams(true)
    const n = store.availableTeams.length
    expect(store.batchTeams).toHaveLength(n)
    expect(store.batchPairs).toBe((n * (n - 1)) / 2)

    store.selectAllBatchTeams(false)
    store.toggleBatchTeam('boston-celtics')
    store.toggleBatchTeam('los-angeles-lakers')
    expect(store.batchPairs).toBe(1)
    store.toggleBatchTeam('boston-celtics')
    expect(store.batchTeams).toEqual(['los-angeles-lakers'])
  })

  it('starts the batch, follows its progress and stops when it completes', async () => {
    vi.useFakeTimers()
    try {
      const store = await batchStore()
      const start = vi.spyOn(api, 'startPronosticoBatch').mockResolvedValue({ ...running, done: 0 })
      const get = vi
        .spyOn(api, 'getPronosticoBatch')
        .mockResolvedValueOnce(running)
        .mockResolvedValueOnce({ ...running, status: 'completed', done: 3 })
      store.aspect = '1:1'
      store.toggleBatchTeam('boston-celtics')
      store.toggleBatchTeam('los-angeles-lakers')

      await store.startBatch()
      expect(start).toHaveBeenCalledWith({
        teams: ['boston-celtics', 'los-angeles-lakers'],
        aspect: '1:1',
        split: 'diagonal',
        gradient: false,
        both_orders: false,
        ...NO_TEXT,
      })
      expect(store.batchRunning).toBe(true)

      await vi.advanceTimersByTimeAsync(500)
      expect(store.batch?.done).toBe(1)
      await vi.advanceTimersByTimeAsync(500)
      expect(store.batch?.status).toBe('completed')

      await vi.advanceTimersByTimeAsync(2000)
      expect(get).toHaveBeenCalledTimes(2) // no polling after it finished
    } finally {
      vi.useRealTimers()
    }
  })

  it('does not start with fewer than two teams and shows a start error', async () => {
    const store = await batchStore()
    const start = vi
      .spyOn(api, 'startPronosticoBatch')
      .mockRejectedValue(new ApiError('http', 'Ya hay un lote en marcha.'))

    store.toggleBatchTeam('boston-celtics')
    await store.startBatch()
    expect(start).not.toHaveBeenCalled()

    store.toggleBatchTeam('los-angeles-lakers')
    await store.startBatch()
    expect(store.batchError).toBe('Ya hay un lote en marcha.')
    expect(store.batch).toBeNull()
  })

  it('downloads the ZIP only when the batch is completed', async () => {
    vi.useFakeTimers()
    try {
      const store = await batchStore()
      const download = vi.spyOn(api, 'downloadPronosticoBatch').mockResolvedValue(new Blob(['z']))
      vi.spyOn(api, 'startPronosticoBatch').mockResolvedValue(running)
      vi.spyOn(api, 'getPronosticoBatch').mockResolvedValue({
        ...running,
        status: 'completed',
        done: 3,
      })
      store.selectAllBatchTeams(true)
      await store.startBatch()

      expect(await store.downloadBatch()).toBeNull()
      expect(download).not.toHaveBeenCalled()

      await vi.advanceTimersByTimeAsync(500)
      expect(await store.downloadBatch()).toBeInstanceOf(Blob)
      expect(download).toHaveBeenCalledWith('b1')
    } finally {
      vi.useRealTimers()
    }
  })

  it('cancels a running batch and keeps following it until it stops', async () => {
    vi.useFakeTimers()
    try {
      const store = await batchStore()
      vi.spyOn(api, 'startPronosticoBatch').mockResolvedValue(running)
      const discard = vi.spyOn(api, 'discardPronosticoBatch').mockResolvedValue()
      vi.spyOn(api, 'getPronosticoBatch').mockResolvedValue({ ...running, status: 'cancelled' })
      store.selectAllBatchTeams(true)
      await store.startBatch()

      await store.cancelBatch()

      expect(discard).toHaveBeenCalledWith('b1')
      expect(store.batch?.status).toBe('cancelled')
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('pronosticos store gradient', () => {
  it('sends the gradient flag and re-renders when it changes', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()
    await store.load()
    await nextTick()
    expect(render.mock.calls[0]![0].gradient).toBe(false)

    store.gradient = true
    await nextTick()
    await nextTick()

    expect(render).toHaveBeenCalledTimes(2)
    expect(render.mock.calls[1]![0].gradient).toBe(true)
  })
})

describe('usePronosticosStore text and both orders', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('sends the centre text after a short pause, not on every change', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    const render = vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const store = usePronosticosStore()
    await store.load()
    await nextTick()
    render.mockClear()

    store.text = 'V'
    store.text = ' VS\n17 dic '
    store.textSize = 150
    store.textX = 10
    store.textY = -20
    store.textColor = '#000000'
    await vi.advanceTimersByTimeAsync(100)
    expect(render).not.toHaveBeenCalled()

    await vi.advanceTimersByTimeAsync(300)
    expect(render).toHaveBeenCalledTimes(1)
    expect(render).toHaveBeenLastCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'diagonal',
      gradient: false,
      text: 'VS\n17 dic',
      text_size: 1.5,
      text_x: 0.1,
      text_y: -0.2,
      text_color: '#000000',
    })

    store.resetTextPosition()
    expect([store.textSize, store.textX, store.textY]).toEqual([100, 0, 0])
  })

  it('counts both orders in the batch and sends the option with the text', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const running = { id: 'b1', status: 'running' as const, total: 2, done: 0, error: null }
    const start = vi.spyOn(api, 'startPronosticoBatch').mockResolvedValue(running)
    vi.spyOn(api, 'getPronosticoBatch').mockResolvedValue(running)
    const store = usePronosticosStore()
    await store.load()
    store.toggleBatchTeam('boston-celtics')
    store.toggleBatchTeam('los-angeles-lakers')
    expect(store.batchPairs).toBe(1)

    store.bothOrders = true
    store.text = 'VS'
    expect(store.batchPairs).toBe(2)

    await store.startBatch()
    expect(start).toHaveBeenCalledWith({
      teams: ['boston-celtics', 'los-angeles-lakers'],
      aspect: '16:9',
      split: 'diagonal',
      gradient: false,
      both_orders: true,
      ...NO_TEXT,
      text: 'VS',
    })
    store.release()
  })
})
