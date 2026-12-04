import { readonly, ref, shallowRef, type Ref } from 'vue'

import { toApiError, type ApiError } from '@/services/api'

export type RemoteState<T> =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'success'; data: T }
  | { status: 'error'; error: ApiError }

export interface Remote<T> {
  state: Readonly<Ref<RemoteState<T>>>
  /** True while any request is in flight, including a refresh that keeps showing old data. */
  pending: Readonly<Ref<boolean>>
  load: () => Promise<void>
}

/**
 * Remote data as an explicit state machine (idle → loading → success | error).
 *
 * A reload after success keeps the previous data visible and only flips `pending`, so screens
 * don't flash back to a loading state. If several loads overlap, only the latest one wins.
 */
export function useRemote<T>(fetcher: () => Promise<T>): Remote<T> {
  const state = shallowRef<RemoteState<T>>({ status: 'idle' })
  const pending = ref(false)
  let latestRequest = 0

  async function load() {
    const request = ++latestRequest
    pending.value = true
    if (state.value.status !== 'success') {
      state.value = { status: 'loading' }
    }

    try {
      const data = await fetcher()
      if (request === latestRequest) state.value = { status: 'success', data }
    } catch (error) {
      if (request === latestRequest) state.value = { status: 'error', error: toApiError(error) }
    } finally {
      if (request === latestRequest) pending.value = false
    }
  }

  return {
    state: readonly(state) as Readonly<Ref<RemoteState<T>>>,
    pending: readonly(pending),
    load,
  }
}
