import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'

import { useRemote, type RemoteState } from '@/composables/useRemote'
import { api, toApiError } from '@/services/api'
import type { DatasetMode, DatasetResponse } from '@/types/api'

export const DATASETS_PAGE_SIZE = 24

/** Datasets, newest first. Creating reloads from the API; deleting removes the card locally. */
export const useDatasetsStore = defineStore('datasets', () => {
  const firstPage = useRemote(() => api.getDatasets(DATASETS_PAGE_SIZE, 0))

  /** Removed locally after a successful delete, so the grid updates without a reload. */
  const removedIds = shallowRef<ReadonlySet<string>>(new Set())
  const deletingId = ref<string | null>(null)
  const deleteError = ref<string | null>(null)
  const creating = ref(false)
  const createError = ref<string | null>(null)

  /** Screen state for AsyncState: the page status with every remaining dataset. */
  const page = computed<RemoteState<DatasetResponse[]>>(() => {
    const state = firstPage.state.value
    if (state.status !== 'success') return state
    const removed = removedIds.value
    return { status: 'success', data: state.data.items.filter((item) => !removed.has(item.id)) }
  })

  const total = computed(() => {
    const state = firstPage.state.value
    if (state.status !== 'success') return 0
    const remaining = state.data.items.filter((item) => !removedIds.value.has(item.id)).length
    return Math.max(state.data.total - removedIds.value.size, remaining)
  })

  async function refresh() {
    removedIds.value = new Set()
    await firstPage.load()
  }

  /** Creates a dataset and reloads, so the new card lands in its place (newest first). */
  async function create(name: string, mode: DatasetMode, notes: string | null): Promise<boolean> {
    if (creating.value) return false
    creating.value = true
    createError.value = null
    try {
      await api.createDataset({ name, mode, notes })
      await refresh()
      return true
    } catch (error) {
      createError.value = toApiError(error).message
      return false
    } finally {
      creating.value = false
    }
  }

  /** Deletes one dataset (API refuses with 409 while a training references it). */
  async function remove(id: string) {
    if (deletingId.value !== null) return
    deletingId.value = id
    deleteError.value = null
    try {
      await api.deleteDataset(id)
      removedIds.value = new Set([...removedIds.value, id])
    } catch (error) {
      deleteError.value = toApiError(error).message
    } finally {
      deletingId.value = null
    }
  }

  return {
    page,
    total,
    refresh,
    creating,
    createError,
    create,
    deletingId,
    deleteError,
    remove,
  }
})
