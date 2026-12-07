import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

import SettingsView from '../SettingsView.vue'
import { healthFixture, resourcesFixture, storageUsageFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'
import { useSystemStore } from '@/stores/system'

beforeEach(() => {
  setActivePinia(createPinia())
  // Every test mounts SettingsView, which now includes the storage panel (B-04).
  vi.spyOn(api, 'getStorageUsage').mockResolvedValue(storageUsageFixture())
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('SettingsView', () => {
  it('shows memory, host and connection details', async () => {
    vi.spyOn(api, 'getSystemResources').mockResolvedValue(resourcesFixture)
    vi.spyOn(api, 'getHealth').mockResolvedValue(healthFixture)
    await useSystemStore().loadHealth()

    const wrapper = mount(SettingsView)
    await flushPromises()
    const text = wrapper.text()

    expect(text).toContain('6 GB')
    expect(text).toContain('disponibles de 24 GB')
    expect(text).toContain('Apple M4')
    expect(text).toContain('Apple Silicon')
    expect(text).toContain('Conectada')
    expect(wrapper.find('[role="meter"]').attributes('aria-valuenow')).toBe('75')
    expect(wrapper.findAll('.cell')).toHaveLength(24)
    expect(wrapper.findAll('.cell.used')).toHaveLength(18)
  })

  it('refreshes resources periodically and stops when left', async () => {
    vi.useFakeTimers()
    const getResources = vi.spyOn(api, 'getSystemResources').mockResolvedValue(resourcesFixture)

    const wrapper = mount(SettingsView)
    await flushPromises()
    expect(getResources).toHaveBeenCalledTimes(1)

    await vi.advanceTimersByTimeAsync(5_000)
    expect(getResources).toHaveBeenCalledTimes(2)

    wrapper.unmount()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(getResources).toHaveBeenCalledTimes(2)
  })

  it('explains how to fix a dropped connection', async () => {
    vi.spyOn(api, 'getSystemResources').mockResolvedValue(resourcesFixture)
    vi.spyOn(api, 'getHealth').mockRejectedValue(
      new ApiError('network', 'No se pudo conectar con la API'),
    )
    await useSystemStore().loadHealth()

    const wrapper = mount(SettingsView)
    await flushPromises()

    expect(wrapper.text()).toContain('Sin conexión')
    expect(wrapper.text()).toContain('make dev')
  })
})
