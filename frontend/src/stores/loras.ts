import { defineStore } from 'pinia'

import { useRemote } from '@/composables/useRemote'
import { api } from '@/services/api'

/** LoRA adapters the editor can apply (phase 6, ADR 0011). Reloaded when the editor opens,
 *  since a training may have finished meanwhile. */
export const useLorasStore = defineStore('loras', () => {
  const remote = useRemote(() => api.getLoras())
  return { loras: remote.state, load: remote.load }
})
