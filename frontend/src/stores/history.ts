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

  const items = computed(() => {
    const state = firstPage.state.value
    return state.status === 'success' ? [...state.data.items, ...morePages.value] : []
  })

  const total = computed(() =>
    firstPage.state.value.status === 'success' ? firstPage.state.value.data.total : 0,
  )

  /** Screen state for AsyncState: the first page's status with every loaded item. */
  const page = computed<RemoteState<GenerationResponse[]>>(() => {
    const state = firstPage.state.value
    return state.status === 'success' ? { status: 'success', data: items.value } : state
  })

  const hasMore = computed(() => items.value.length < total.value)

  async function refresh() {
    morePages.value = []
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

  return { page, total, hasMore, loadingMore, loadMoreError, refresh, loadMore }
})
