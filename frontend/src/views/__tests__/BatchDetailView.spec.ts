import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import BatchDetailView from '../BatchDetailView.vue'
import {
  batchFixture,
  batchItemFixture,
  effectPalettesFixture,
  presetFixture,
} from '@/__tests__/fixtures'
import { api } from '@/services/api'

vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRoute: () => ({ params: { id: 'batch-1' } }),
  useRouter: () => ({ push: vi.fn<(path: string) => Promise<void>>() }),
}))

beforeEach(() => {
  setActivePinia(createPinia())
  vi.spyOn(api, 'getPresets').mockResolvedValue([presetFixture()])
  vi.spyOn(api, 'getEffectPalettes').mockResolvedValue(effectPalettesFixture)
  vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([])
})

afterEach(() => {
  vi.restoreAllMocks()
})

const mountDetail = async () => {
  const wrapper = mount(BatchDetailView, { global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return wrapper
}

describe('BatchDetailView', () => {
  it('shows each image before and after, with its reference and status', async () => {
    vi.spyOn(api, 'getBatch').mockResolvedValue(
      batchFixture({
        status: 'partial',
        total: 2,
        failed: 1,
        items: [
          batchItemFixture(),
          batchItemFixture({
            id: 'item-2',
            external_ref: 'cc-img-2',
            status: 'failed',
            output_asset_id: null,
            output_thumbnail_id: null,
            error_kind: 'interrupted',
            error_message: 'La aplicación se cerró antes de terminar esta edición.',
          }),
        ],
      }),
    )

    const wrapper = await mountDetail()

    expect(wrapper.text()).toContain('Artículo 42')
    expect(wrapper.text()).toContain('Terminado con fallos')
    expect(wrapper.text()).toContain('Ámbar 66 %')
    expect(wrapper.text()).toContain('cc-img-1')
    expect(wrapper.text()).toContain('La aplicación se cerró')
    expect(wrapper.findAll('img[alt="Después"]')).toHaveLength(1)
    expect(wrapper.find('a[href$="/assets/out-1?download=true"]').exists()).toBe(true)
  })

  it('offers to cancel a running batch', async () => {
    vi.spyOn(api, 'getBatch').mockResolvedValue(
      batchFixture({
        status: 'running',
        estimated_seconds_remaining: 780,
        items: [batchItemFixture({ status: 'running', step: 3, total_steps: 8 })],
      }),
    )
    const cancel = vi.spyOn(api, 'cancelBatch').mockResolvedValue(batchFixture())

    const wrapper = await mountDetail()
    expect(wrapper.text()).toContain('Paso 3 de 8')
    expect(wrapper.text()).toContain('Quedan ~13 min')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Cancelar lote')!
      .trigger('click')

    expect(cancel).toHaveBeenCalledWith('batch-1')
    wrapper.unmount()
  })

  it('retouches one image with its own treatment', async () => {
    vi.spyOn(api, 'getBatch').mockResolvedValue(batchFixture())
    const rerun = vi.spyOn(api, 'rerunBatchItem').mockResolvedValue(batchItemFixture())

    const wrapper = await mountDetail()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Retocar esta imagen')!
      .trigger('click')
    await wrapper.get('select[id$="-angle"]').setValue('right45')
    await wrapper.get('form[aria-label="Retocar esta imagen"]').trigger('submit')
    await flushPromises()

    expect(rerun).toHaveBeenCalledWith('batch-1', 'item-1', {
      angle: 'right45',
      effect: { palette: 'ambar', colors: null, intensity: 0.66, foci: [], protect_subject: 0 },
    })
  })
})
