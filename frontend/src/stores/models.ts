import { defineStore } from 'pinia'
import { computed } from 'vue'

import { useRemote } from '@/composables/useRemote'
import { api } from '@/services/api'

/** Model registry. The Editor's engine selector (phase 2) reads from here too. */
export const useModelsStore = defineStore('models', () => {
  const remote = useRemote(async () => (await api.getModels()).models)

  /** The loaded model, if any. Always null until providers exist (phases 4–5). */
  const activeModel = computed(() =>
    remote.state.value.status === 'success'
      ? (remote.state.value.data.find((m) => m.runtime.status === 'loaded') ?? null)
      : null,
  )

  /** Retries only after a failure, e.g. when the API comes back after being down. */
  async function reloadIfFailed() {
    if (remote.state.value.status === 'error') await remote.load()
  }

  return { models: remote.state, load: remote.load, reloadIfFailed, activeModel }
})
