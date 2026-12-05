import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'

import { useRemote, type RemoteState } from '@/composables/useRemote'
import { api, toApiError } from '@/services/api'
import type { GenerationResponse } from '@/types/api'

export const HISTORY_PAGE_SIZE = 24

/** Generations, newest first. The first page drives the screen state; later pages append. */
export const useHistoryStore = defineStore('history', () => {
  const firstPage = useRemote(() => api.getHistory(HISTORY_PAGE_SIZE, 0))
  const morePages = shallowRef<GenerationResponse[]>([])
  const loadingMore = ref(false)
  const loadMoreError = ref<string | null>(null)

  /** Removed locally after a successful delete, so the grid updates without a reload. */
  const removedIds = shallowRef<ReadonlySet<string>>(new Set())
  const deletingId = ref<string | null>(null)
  const clearing = ref(false)
  const deleteError = ref<string | null>(null)

  const items = computed(() => {
    const state = firstPage.state.value
    if (state.status !== 'success') return []
    const removed = removedIds.value
    return [...state.data.items, ...morePages.value].filter((item) => !removed.has(item.id))
  })

  const total = computed(() => {
    const state = firstPage.state.value
    if (state.status !== 'success') return 0
    return Math.max(state.data.total - removedIds.value.size, items.value.length)
  })

  /** Screen state for AsyncState: the first page's status with every loaded item. */
  const page = computed<RemoteState<GenerationResponse[]>>(() => {
    const state = firstPage.state.value
    return state.status === 'success' ? { status: 'success', data: items.value } : state
  })

  const hasMore = computed(() => items.value.length < total.value)

  async function refresh() {
    morePages.value = []
    removedIds.value = new Set()
    loadMoreError.value = null
    await firstPage.load()
  }

  async function loadMore() {
    if (loadingMore.value || !hasMore.value) return
    loadingMore.value = true
    loadMoreError.value = null
    try {
      const next = await api.getHistory(HISTORY_PAGE_SIZE, items.value.length)
      // New edits shift offsets; skip anything already shown.
      const seen = new Set(items.value.map((item) => item.id))
      morePages.value = [...morePages.value, ...next.items.filter((item) => !seen.has(item.id))]
    } catch (error) {
      loadMoreError.value = toApiError(error).message
    } finally {
      loadingMore.value = false
    }
  }

  /** Deletes one edit (API refuses with 409 while its job is unfinished). */
  async function remove(id: string) {
    if (deletingId.value !== null) return
    deletingId.value = id
    deleteError.value = null
    try {
      await api.deleteHistoryItem(id)
      removedIds.value = new Set([...removedIds.value, id])
    } catch (error) {
      deleteError.value = toApiError(error).message
    } finally {
      deletingId.value = null
    }
  }

  /** Deletes every finished edit, then reloads from the API. */
  async function clearAll() {
    if (clearing.value) return
    clearing.value = true
    deleteError.value = null
    try {
      await api.clearHistory()
      await refresh()
    } catch (error) {
      deleteError.value = toApiError(error).message
    } finally {
      clearing.value = false
    }
  }

  return {
    page,
    total,
    hasMore,
    loadingMore,
    loadMoreError,
    refresh,
    loadMore,
    deletingId,
    clearing,
    deleteError,
    remove,
    clearAll,
  }
})
