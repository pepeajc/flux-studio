import { defineStore } from 'pinia'
import { computed } from 'vue'

import { useRemote, type RemoteState } from '@/composables/useRemote'
import { api } from '@/services/api'
import type { ModelInfo } from '@/types/api'

/** Model registry. The Editor's engine selector reads from here too. */
export const useModelsStore = defineStore('models', () => {
  const remote = useRemote(() => api.getModels())

  /** Models only, in the shape every screen renders (Models list, engine resolution). */
  const models = computed<RemoteState<ModelInfo[]>>(() => {
    const state = remote.state.value
    return state.status === 'success' ? { status: 'success', data: state.data.models } : state
  })

  /** The backend can run edits with its development-only simulated engine. */
  const simulatedEngineAvailable = computed(
    () =>
      remote.state.value.status === 'success' && remote.state.value.data.simulated_engine_available,
  )

  /** The loaded model, if any. Always null until providers exist (phases 4–5). */
  const activeModel = computed(() =>
    models.value.status === 'success'
      ? (models.value.data.find((m) => m.runtime.status === 'loaded') ?? null)
      : null,
  )

  /** Retries only after a failure, e.g. when the API comes back after being down. */
  async function reloadIfFailed() {
    if (remote.state.value.status === 'error') await remote.load()
  }

  return { models, simulatedEngineAvailable, load: remote.load, reloadIfFailed, activeModel }
})
