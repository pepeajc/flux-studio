import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import PresetsView from '../PresetsView.vue'
import { effectPalettesFixture, presetFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'

beforeEach(() => {
  setActivePinia(createPinia())
  vi.spyOn(api, 'getEffectPalettes').mockResolvedValue(effectPalettesFixture)
  vi.spyOn(api, 'getSavedPalettes').mockResolvedValue([])
})

afterEach(() => {
  vi.restoreAllMocks()
})

const mountView = async () => {
  const wrapper = mount(PresetsView, { global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return wrapper
}

const button = (wrapper: Awaited<ReturnType<typeof mountView>>, text: string) =>
  wrapper.findAll('button').find((b) => b.text() === text)!

describe('PresetsView', () => {
  it('lists presets with what they do and how long they take', async () => {
    vi.spyOn(api, 'getPresets').mockResolvedValue([
      presetFixture(),
      presetFixture({
        id: 'p2',
        name: 'Giro',
        angle: 'left45',
        effect: null,
        uses_angle_engine: true,
        estimated_seconds_per_image: 780,
      }),
    ])

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Portada NBA')
    expect(wrapper.text()).toContain('Ámbar 66 %')
    expect(wrapper.text()).toContain('~2 s por imagen')
    expect(wrapper.text()).toContain('Ángulo 45° a la izquierda')
    expect(wrapper.text()).toContain('~13 min por imagen')
  })

  it('creates a preset with an angle and the effect', async () => {
    vi.spyOn(api, 'getPresets').mockResolvedValue([])
    const create = vi.spyOn(api, 'createPreset').mockResolvedValue(presetFixture())

    const wrapper = await mountView()
    await button(wrapper, 'Nuevo preset').trigger('click')
    await wrapper.get('#preset-name').setValue('Portada')
    await wrapper.get('#preset-angle').setValue('low30')
    expect(wrapper.text()).toContain('13–26 min')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(create).toHaveBeenCalledWith({
      name: 'Portada',
      angle: 'low30',
      effect: { palette: 'ambar', colors: null, intensity: 0.66, foci: [], protect_subject: 0 },
    })
    expect(wrapper.find('form').exists()).toBe(false)
  })

  it('edits an existing preset and shows a refused name', async () => {
    vi.spyOn(api, 'getPresets').mockResolvedValue([presetFixture()])
    const update = vi
      .spyOn(api, 'updatePreset')
      .mockRejectedValue(
        new ApiError('http', 'Ya hay un preset que se llama «X».', 409, 'conflict'),
      )

    const wrapper = await mountView()
    await button(wrapper, 'Editar').trigger('click')
    expect((wrapper.get('#preset-name').element as HTMLInputElement).value).toBe('Portada NBA')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(update).toHaveBeenCalledWith(
      'preset-1',
      expect.objectContaining({ name: 'Portada NBA' }),
    )
    expect(wrapper.text()).toContain('Ya hay un preset')
  })

  it('refuses a preset that does nothing', async () => {
    vi.spyOn(api, 'getPresets').mockResolvedValue([])
    const create = vi.spyOn(api, 'createPreset')

    const wrapper = await mountView()
    await button(wrapper, 'Nuevo preset').trigger('click')
    await wrapper.get('#preset-name').setValue('Nada')
    await wrapper.get('input[type="checkbox"]').setValue(false)
    await wrapper.get('form').trigger('submit')

    expect(create).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Elige un ángulo, un efecto de color o los dos.')
  })

  it('deletes in two steps', async () => {
    vi.spyOn(api, 'getPresets').mockResolvedValue([presetFixture()])
    const remove = vi.spyOn(api, 'deletePreset').mockResolvedValue()

    const wrapper = await mountView()
    await button(wrapper, 'Borrar').trigger('click')
    expect(remove).not.toHaveBeenCalled()
    await button(wrapper, '¿Borrar?').trigger('click')

    expect(remove).toHaveBeenCalledWith('preset-1')
  })
})
