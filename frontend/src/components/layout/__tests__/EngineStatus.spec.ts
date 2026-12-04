import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, RouterLinkStub } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import EngineStatus from '../EngineStatus.vue'
import { healthFixture, modelFixture, never } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'
import { useModelsStore } from '@/stores/models'
import { useSystemStore } from '@/stores/system'

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

async function mountWithHealth(health: Promise<typeof healthFixture>) {
  vi.spyOn(api, 'getHealth').mockReturnValue(health)
  await useSystemStore().loadHealth() // never rejects: errors become state
  const wrapper = mount(EngineStatus, { global: { stubs: { RouterLink: RouterLinkStub } } })
  await flushPromises()
  return wrapper
}

describe('EngineStatus', () => {
  it('says it is connecting while the health check is pending', () => {
    vi.spyOn(api, 'getHealth').mockReturnValue(never())
    void useSystemStore().loadHealth()

    const wrapper = mount(EngineStatus, { global: { stubs: { RouterLink: RouterLinkStub } } })

    expect(wrapper.text()).toContain('Conectando')
  })

  it('reports the API as down when health fails', async () => {
    const wrapper = await mountWithHealth(
      Promise.reject(new ApiError('network', 'No se pudo conectar con la API')),
    )

    expect(wrapper.text()).toContain('API sin conexión')
  })

  it('reports no loaded model when the API is up but nothing is loaded', async () => {
    const wrapper = await mountWithHealth(Promise.resolve(healthFixture))

    expect(wrapper.text()).toContain('Sin modelo cargado')
  })

  it('names the loaded model', async () => {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [modelFixture({ runtime: { status: 'loaded', detail: null } })],
    })
    await useModelsStore().load()

    const wrapper = await mountWithHealth(Promise.resolve(healthFixture))

    expect(wrapper.text()).toContain('FLUX.1 Kontext [dev]')
  })

  it('links to the models screen', async () => {
    const wrapper = await mountWithHealth(Promise.resolve(healthFixture))

    expect(wrapper.getComponent(RouterLinkStub).props('to')).toBe('/models')
  })
})
