import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { HEALTH_POLL_INTERVAL_MS, useSystemStore } from '../system'
import { healthFixture } from '@/__tests__/fixtures'
import { api } from '@/services/api'

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('system store', () => {
  it('polls health until stopped', async () => {
    const getHealth = vi.spyOn(api, 'getHealth').mockResolvedValue(healthFixture)
    const system = useSystemStore()

    system.startHealthPolling()
    expect(getHealth).toHaveBeenCalledTimes(1)

    await vi.advanceTimersByTimeAsync(HEALTH_POLL_INTERVAL_MS * 2)
    expect(getHealth).toHaveBeenCalledTimes(3)

    system.stopHealthPolling()
    await vi.advanceTimersByTimeAsync(HEALTH_POLL_INTERVAL_MS * 2)
    expect(getHealth).toHaveBeenCalledTimes(3)
  })

  it('does not stack timers when polling is started twice', async () => {
    const getHealth = vi.spyOn(api, 'getHealth').mockResolvedValue(healthFixture)
    const system = useSystemStore()

    system.startHealthPolling()
    system.startHealthPolling()
    await vi.advanceTimersByTimeAsync(HEALTH_POLL_INTERVAL_MS)

    expect(getHealth).toHaveBeenCalledTimes(3)
    system.stopHealthPolling()
  })
})
