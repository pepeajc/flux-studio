import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { useModelsStore } from '../models'
import { modelFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'

beforeEach(() => {
  setActivePinia(createPinia())
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('models store', () => {
  it('has no active model while nothing is loaded', async () => {
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [modelFixture()],
    })
    const store = useModelsStore()

    await store.load()

    expect(store.activeModel).toBeNull()
  })

  it('exposes the loaded model as active', async () => {
    const loaded = modelFixture({ runtime: { status: 'loaded', detail: null } })
    vi.spyOn(api, 'getModels').mockResolvedValue({
      simulated_engine_available: false,
      models: [modelFixture(), loaded],
    })
    const store = useModelsStore()

    await store.load()

    expect(store.activeModel).toEqual(loaded)
  })

  it('reloadIfFailed retries after an error', async () => {
    const getModels = vi
      .spyOn(api, 'getModels')
      .mockRejectedValueOnce(new ApiError('network', 'No se pudo conectar con la API'))
      .mockResolvedValueOnce({ simulated_engine_available: false, models: [modelFixture()] })
    const store = useModelsStore()
    await store.load()

    await store.reloadIfFailed()

    expect(getModels).toHaveBeenCalledTimes(2)
    expect(store.models.status).toBe('success')
  })

  it('reloadIfFailed does nothing when the last load succeeded', async () => {
    const getModels = vi
      .spyOn(api, 'getModels')
      .mockResolvedValue({ simulated_engine_available: false, models: [] })
    const store = useModelsStore()
    await store.load()

    await store.reloadIfFailed()

    expect(getModels).toHaveBeenCalledTimes(1)
  })
})
