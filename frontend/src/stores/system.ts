import { defineStore } from 'pinia'

import { useRemote } from '@/composables/useRemote'
import { api } from '@/services/api'

export const HEALTH_POLL_INTERVAL_MS = 15_000

/** Backend connection and host resources. Shared by the top bar and the Settings screen. */
export const useSystemStore = defineStore('system', () => {
  const health = useRemote(() => api.getHealth())
  const resources = useRemote(() => api.getSystemResources())

  let pollTimer: ReturnType<typeof setInterval> | undefined

  /** Checks the API now and then every HEALTH_POLL_INTERVAL_MS, so the top bar notices drops. */
  function startHealthPolling() {
    stopHealthPolling()
    void health.load()
    pollTimer = setInterval(() => void health.load(), HEALTH_POLL_INTERVAL_MS)
  }

  function stopHealthPolling() {
    if (pollTimer !== undefined) clearInterval(pollTimer)
    pollTimer = undefined
  }

  return {
    health: health.state,
    loadHealth: health.load,
    resources: resources.state,
    resourcesPending: resources.pending,
    loadResources: resources.load,
    startHealthPolling,
    stopHealthPolling,
  }
})
