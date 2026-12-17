import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import EfectosView from '../EfectosView.vue'
import { useEffectsStore } from '@/stores/effects'
import { effectPalettesFixture, savedPaletteFixture } from '@/__tests__/fixtures'
import { api } from '@/services/api'

function pngBlob(): Blob {
  return new Blob([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], { type: 'image/png' })
}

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
  vi.spyOn(api, 'getEffectPalettes').mockResolvedValue(effectPalettesFixture)
  vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([])
  vi.spyOn(api, 'renderEffect').mockResolvedValue(pngBlob())
  vi.spyOn(api, 'suggestEffectFocus').mockResolvedValue({
    x: 0.4,
    y: 0.2,
    source: 'face',
    faces: 2,
    candidates: [],
  })
})

afterEach(() => {
  vi.restoreAllMocks()
})

async function mountView() {
  const wrapper = mount(EfectosView)
  await flushPromises()
  return wrapper
}

async function chooseFile() {
  const store = useEffectsStore()
  await store.setFile(new File([new Uint8Array(512)], 'jugada.jpg', { type: 'image/jpeg' }))
  await flushPromises()
  return store
}

describe('EfectosView', () => {
  it('lists the palettes plus the custom one, the first selected', async () => {
    const wrapper = await mountView()
    const radios = wrapper.findAll('[role="radio"]')

    expect(radios.map((radio) => radio.text())).toEqual(['Ámbar', 'Índigo', 'Personalizada'])
    expect(radios[0]!.attributes('aria-checked')).toBe('true')
    expect(wrapper.text()).toContain('Elige una foto')
    expect(wrapper.text()).not.toContain('Tus tres colores')
  })

  it('disables the download until there is a result', async () => {
    const wrapper = await mountView()
    const download = () =>
      wrapper.findAll('button').find((button) => button.text() === 'Descargar PNG')!

    expect(download().attributes('disabled')).toBeDefined()

    await chooseFile()

    expect(download().attributes('disabled')).toBeUndefined()
    expect(wrapper.get('img[alt="Foto con el efecto"]').attributes('src')).toMatch(/^blob:/)
    expect(wrapper.text()).toContain('1240 × 698 px')
  })

  it('shows the three colour pickers when the custom palette is chosen', async () => {
    const wrapper = await mountView()

    await wrapper.findAll('[role="radio"]')[2]!.trigger('click')

    expect(wrapper.text()).toContain('Tus tres colores')
    expect(wrapper.findAll('input[type="color"]')).toHaveLength(3)
  })

  it('switches between the result and the original', async () => {
    const wrapper = await mountView()
    await chooseFile()

    const original = wrapper
      .findAll('input[type="radio"]')
      .find((i) => (i.element as HTMLInputElement).value === 'original')
    await original!.setValue(true)

    expect(wrapper.find('img[alt="Foto original"]').exists()).toBe(true)
  })

  it('shows the validation message of a rejected file', async () => {
    const wrapper = await mountView()
    const store = useEffectsStore()

    await store.setFile(new File(['x'], 'nota.txt', { type: 'text/plain' }))
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toMatch(/Formato no admitido/)
  })

  it('hides the spotlight controls until the spotlight is switched on', async () => {
    const wrapper = await mountView()

    expect(wrapper.find('#efecto-focus-size').exists()).toBe(false)

    await wrapper.get('input[type="checkbox"]').setValue(true)

    expect(wrapper.find('#efecto-focus-size').exists()).toBe(true)
    expect(wrapper.find('#efecto-focus-strength').exists()).toBe(true)
  })

  it('has a slider to protect the main player', async () => {
    const wrapper = await mountView()
    const store = useEffectsStore()

    expect(store.protectSubject).toBe(0)
    await wrapper.get('#efecto-protect').setValue('0.6')

    expect(store.protectSubject).toBe(0.6)
    expect(wrapper.text()).toContain('Proteger al jugador')
    expect(wrapper.text()).toContain('60 %')
  })

  it('changes the spotlight colour and goes back to white', async () => {
    const wrapper = await mountView()
    const store = useEffectsStore()
    await wrapper.get('input[type="checkbox"]').setValue(true)

    const white = wrapper.findAll('button').find((item) => item.text() === 'Blanco')!
    expect(white.attributes('disabled')).toBeDefined()

    await wrapper.get('input[aria-label="Color del foco"]').setValue('#ff0000')
    expect(store.focusColor).toBe('#ff0000')
    expect(white.attributes('disabled')).toBeUndefined()

    await white.trigger('click')
    expect(store.focusColor).toBe('#ffffff')
  })

  it('explains that the spotlight sits on the main face and lets you go back to it', async () => {
    const wrapper = await mountView()
    await chooseFile()
    await wrapper.get('input[type="checkbox"]').setValue(true)
    await flushPromises()

    expect(wrapper.text()).toContain('Colocado en la cara principal')
    const store = useEffectsStore()
    store.moveFocus(0.9, 0.9)
    const reset = wrapper.findAll('button').find((b) => b.text() === 'Volver a la cara principal')!
    expect(reset.attributes('disabled')).toBeUndefined()

    await reset.trigger('click')

    expect([store.focusX, store.focusY]).toEqual([0.4, 0.2])
  })

  it('says when no face was found', async () => {
    vi.spyOn(api, 'suggestEffectFocus').mockResolvedValue({
      x: 0.5,
      y: 0.4,
      source: 'saliency',
      faces: 0,
      candidates: [],
    })
    const wrapper = await mountView()
    await chooseFile()
    await wrapper.get('input[type="checkbox"]').setValue(true)
    await flushPromises()

    expect(wrapper.text()).toContain('No se detectó ninguna cara')
  })

  it('shows saved palettes, loads one on click and saves the current colours with a name', async () => {
    vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([savedPaletteFixture()])
    const create = vi.spyOn(api, 'createSavedPalette').mockResolvedValue(savedPaletteFixture())
    const wrapper = await mountView()

    await wrapper.get('[aria-label="Paletas guardadas"] button.palette').trigger('click')
    expect(wrapper.text()).toContain('Tus tres colores')

    await wrapper.get('input[aria-label="Nombre de la paleta"]').setValue('Roja')
    await wrapper.get('form.save-form').trigger('submit')
    await flushPromises()

    expect(create).toHaveBeenCalledWith(expect.objectContaining({ name: 'Roja' }))
  })

  it('offers another face when several were detected', async () => {
    vi.spyOn(api, 'suggestEffectFocus').mockResolvedValue({
      x: 0.4,
      y: 0.2,
      source: 'face',
      faces: 2,
      candidates: [
        { x: 0.4, y: 0.2, size: 0.12 },
        { x: 0.7, y: 0.5, size: 0.1 },
      ],
    })
    const wrapper = await mountView()
    await chooseFile()
    await wrapper.get('input[type="checkbox"]').setValue(true)
    await flushPromises()

    const next = wrapper.findAll('button').find((b) => b.text().startsWith('Otra cara'))!
    expect(next.text()).toBe('Otra cara (1/2)')

    await next.trigger('click')

    const store = useEffectsStore()
    expect([store.focusX, store.focusY]).toEqual([0.7, 0.5])
    expect(next.text()).toBe('Otra cara (2/2)')
  })

  it('adds spotlights, selects them and shapes the selected one', async () => {
    const wrapper = await mountView()
    const store = await chooseFile()
    await wrapper.get('input[type="checkbox"]').setValue(true)
    await flushPromises()

    const button = (label: string) => wrapper.findAll('button').find((b) => b.text() === label)!
    expect(wrapper.findAll('.spot')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('Quitar este')

    await button('+ Añadir').trigger('click')
    expect(wrapper.findAll('.spot')).toHaveLength(2)
    expect(store.selectedFocus).toBe(1)
    expect(wrapper.text()).toContain('Quitar este')

    await wrapper.get('#efecto-focus-shape').setValue('1')
    expect(store.focusRatio).toBeCloseTo(2)
    expect(wrapper.text()).toContain('alargado a los lados')
    await wrapper.get('#efecto-focus-shape').setValue('0')
    expect(wrapper.text()).toContain('redondo')

    await wrapper.findAll('.spot')[0]!.trigger('click')
    expect(store.selectedFocus).toBe(0)
    expect(store.foci[0]!.ratio).toBe(1)

    await button('Quitar este').trigger('click')
    expect(store.foci).toHaveLength(1)
  })

  it('stops offering to add spotlights at the limit', async () => {
    const wrapper = await mountView()
    const store = await chooseFile()
    await wrapper.get('input[type="checkbox"]').setValue(true)
    for (let i = 0; i < 4; i++) store.addFocus()
    await flushPromises()

    const add = wrapper.findAll('button').find((b) => b.text() === '+ Añadir')!
    expect(wrapper.findAll('.spot')).toHaveLength(5)
    expect(add.attributes('disabled')).toBeDefined()
  })

  it('lists the batch photos and downloads the ZIP', async () => {
    const zip = vi.spyOn(api, 'renderEffectBatch').mockResolvedValue(new Blob(['zip']))
    URL.createObjectURL = vi.fn<() => string>(() => 'blob:zip')
    URL.revokeObjectURL = vi.fn<() => void>()
    const wrapper = await mountView()
    const store = useEffectsStore()
    store.addBatchFiles([
      new File([new Uint8Array(8)], 'a.png', { type: 'image/png' }),
      new File([new Uint8Array(8)], 'b.png', { type: 'image/png' }),
    ])
    await flushPromises()

    expect(wrapper.find('[aria-label="Fotos del lote"]').text()).toContain('b.png')
    const button = wrapper.findAll('button').find((b) => b.text().startsWith('Descargar ZIP'))!
    expect(button.text()).toContain('2 fotos')
    await button.trigger('click')
    await flushPromises()

    expect(zip).toHaveBeenCalledTimes(1)
  })
})
