import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'

import HistoryDetailView from '../HistoryDetailView.vue'
import { generationFixture, imageFile } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'
import { useEditorStore } from '@/stores/editor'
import { useEffectsStore } from '@/stores/effects'

const output = {
  id: 'out-1',
  mime_type: 'image/png',
  width: 1200,
  height: 800,
  size_bytes: 1000,
  filename: 'resultado.png',
}

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

async function mountDetail(generation = generationFixture({ output })) {
  vi.spyOn(api, 'getHistoryItem').mockResolvedValue(generation)
  vi.spyOn(api, 'getLoras').mockResolvedValue([])
  vi.spyOn(api, 'fetchAssetFile').mockResolvedValue(imageFile('resultado.png'))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/history', component: { template: '<div />' } },
      { path: '/history/:id', component: HistoryDetailView },
      { path: '/editor', component: { template: '<div />' } },
      { path: '/efectos', component: { template: '<div />' } },
    ],
  })
  await router.push('/history/gen-1')
  const wrapper = mount(HistoryDetailView, { global: { plugins: [router] } })
  await flushPromises()
  const button = (label: string) => wrapper.findAll('button').find((b) => b.text() === label)
  return { wrapper, router, button }
}

describe('HistoryDetailView reopening', () => {
  it('continues from the result and opens the editor', async () => {
    const { router, button } = await mountDetail()

    await button('Seguir editando el resultado')!.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/editor')
    expect(useEditorStore().image?.file.name).toBe('resultado.png')
  })

  it('repeats from the original with its instruction', async () => {
    const { router, button } = await mountDetail()

    await button('Repetir con otros ajustes')!.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/editor')
    expect(useEditorStore().prompt).toBe('cambia el cielo')
  })

  it('sends the result to Efectos to colour it', async () => {
    vi.spyOn(api, 'suggestEffectFocus').mockRejectedValue(new Error('x'))
    vi.spyOn(api, 'getEffectPalettes').mockResolvedValue({
      palettes: [],
      default_focus_size: 0.2,
      default_focus_strength: 0.6,
    } as never)
    const { router, button } = await mountDetail()

    await button('Aplicar efecto de color')!.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/efectos')
    expect(useEffectsStore().image?.file.name).toBe('resultado.png')
  })

  it('offers only to repeat when the edit has no result', async () => {
    const { button } = await mountDetail(generationFixture())

    expect(button('Seguir editando el resultado')).toBeUndefined()
    expect(button('Repetir con otros ajustes')).toBeDefined()
  })

  it('shows the error and stays put when the image cannot be downloaded', async () => {
    const { wrapper, router, button } = await mountDetail()
    vi.spyOn(api, 'fetchAssetFile').mockRejectedValue(new ApiError('network', 'sin conexión'))

    await button('Seguir editando el resultado')!.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/history/gen-1')
    expect(wrapper.get('[role="alert"]').text()).toContain('sin conexión')
  })

  it('is disabled while an edit runs in the editor', async () => {
    const { button } = await mountDetail()
    useEditorStore().job = { status: 'active', progress: { status: 'running' } }
    await flushPromises()

    expect(button('Repetir con otros ajustes')!.attributes('disabled')).toBeDefined()
  })
})
