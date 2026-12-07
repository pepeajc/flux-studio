import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import DatasetsView from '../DatasetsView.vue'
import { datasetFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'
import type { DatasetResponse } from '@/types/api'

function page(items: DatasetResponse[], total = items.length, offset = 0) {
  return { items, total, limit: 24, offset }
}

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

const mountList = async () => {
  const wrapper = mount(DatasetsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return wrapper
}

describe('DatasetsView', () => {
  it('explains what a dataset is when there is nothing yet', async () => {
    vi.spyOn(api, 'getDatasets').mockResolvedValue(page([]))

    expect((await mountList()).text()).toContain('Aún no hay datasets')
  })

  it('shows each dataset with its mode, image count and link', async () => {
    vi.spyOn(api, 'getDatasets').mockResolvedValue(
      page([
        datasetFixture({ name: 'retratos estudio', item_count: 3 }),
        datasetFixture({ id: 'ds-2', name: 'fondos', mode: 'edit', item_count: 1 }),
      ]),
    )

    const wrapper = await mountList()
    const links = wrapper.findAllComponents(RouterLinkStub)

    expect(wrapper.text()).toContain('2 datasets')
    expect(wrapper.text()).toContain('retratos estudio')
    expect(wrapper.text()).toContain('3 imágenes')
    expect(wrapper.text()).toContain('Texto a imagen')
    expect(wrapper.text()).toContain('Edición')
    expect(links.some((link) => link.props('to') === '/lora/datasets/ds-1')).toBe(true)
  })

  it('creates a dataset with the chosen mode and reloads', async () => {
    const getDatasets = vi
      .spyOn(api, 'getDatasets')
      .mockResolvedValueOnce(page([]))
      .mockResolvedValue(page([datasetFixture()]))
    const createDataset = vi.spyOn(api, 'createDataset').mockResolvedValue(datasetFixture())

    const wrapper = await mountList()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Nuevo dataset')!
      .trigger('click')
    await wrapper.get('#dataset-name').setValue('retratos estudio')
    await wrapper.get('form.create').trigger('submit')
    await flushPromises()

    expect(createDataset).toHaveBeenCalledWith({
      name: 'retratos estudio',
      mode: 'txt2img',
      notes: null,
    })
    expect(getDatasets).toHaveBeenCalledTimes(2) // the store reloads after creating
    expect(wrapper.text()).toContain('retratos estudio')
    expect(wrapper.text()).not.toContain('Crear dataset') // the form closed
  })

  it('creates an edit dataset with its notes', async () => {
    vi.spyOn(api, 'getDatasets').mockResolvedValue(page([]))
    const createDataset = vi.spyOn(api, 'createDataset').mockResolvedValue(datasetFixture())

    const wrapper = await mountList()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Nuevo dataset')!
      .trigger('click')
    await wrapper.get('#dataset-name').setValue('fondos')
    await wrapper.find('input[value="edit"]').setValue()
    await wrapper.get('#dataset-notes').setValue('fondos de estudio')
    await wrapper.get('form.create').trigger('submit')
    await flushPromises()

    expect(createDataset).toHaveBeenCalledWith({
      name: 'fondos',
      mode: 'edit',
      notes: 'fondos de estudio',
    })
  })

  it('shows the API message when creation fails', async () => {
    vi.spyOn(api, 'getDatasets').mockResolvedValue(page([]))
    vi.spyOn(api, 'createDataset').mockRejectedValue(new ApiError('http', 'Nombre duplicado', 422))

    const wrapper = await mountList()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Nuevo dataset')!
      .trigger('click')
    await wrapper.get('#dataset-name').setValue('repetido')
    await wrapper.get('form.create').trigger('submit')
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('Nombre duplicado')
    expect(wrapper.text()).toContain('Crear dataset') // the form stays open
  })

  it('reloads on every visit', async () => {
    const getDatasets = vi.spyOn(api, 'getDatasets').mockResolvedValue(page([]))

    ;(await mountList()).unmount()
    await mountList()

    expect(getDatasets).toHaveBeenCalledTimes(2)
  })
})

describe('DatasetsView · delete one', () => {
  it('removes a dataset after confirming, without reloading', async () => {
    vi.spyOn(api, 'getDatasets').mockResolvedValue(
      page([datasetFixture(), datasetFixture({ id: 'ds-2', name: 'fondos' })]),
    )
    const deleteDataset = vi.spyOn(api, 'deleteDataset').mockResolvedValue({ deleted: 3 })

    const wrapper = await mountList()
    const card = wrapper.findAll('.item').find((i) => i.text().includes('retratos estudio'))!
    await card.get('button').trigger('click') // Borrar
    expect(deleteDataset).not.toHaveBeenCalled()
    await card
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar')!
      .trigger('click')
    await flushPromises()

    expect(deleteDataset).toHaveBeenCalledWith('ds-1')
    expect(wrapper.findAll('.item')).toHaveLength(1)
    expect(wrapper.text()).toContain('1 dataset')
  })

  it('keeps the dataset when the confirmation is dismissed', async () => {
    vi.spyOn(api, 'getDatasets').mockResolvedValue(page([datasetFixture()]))
    const deleteDataset = vi.spyOn(api, 'deleteDataset').mockResolvedValue({ deleted: 1 })

    const wrapper = await mountList()
    await wrapper.get('.overlay button').trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'No')!
      .trigger('click')

    expect(deleteDataset).not.toHaveBeenCalled()
    expect(wrapper.findAll('.item')).toHaveLength(1)
  })

  it('shows the API refusal while a training uses the dataset', async () => {
    vi.spyOn(api, 'getDatasets').mockResolvedValue(page([datasetFixture()]))
    vi.spyOn(api, 'deleteDataset').mockRejectedValue(
      new ApiError('http', 'Hay entrenamientos que usan este dataset.', 409),
    )

    const wrapper = await mountList()
    await wrapper.get('.overlay button').trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar')!
      .trigger('click')
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('entrenamientos que usan')
    expect(wrapper.findAll('.item')).toHaveLength(1)
  })
})
