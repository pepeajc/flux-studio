import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import DatasetDetailView from '../DatasetDetailView.vue'
import { datasetFixture, datasetItemFixture, imageFile } from '@/__tests__/fixtures'
import ImagePickerButton from '@/modules/editor/ImagePickerButton.vue'
import { api, apiBaseUrl, ApiError } from '@/services/api'
import type { AssetInfo } from '@/types/api'

// DatasetDetailView reads the id with useRoute(); tests set it here.
const route = vi.hoisted(() => ({ params: { id: '' } }))
vi.mock('vue-router', async (importOriginal) => ({
  ...(await importOriginal<typeof import('vue-router')>()),
  useRoute: () => route,
}))

const target: AssetInfo = {
  id: 'target-1',
  mime_type: 'image/png',
  width: 512,
  height: 512,
  size_bytes: 2000,
  filename: 'objetivo.png',
}

const thumb = { ...target, id: 'thumb-1', mime_type: 'image/webp', filename: 'miniatura.webp' }

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.mocked(URL.revokeObjectURL).mockClear()
})

async function mountDetail(mode: 'txt2img' | 'edit' = 'txt2img') {
  route.params.id = 'ds-1'
  vi.spyOn(api, 'getDataset').mockResolvedValue(
    datasetFixture({ mode, item_count: 1, notes: 'retratos' }),
  )
  vi.spyOn(api, 'getDatasetItems').mockResolvedValue({
    items: [
      datasetItemFixture({
        target,
        target_thumbnail: thumb,
        context: mode === 'edit' ? { ...target, id: 'context-1' } : null,
        context_thumbnail: mode === 'edit' ? { ...thumb, id: 'context-thumb-1' } : null,
      }),
    ],
    total: 1,
    limit: 100,
    offset: 0,
  })

  const wrapper = mount(DatasetDetailView, { global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return wrapper
}

describe('DatasetDetailView', () => {
  it('shows the dataset facts and its items with thumbnails and captions', async () => {
    const wrapper = await mountDetail()
    const img = wrapper.get('img.target')

    expect(wrapper.text()).toContain('retratos estudio')
    expect(wrapper.text()).toContain('retratos')
    expect(wrapper.text()).toContain('retrato de estudio')
    expect(img.attributes('src')).toBe(`${apiBaseUrl}/assets/thumb-1`)
  })

  it('shows context and result for an edit dataset', async () => {
    const wrapper = await mountDetail('edit')

    expect(wrapper.text()).toContain('Edición')
    expect(wrapper.findAll('img')).toHaveLength(2)
    expect(wrapper.get('img.context').attributes('src')).toBe(
      `${apiBaseUrl}/assets/context-thumb-1`,
    )
  })

  it('adds a txt2img image with its caption', async () => {
    const getDataset = vi.spyOn(api, 'getDataset')
    const getDatasetItems = vi.spyOn(api, 'getDatasetItems')
    const addDatasetItem = vi.spyOn(api, 'addDatasetItem').mockResolvedValue(datasetItemFixture())

    const wrapper = await mountDetail()
    const picker = wrapper.findComponent(ImagePickerButton)
    await picker.vm.$emit('select', imageFile('foto.png'))
    await wrapper.get('#item-caption').setValue('retrato de estudio')
    await wrapper.get('form.add').trigger('submit')
    await flushPromises()

    expect(addDatasetItem).toHaveBeenCalledTimes(1)
    const form = addDatasetItem.mock.calls[0]![1] as FormData
    expect(form.get('caption')).toBe('retrato de estudio')
    expect(form.get('image')).toBeInstanceOf(File)
    expect(form.has('context')).toBe(false)
    expect(getDataset).toHaveBeenCalledTimes(2) // facts and grid reload after the upload
    expect(getDatasetItems).toHaveBeenCalledTimes(2)
    expect(vi.mocked(URL.revokeObjectURL)).toHaveBeenCalled()
  })

  it('adds context and instruction in edit mode', async () => {
    const addDatasetItem = vi.spyOn(api, 'addDatasetItem').mockResolvedValue(datasetItemFixture())

    const wrapper = await mountDetail('edit')
    const pickers = wrapper.findAllComponents(ImagePickerButton)
    await pickers[0]!.vm.$emit('select', imageFile('contexto.png'))
    await pickers[1]!.vm.$emit('select', imageFile('resultado.png'))
    await wrapper.get('#item-caption').setValue('fondo atardecer')
    await wrapper.get('form.add').trigger('submit')
    await flushPromises()

    const form = addDatasetItem.mock.calls[0]![1] as FormData
    expect(form.get('caption')).toBe('fondo atardecer')
    expect(form.get('image')).toBeInstanceOf(File)
    expect(form.get('context')).toBeInstanceOf(File)
  })

  it('shows the API message when the upload fails', async () => {
    vi.spyOn(api, 'addDatasetItem').mockRejectedValue(
      new ApiError('http', 'La imagen supera el límite de 20 MB.', 413),
    )

    const wrapper = await mountDetail()
    await wrapper.findComponent(ImagePickerButton).vm.$emit('select', imageFile())
    await wrapper.get('#item-caption').setValue('retrato')
    await wrapper.get('form.add').trigger('submit')
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('20 MB')
  })

  it('deletes an item after confirming and reloads the counts', async () => {
    const getDataset = vi.spyOn(api, 'getDataset')
    const deleteDatasetItem = vi.spyOn(api, 'deleteDatasetItem').mockResolvedValue({ deleted: 2 })

    const wrapper = await mountDetail()
    await wrapper.get('.overlay button').trigger('click')
    expect(deleteDatasetItem).not.toHaveBeenCalled()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar')!
      .trigger('click')
    await flushPromises()

    expect(deleteDatasetItem).toHaveBeenCalledWith('ds-1', 'item-1')
    expect(getDataset).toHaveBeenCalledTimes(2)
  })

  it('exports the dataset and reports how many images were written', async () => {
    const exportDataset = vi
      .spyOn(api, 'exportDataset')
      .mockResolvedValue({ dataset_id: 'ds-1', mode: 'txt2img', items: 3 })

    const wrapper = await mountDetail()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Exportar a mflux')!
      .trigger('click')
    await flushPromises()

    expect(exportDataset).toHaveBeenCalledWith('ds-1')
    expect(wrapper.get('[role="status"]').text()).toContain('Exportadas 3 imágenes')
  })

  it('deletes the whole dataset after confirming and goes back', async () => {
    const back = vi.spyOn(window.history, 'back').mockImplementation(() => {})
    const deleteDataset = vi.spyOn(api, 'deleteDataset').mockResolvedValue({ deleted: 2 })

    const wrapper = await mountDetail()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Borrar dataset')!
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar todo')!
      .trigger('click')
    await flushPromises()

    expect(deleteDataset).toHaveBeenCalledWith('ds-1')
    expect(back).toHaveBeenCalled()
  })

  it('shows the API refusal while a training uses the dataset', async () => {
    vi.spyOn(api, 'deleteDataset').mockRejectedValue(
      new ApiError('http', 'Hay entrenamientos que usan este dataset.', 409),
    )

    const wrapper = await mountDetail()
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Borrar dataset')!
      .trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Sí, borrar todo')!
      .trigger('click')
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('entrenamientos que usan')
  })
})
