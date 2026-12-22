import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { batchFixture, batchItemFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'
import { BATCH_POLL_MS, useBatchesStore } from '../batches'

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('batches store', () => {
  it('polls an open batch until nothing in it is running', async () => {
    const running = batchFixture({
      status: 'running',
      done: 0,
      items: [batchItemFixture({ status: 'running', output_asset_id: null })],
    })
    const getBatch = vi
      .spyOn(api, 'getBatch')
      .mockResolvedValueOnce(running)
      .mockResolvedValue(batchFixture())
    const store = useBatchesStore()

    await store.open('batch-1')
    expect(store.current).toEqual({ status: 'success', data: running })

    await vi.advanceTimersByTimeAsync(BATCH_POLL_MS)
    expect(store.current).toMatchObject({ data: { status: 'completed' } })
    await vi.advanceTimersByTimeAsync(BATCH_POLL_MS * 3)
    expect(getBatch).toHaveBeenCalledTimes(2)
  })

  it('stops polling when the batch is closed', async () => {
    const getBatch = vi.spyOn(api, 'getBatch').mockResolvedValue(batchFixture({ status: 'queued' }))
    const store = useBatchesStore()

    await store.open('batch-1')
    store.close()
    await vi.advanceTimersByTimeAsync(BATCH_POLL_MS * 3)

    expect(getBatch).toHaveBeenCalledTimes(1)
    expect(store.current.status).toBe('idle')
  })

  it('reruns one image with an override and reloads the batch', async () => {
    vi.spyOn(api, 'getBatch').mockResolvedValue(batchFixture())
    const rerun = vi.spyOn(api, 'rerunBatchItem').mockResolvedValue(batchItemFixture())
    const store = useBatchesStore()
    await store.open('batch-1')
    const override = { angle: 'low30' as const, effect: null }

    expect(await store.rerun('item-1', override)).toBe(true)
    expect(rerun).toHaveBeenCalledWith('batch-1', 'item-1', override)
  })

  it('shows why an action failed', async () => {
    vi.spyOn(api, 'getBatch').mockResolvedValue(batchFixture())
    vi.spyOn(api, 'deleteBatch').mockRejectedValue(
      new ApiError('http', 'El lote sigue en marcha', 409, 'conflict'),
    )
    const store = useBatchesStore()
    await store.open('batch-1')

    expect(await store.remove('batch-1')).toBe(false)
    expect(store.actionError).toBe('El lote sigue en marcha')
  })

  it('creates a batch and reloads the list', async () => {
    vi.spyOn(api, 'getBatches').mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 })
    const create = vi.spyOn(api, 'createBatch').mockResolvedValue(batchFixture())
    const store = useBatchesStore()
    const payload = { presetId: 'preset-1', images: [], refs: [] }

    expect(await store.create(payload)).toMatchObject({ id: 'batch-1' })
    expect(create).toHaveBeenCalledWith(payload)
  })
})
