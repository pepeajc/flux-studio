import { describe, expect, it } from 'vitest'

import { useRemote } from '../useRemote'
import { ApiError } from '@/services/api'

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

describe('useRemote', () => {
  it('starts idle and goes loading → success', async () => {
    const request = deferred<number>()
    const remote = useRemote(() => request.promise)
    expect(remote.state.value).toEqual({ status: 'idle' })

    const loading = remote.load()
    expect(remote.state.value).toEqual({ status: 'loading' })
    expect(remote.pending.value).toBe(true)

    request.resolve(42)
    await loading
    expect(remote.state.value).toEqual({ status: 'success', data: 42 })
    expect(remote.pending.value).toBe(false)
  })

  it('keeps ApiErrors as they are', async () => {
    const error = new ApiError('http', 'La API respondió 500', 500)
    const remote = useRemote(() => Promise.reject(error))

    await remote.load()

    expect(remote.state.value).toEqual({ status: 'error', error })
  })

  it('normalizes unexpected errors into an ApiError', async () => {
    const remote = useRemote(() => Promise.reject(new Error('boom')))

    await remote.load()

    expect(remote.state.value).toEqual({ status: 'error', error: expect.any(ApiError) })
  })

  it('keeps showing old data while refreshing', async () => {
    let value = 1
    const remote = useRemote(() => Promise.resolve(value))
    await remote.load()

    value = 2
    const refreshing = remote.load()
    expect(remote.state.value).toEqual({ status: 'success', data: 1 })
    expect(remote.pending.value).toBe(true)

    await refreshing
    expect(remote.state.value).toEqual({ status: 'success', data: 2 })
  })

  it('ignores a slow response that arrives after a newer one', async () => {
    const slow = deferred<string>()
    const fast = deferred<string>()
    const queue = [slow, fast]
    const remote = useRemote(() => queue.shift()!.promise)

    const first = remote.load()
    const second = remote.load()
    fast.resolve('new')
    await second
    slow.resolve('old')
    await first

    expect(remote.state.value).toEqual({ status: 'success', data: 'new' })
  })
})
