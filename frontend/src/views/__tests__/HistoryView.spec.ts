import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import HistoryView from '../HistoryView.vue'
import HistoryDetailView from '../HistoryDetailView.vue'
import { generationFixture, jobFixture } from '@/__tests__/fixtures'
import { historyStatus } from '@/modules/history/labels'
import { api, apiBaseUrl, ApiError } from '@/services/api'
import { HISTORY_PAGE_SIZE, useHistoryStore } from '@/stores/history'
import type { GenerationResponse } from '@/types/api'

// HistoryDetailView reads the id with useRoute(); tests set it here.
const route = vi.hoisted(() => ({ params: { id: '' } }))
vi.mock('vue-router', async (importOriginal) => ({
  ...(await importOriginal<typeof import('vue-router')>()),
  useRoute: () => route,
}))

const output = { ...generationFixture().input, id: 'out-1', filename: 'foto-editada.png' }

function completed(id: string, prompt = `edición ${id}`): GenerationResponse {
  return generationFixture({
    id,
    prompt,
    job: jobFixture({ status: 'completed' }),
    output,
    output_thumbnail: { ...output, id: `thumb-${id}` },
    engine: { id: 'mock', name: 'Motor simulado', simulated: true },
    seed_used: 99,
    duration_ms: 2900,
  })
}

function page(items: GenerationResponse[], total = items.length, offset = 0) {
  return { items, total, limit: HISTORY_PAGE_SIZE, offset }
}

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

const mountList = async () => {
  const wrapper = mount(HistoryView, { global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return wrapper
}

describe('HistoryView', () => {
  it('invites to edit when there is nothing yet', async () => {
    vi.spyOn(api, 'getHistory').mockResolvedValue(page([]))

    expect((await mountList()).text()).toContain('Aún no hay ediciones')
  })

  it('shows each edit with its thumbnail, status and link', async () => {
    vi.spyOn(api, 'getHistory').mockResolvedValue(page([completed('a', 'cielo naranja')]))

    const wrapper = await mountList()

    expect(wrapper.text()).toContain('1 edición')
    expect(wrapper.text()).toContain('cielo naranja')
    expect(wrapper.text()).toContain('Completada')
    expect(wrapper.text()).toContain('Simulado')
    expect(wrapper.get('img').attributes('src')).toBe(`${apiBaseUrl}/assets/thumb-a`)
    expect(wrapper.getComponent(RouterLinkStub).props('to')).toBe('/history/a')
  })

  it('falls back to the dimmed original when there is no result', async () => {
    vi.spyOn(api, 'getHistory').mockResolvedValue(
      page([generationFixture({ job: jobFixture({ status: 'failed' }) })]),
    )

    const img = (await mountList()).get('img')
    expect(img.attributes('src')).toBe(`${apiBaseUrl}/assets/in-thumb-1`)
    expect(img.classes()).toContain('dimmed')
  })

  it('loads more pages and skips duplicates shifted in by new edits', async () => {
    const getHistory = vi
      .spyOn(api, 'getHistory')
      .mockResolvedValueOnce(page([completed('c'), completed('b')], 3))
      .mockResolvedValueOnce(page([completed('b'), completed('a')], 4, 2))

    const wrapper = await mountList()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Cargar más')!
      .trigger('click')
    await flushPromises()

    expect(getHistory).toHaveBeenLastCalledWith(HISTORY_PAGE_SIZE, 2)
    expect(wrapper.findAll('img')).toHaveLength(3)
  })

  it('reloads on every visit', async () => {
    const getHistory = vi.spyOn(api, 'getHistory').mockResolvedValue(page([]))

    ;(await mountList()).unmount()
    await mountList()

    expect(getHistory).toHaveBeenCalledTimes(2)
  })

  it('keeps the loaded items when a later page fails', async () => {
    vi.spyOn(api, 'getHistory')
      .mockResolvedValueOnce(page([completed('a')], 5))
      .mockRejectedValueOnce(new ApiError('network', 'No se pudo conectar con la API'))

    const wrapper = await mountList()
    await useHistoryStore().loadMore()
    await flushPromises()

    expect(wrapper.findAll('img')).toHaveLength(1)
    expect(wrapper.get('[role="alert"]').text()).toContain('No se pudo conectar')
  })
})

describe('HistoryView · delete one', () => {
  it('removes an edit after confirming, without reloading', async () => {
    vi.spyOn(api, 'getHistory').mockResolvedValue(page([completed('a'), completed('b')]))
    const deleteItem = vi.spyOn(api, 'deleteHistoryItem').mockResolvedValue({ deleted: 1 })

    const wrapper = await mountList()
    const item = wrapper.findAll('.item').find((i) => i.text().includes('edición a'))!
    await item.get('.trigger').trigger('click')
    expect(deleteItem).not.toHaveBeenCalled()
    await item
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar')!
      .trigger('click')
    await flushPromises()

    expect(deleteItem).toHaveBeenCalledWith('a')
    expect(wrapper.findAll('.item')).toHaveLength(1)
    expect(wrapper.text()).toContain('1 edición')
  })

  it('keeps the edit when the confirmation is dismissed', async () => {
    vi.spyOn(api, 'getHistory').mockResolvedValue(page([completed('a')]))
    const deleteItem = vi.spyOn(api, 'deleteHistoryItem').mockResolvedValue({ deleted: 1 })

    const wrapper = await mountList()
    await wrapper.get('.trigger').trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'No')!
      .trigger('click')

    expect(deleteItem).not.toHaveBeenCalled()
    expect(wrapper.findAll('.item')).toHaveLength(1)
  })

  it('shows the API refusal when the job is not finished', async () => {
    vi.spyOn(api, 'getHistory').mockResolvedValue(page([completed('a')]))
    vi.spyOn(api, 'deleteHistoryItem').mockRejectedValue(
      new ApiError('http', 'Esta edición está en marcha; cancérala o espera a que termine.', 409),
    )

    const wrapper = await mountList()
    await wrapper.get('.trigger').trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar')!
      .trigger('click')
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('en marcha')
    expect(wrapper.findAll('.item')).toHaveLength(1)
  })
})

describe('HistoryView · delete all', () => {
  it('clears the history after confirming and reloads', async () => {
    const getHistory = vi
      .spyOn(api, 'getHistory')
      .mockResolvedValueOnce(page([completed('a')]))
      .mockResolvedValue(page([]))
    vi.spyOn(api, 'clearHistory').mockResolvedValue({ deleted: 1 })

    const wrapper = await mountList()
    expect(getHistory).toHaveBeenCalledTimes(1)
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Borrar todas')!
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar todo')!
      .trigger('click')
    await flushPromises()

    expect(api.clearHistory).toHaveBeenCalledTimes(1)
    expect(getHistory).toHaveBeenCalledTimes(2) // the store reloads from the API
    expect(wrapper.text()).toContain('Aún no hay ediciones')
  })

  it('keeps everything when the clear is dismissed', async () => {
    vi.spyOn(api, 'getHistory').mockResolvedValue(page([completed('a')]))
    const clearHistory = vi.spyOn(api, 'clearHistory').mockResolvedValue({ deleted: 0 })

    const wrapper = await mountList()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Borrar todas')!
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'No')!
      .trigger('click')

    expect(clearHistory).not.toHaveBeenCalled()
    expect(wrapper.findAll('.item')).toHaveLength(1)
  })

  it('shows the API refusal when a job is running', async () => {
    vi.spyOn(api, 'getHistory').mockResolvedValue(page([completed('a')]))
    vi.spyOn(api, 'clearHistory').mockRejectedValue(
      new ApiError(
        'http',
        'Hay ediciones en marcha; cancéralas o espera antes de borrar todo.',
        409,
      ),
    )

    const wrapper = await mountList()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Borrar todas')!
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar todo')!
      .trigger('click')
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('ediciones en marcha')
    expect(wrapper.findAll('.item')).toHaveLength(1)
  })
})

describe('HistoryDetailView', () => {
  async function mountDetail(item: GenerationResponse) {
    route.params.id = item.id
    const getItem = vi.spyOn(api, 'getHistoryItem').mockResolvedValue(item)
    const wrapper = mount(HistoryDetailView, { global: { stubs: { RouterLink: RouterLinkStub } } })
    await flushPromises()
    return { wrapper, getItem }
  }

  it('compares original and result and offers the download', async () => {
    const { wrapper, getItem } = await mountDetail(completed('a', 'cielo naranja'))

    expect(getItem).toHaveBeenCalledWith('a')
    expect(wrapper.find('.compare').exists()).toBe(true)
    expect(wrapper.text()).toContain('cielo naranja')
    expect(wrapper.text()).toContain('Motor simulado')
    expect(wrapper.text()).toContain('99')
    expect(wrapper.get('a[download]').attributes('href')).toBe(
      `${apiBaseUrl}/assets/out-1?download=true`,
    )
  })

  it('explains why an edit failed', async () => {
    const { wrapper } = await mountDetail(
      generationFixture({
        id: 'a',
        job: jobFixture({
          status: 'failed',
          error: { kind: 'interrupted', message: 'La aplicación se cerró antes de terminar.' },
        }),
      }),
    )

    expect(wrapper.find('.compare').exists()).toBe(false)
    expect(wrapper.text()).toContain('La aplicación se cerró antes de terminar.')
    expect(wrapper.text()).toContain('Vuelve a lanzarla desde el editor.')
    expect(wrapper.text()).toContain('Interrumpida')
  })
})

describe('historyStatus', () => {
  it.each([
    [jobFixture({ status: 'completed' }), 'Completada'],
    [jobFixture({ status: 'cancelled' }), 'Cancelada'],
    [jobFixture({ status: 'failed', error: { kind: 'inference', message: '' } }), 'Falló'],
    [jobFixture({ status: 'failed', error: { kind: 'interrupted', message: '' } }), 'Interrumpida'],
    [jobFixture({ status: 'running' }), 'En curso'],
  ])('%#: %s', (job, label) => {
    expect(historyStatus(generationFixture({ job })).label).toBe(label)
  })
})
