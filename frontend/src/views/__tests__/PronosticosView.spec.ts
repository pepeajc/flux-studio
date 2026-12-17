import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import PronosticosView from '../PronosticosView.vue'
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

async function mountView() {
  const wrapper = mount(PronosticosView)
  await flushPromises()
  await flushPromises()
  return wrapper
}

describe('PronosticosView', () => {
  beforeEach(() => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
  })

  it('shows the preview with the default matchup and its size', async () => {
    const wrapper = await mountView()

    expect((wrapper.get('#pronostico-left').element as HTMLSelectElement).value).toBe(
      'los-angeles-lakers',
    )
    expect((wrapper.get('#pronostico-right').element as HTMLSelectElement).value).toBe(
      'boston-celtics',
    )
    const image = wrapper.get('img[alt^="Pronóstico"]')
    expect(image.attributes('src')).toMatch(/^blob:/)
    expect(wrapper.text()).toContain('1920 × 1080 px')
  })

  it('lists only the teams that have a logo', async () => {
    const wrapper = await mountView()
    const options = wrapper.findAll('#pronostico-left option')

    expect(options).toHaveLength(3)
    expect(options.map((option) => option.text())).not.toContain('New Orleans Pelicans')
  })

  it('marks the team already used on the other side as unavailable', async () => {
    const wrapper = await mountView()
    const boston = wrapper
      .findAll('#pronostico-left option')
      .find((option) => option.text() === 'Boston Celtics')

    expect(boston!.attributes('disabled')).toBeDefined()
  })

  it('re-renders when a team or the format changes', async () => {
    const render = vi.spyOn(api, 'renderPronostico')
    const wrapper = await mountView()

    await wrapper.get('#pronostico-left').setValue('golden-state-warriors')
    await flushPromises()
    expect(render).toHaveBeenLastCalledWith({
      left: 'golden-state-warriors',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'diagonal',
      gradient: false,
      ...NO_TEXT,
    })

    await wrapper.get('input[value="3:5"]').setValue()
    await flushPromises()
    expect(render).toHaveBeenLastCalledWith({
      left: 'golden-state-warriors',
      right: 'boston-celtics',
      aspect: '3:5',
      split: 'diagonal',
      gradient: false,
      ...NO_TEXT,
    })
    expect(wrapper.text()).toContain('1080 × 1800 px')
  })

  it('downloads the preview as a PNG', async () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const wrapper = await mountView()

    const button = wrapper.findAll('button').find((item) => item.text() === 'Descargar PNG')
    await button!.trigger('click')

    expect(click).toHaveBeenCalledTimes(1)
  })

  it('changes the split style and the background colours', async () => {
    const render = vi.spyOn(api, 'renderPronostico')
    const wrapper = await mountView()

    await wrapper.get('input[value="zigzag"]').setValue()
    await flushPromises()
    expect(render).toHaveBeenLastCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'zigzag',
      gradient: false,
      ...NO_TEXT,
    })

    await wrapper.get('input[aria-label="Color izquierdo"]').setValue('#ff0000')
    await flushPromises()
    expect(render).toHaveBeenLastCalledWith({
      left: 'los-angeles-lakers',
      right: 'boston-celtics',
      aspect: '16:9',
      split: 'zigzag',
      gradient: false,
      ...NO_TEXT,
      left_color: '#ff0000',
    })
  })

  it('explains that the logos must be copied when none are installed', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue({
      aspects: pronosticoTeamsFixture.aspects,
      splits: pronosticoTeamsFixture.splits,
      teams: pronosticoTeamsFixture.teams.map((team) => ({ ...team, has_logo: false })),
    })

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('No hay logos instalados')
    expect(wrapper.text()).toContain('sync_pronostico_logos.py')
  })

  it('shows the load error and retries', async () => {
    const getTeams = vi
      .spyOn(api, 'getPronosticoTeams')
      .mockRejectedValueOnce(new ApiError('network', 'No se pudo conectar con la API'))
      .mockResolvedValue(pronosticoTeamsFixture)

    const wrapper = await mountView()
    expect(wrapper.text()).toContain('No se pudo cargar')

    await wrapper.get('button').trigger('click')
    await flushPromises()

    expect(getTeams).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('Los Angeles Lakers')
  })
})

describe('PronosticosView batch mode', () => {
  it('shows the team list with the pair count and starts the batch', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    vi.spyOn(api, 'renderPronostico').mockResolvedValue(
      new Blob([new Uint8Array([0x89])], { type: 'image/png' }),
    )
    const start = vi.spyOn(api, 'startPronosticoBatch').mockResolvedValue({
      id: 'b1',
      status: 'running',
      total: 1,
      done: 0,
      error: null,
    })
    vi.spyOn(api, 'getPronosticoBatch').mockResolvedValue({
      id: 'b1',
      status: 'running',
      total: 1,
      done: 0,
      error: null,
    })
    const wrapper = mount(PronosticosView)
    await flushPromises()

    await wrapper
      .findAll('input[type="radio"]')
      .find((r) => r.attributes('value') === 'batch')!
      .setValue()
    const boxes = wrapper.findAll('[aria-label="Equipos del lote"] input[type="checkbox"]')
    await boxes[0]!.setValue(true)
    await boxes[1]!.setValue(true)

    expect(wrapper.text()).toContain('2 → 1 parejas')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Generar lote')!
      .trigger('click')
    await flushPromises()

    expect(start).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('Generando… 0 de 1')
    wrapper.unmount()
  })
})

describe('PronosticosView centre text and both orders', () => {
  it('shows the text controls only when there is text and can fill «VS»', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const wrapper = await mountView()

    expect(wrapper.find('input[type="range"]').exists()).toBe(false)
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Usar «VS»')!
      .trigger('click')

    expect((wrapper.get('#pronostico-text').element as HTMLTextAreaElement).value).toBe('VS')
    expect(wrapper.findAll('input[type="range"]')).toHaveLength(3)
    expect(wrapper.find('input[aria-label="Color del texto"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('updates the pair count when both orders are included', async () => {
    vi.spyOn(api, 'getPronosticoTeams').mockResolvedValue(pronosticoTeamsFixture)
    vi.spyOn(api, 'renderPronostico').mockResolvedValue(pngBlob())
    const wrapper = await mountView()

    await wrapper
      .findAll('input[type="radio"]')
      .find((r) => r.attributes('value') === 'batch')!
      .setValue()
    const boxes = wrapper.findAll('[aria-label="Equipos del lote"] input[type="checkbox"]')
    await boxes[0]!.setValue(true)
    await boxes[1]!.setValue(true)
    expect(wrapper.text()).toContain('2 → 1 parejas')

    const both = wrapper
      .findAll('input[type="checkbox"]')
      .find((box) => box.element.parentElement?.textContent?.includes('ambas órdenes'))!
    await both.setValue(true)
    expect(wrapper.text()).toContain('2 → 2 parejas')
    wrapper.unmount()
  })
})
