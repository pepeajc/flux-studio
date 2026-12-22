import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'

import { useRemote, type RemoteState } from '@/composables/useRemote'
import { isBatchActive } from '@/modules/batches/treatment'
import { api, toApiError } from '@/services/api'
import type { Batch, Treatment } from '@/types/api'

export const BATCHES_PAGE_SIZE = 20
/** How often an unfinished batch is asked again (the API has no events for batches). */
export const BATCH_POLL_MS = 2000

/** Batches (B-40): the list, the open one, and polling while something is still running. */
export const useBatchesStore = defineStore('batches', () => {
  const list = useRemote(() => api.getBatches(BATCHES_PAGE_SIZE, 0))

  const currentId = ref<string | null>(null)
  const current = shallowRef<RemoteState<Batch>>({ status: 'idle' })
  let timer: ReturnType<typeof setTimeout> | null = null

  const busy = ref(false)
  const actionError = ref<string | null>(null)
  const creating = ref(false)
  const createError = ref<string | null>(null)
  const rerunningId = ref<string | null>(null)

  const listActive = computed(() => {
    const state = list.state.value
    return state.status === 'success' && state.data.items.some((b) => isBatchActive(b.status))
  })

  function stopPolling() {
    if (timer !== null) clearTimeout(timer)
    timer = null
  }

  function schedule(task: () => Promise<void>) {
    stopPolling()
    timer = setTimeout(() => void task(), BATCH_POLL_MS)
  }

  /** Loads the list; keeps polling while a batch in it is unfinished. */
  async function loadList() {
    await list.load()
    if (currentId.value === null && listActive.value) schedule(loadList)
  }

  async function refreshCurrent() {
    const id = currentId.value
    if (id === null) return
    try {
      const batch = await api.getBatch(id)
      if (currentId.value !== id) return
      current.value = { status: 'success', data: batch }
      if (
        isBatchActive(batch.status) ||
        batch.items.some((i) => i.status === 'queued' || i.status === 'running')
      ) {
        schedule(refreshCurrent)
      }
    } catch (error) {
      if (currentId.value !== id) return
      // A failed poll keeps the last data visible; only the first load shows the error.
      if (current.value.status !== 'success') {
        current.value = { status: 'error', error: toApiError(error) }
      } else {
        schedule(refreshCurrent)
      }
    }
  }

  /** Opens one batch and follows it until nothing in it is running. */
  async function open(id: string) {
    stopPolling()
    currentId.value = id
    actionError.value = null
    current.value = { status: 'loading' }
    await refreshCurrent()
  }

  function close() {
    stopPolling()
    currentId.value = null
    current.value = { status: 'idle' }
  }

  async function create(payload: {
    presetId: string
    images: File[]
    refs: string[]
    label?: string
  }): Promise<Batch | null> {
    if (creating.value) return null
    creating.value = true
    createError.value = null
    try {
      const batch = await api.createBatch(payload)
      await loadList()
      return batch
    } catch (error) {
      createError.value = toApiError(error).message
      return null
    } finally {
      creating.value = false
    }
  }

  async function act(task: () => Promise<unknown>): Promise<boolean> {
    if (busy.value) return false
    busy.value = true
    actionError.value = null
    try {
      await task()
      return true
    } catch (error) {
      actionError.value = toApiError(error).message
      return false
    } finally {
      busy.value = false
    }
  }

  const cancel = (id: string) =>
    act(async () => {
      await api.cancelBatch(id)
      await refreshCurrent()
    })

  const remove = (id: string) =>
    act(async () => {
      await api.deleteBatch(id)
      if (currentId.value === id) close()
      await list.load()
    })

  /** Runs one image again, with `override` for it only or with the batch's preset (null). */
  async function rerun(itemId: string, override: Treatment | null): Promise<boolean> {
    const id = currentId.value
    if (id === null || rerunningId.value !== null) return false
    rerunningId.value = itemId
    actionError.value = null
    try {
      await api.rerunBatchItem(id, itemId, override)
      await refreshCurrent()
      return true
    } catch (error) {
      actionError.value = toApiError(error).message
      return false
    } finally {
      rerunningId.value = null
    }
  }

  return {
    listState: list.state,
    loadList,
    currentId,
    current,
    open,
    close,
    stopPolling,
    busy,
    actionError,
    cancel,
    remove,
    rerunningId,
    rerun,
    creating,
    createError,
    create,
  }
})
