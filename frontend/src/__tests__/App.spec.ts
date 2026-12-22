import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'

import App from '../App.vue'
import { healthFixture, modelFixture } from './fixtures'
import { routes } from '@/router'
import { api, ApiError } from '@/services/api'
import { HEALTH_POLL_INTERVAL_MS } from '@/stores/system'

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

async function mountApp(path = '/models') {
  const router = createRouter({ history: createMemoryHistory(), routes })
  await router.push(path)
  const wrapper = mount(App, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

describe('App shell', () => {
  it('shows the navigation and the current page title', async () => {
    vi.spyOn(api, 'getHealth').mockResolvedValue(healthFixture)
    vi.spyOn(api, 'getModels').mockResolvedValue({ simulated_engine_available: false, models: [] })

    const wrapper = await mountApp('/models')

    const links = wrapper.findAll('nav a').map((a) => a.text())
    expect(links).toEqual([
      'Editor',
      'Historial',
      'Pronósticos',
      'Efectos',
      'Lotes',
      'LoRA',
      'Modelos',
      'Ajustes',
    ])
    expect(wrapper.get('.topbar h1').text()).toBe('Modelos')
    wrapper.unmount()
  })

  it('reloads models that failed once the API comes back', async () => {
    const down = new ApiError('network', 'No se pudo conectar con la API')
    vi.spyOn(api, 'getHealth').mockRejectedValueOnce(down).mockResolvedValue(healthFixture)
    const getModels = vi
      .spyOn(api, 'getModels')
      .mockRejectedValueOnce(down)
      .mockResolvedValue({ simulated_engine_available: false, models: [modelFixture()] })

    const wrapper = await mountApp('/models')
    expect(wrapper.text()).toContain('No se pudo cargar')

    await vi.advanceTimersByTimeAsync(HEALTH_POLL_INTERVAL_MS)
    await flushPromises()

    expect(getModels).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('FLUX 3 Image Klein')
    wrapper.unmount()
  })
})
