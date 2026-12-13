import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import ModelsView from '../ModelsView.vue'
import { cloudFixture, modelFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'
import { useModelsStore } from '@/stores/models'

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

// App.vue triggers the load; the view only renders the store, so tests load it explicitly.
async function mountAfterLoad() {
  await useModelsStore().load()
  const wrapper = mount(ModelsView)
  await flushPromises()
  return wrapper
}

describe('ModelsView', () => {
  it('lists each model with profile, status and pending facts', async () => {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [
        modelFixture(),
        modelFixture({ id: 'flux2-klein-4b', name: 'FLUX.2 Klein 4B', profile: 'fast' }),
      ],
    })

    const wrapper = await mountAfterLoad()
    const entries = wrapper.findAll('article')

    expect(entries).toHaveLength(2)
    expect(entries[0]!.text()).toContain('FLUX 3 Image Klein')
    expect(entries[0]!.text()).toContain('Quality')
    expect(entries[0]!.text()).toContain('No instalado')
    expect(entries[0]!.text()).toContain('Sin verificar')
    expect(entries[0]!.text()).toContain('Pendiente de verificar')
    expect(entries[1]!.text()).toContain('Fast')
  })

  it('shows known facts instead of the pending placeholder', async () => {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [
        modelFixture({
          verification: 'verified',
          license: 'Licencia de prueba',
          estimated_memory_bytes: 12 * 1024 ** 3,
        }),
      ],
    })

    const text = (await mountAfterLoad()).text()

    expect(text).toContain('Licencia de prueba')
    expect(text).toContain('12 GB')
    expect(text).not.toContain('Sin verificar')
  })

  it('shows an empty state when the registry is empty', async () => {
    vi.spyOn(api, 'getModels').mockResolvedValue({ simulated_engine_available: false, models: [] })

    expect((await mountAfterLoad()).text()).toContain('No hay modelos registrados')
  })

  it('marks the cloud model and does not ask for local memory', async () => {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [cloudFixture()],
    })

    const text = (await mountAfterLoad()).text()

    expect(text).toContain('Nube')
    expect(text).toContain('No aplica: se ejecuta en la nube')
  })

  it('shows the error and retries', async () => {
    const getModels = vi
      .spyOn(api, 'getModels')
      .mockRejectedValue(new ApiError('network', 'No se pudo conectar con la API'))

    const wrapper = await mountAfterLoad()
    expect(wrapper.text()).toContain('No se pudo cargar')

    await wrapper.get('button').trigger('click')
    expect(getModels).toHaveBeenCalledTimes(2)
  })
})
