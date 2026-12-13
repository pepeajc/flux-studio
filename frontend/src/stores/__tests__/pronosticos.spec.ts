import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'

import { usePronosticosStore } from '../pronosticos'
import { pronosticoTeamsFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'

function pngBlob(): Blob {
  return new Blob([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], { type: 'image/png' })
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
      left_color: '#ff0000',
    })

    store.resetColors()
    await nextTick()
    expect(render).toHaveBeenLastCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'diagonal',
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
    })
  })
})
