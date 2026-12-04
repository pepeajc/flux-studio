import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  abortableSleep,
  createMockEngine,
  FAIL_KEYWORD,
  OUT_OF_MEMORY_KEYWORD,
} from '../mockEngine'
import { EngineError, type GenerationRequest, type JobProgress } from '../types'
import { isMockEngineEnabled } from '../index'

const resultBlob = new Blob(['result'], { type: 'image/png' })

function request(overrides: Partial<GenerationRequest> = {}): GenerationRequest {
  return {
    image: new File(['x'], 'foto.png', { type: 'image/png' }),
    prompt: 'cambia el cielo',
    modelPreference: 'auto',
    parameters: { seed: 42, steps: 4, guidance: 3.5 },
    ...overrides,
  }
}

function instantEngine() {
  const render = vi.fn<(image: File, seed: number) => Promise<Blob>>(async () => resultBlob)
  const engine = createMockEngine({ render, sleep: async () => {}, now: () => 0 })
  return { engine, render }
}

async function runCollecting(req: GenerationRequest) {
  const { engine, render } = instantEngine()
  const events: JobProgress[] = []
  const outcome = await engine
    .run(req, (p) => events.push(p), new AbortController().signal)
    .catch((error: unknown) => error)
  return { outcome, events, render }
}

afterEach(() => {
  vi.useRealTimers()
})

describe('mock engine', () => {
  it('walks through the job states in order and reports every step', async () => {
    const { outcome, events } = await runCollecting(request())

    expect(events.map((e) => e.status)).toEqual([
      'queued',
      'preparing',
      'loading_model',
      'running',
      'running',
      'running',
      'running',
      'saving',
      'completed',
    ])
    expect(events.filter((e) => e.status === 'running').map((e) => e.step)).toEqual([1, 2, 3, 4])
    expect(outcome).toMatchObject({
      image: resultBlob,
      simulated: true,
      engineName: 'Motor simulado',
    })
  })

  it('uses the given seed and renders with it', async () => {
    const { outcome, render } = await runCollecting(request())

    expect(outcome).toMatchObject({ seed: 42 })
    expect(render).toHaveBeenCalledWith(expect.any(File), 42)
  })

  it('picks a seed when none is given and reports it', async () => {
    const { outcome } = await runCollecting(
      request({ parameters: { seed: null, steps: 2, guidance: 3.5 } }),
    )

    expect((outcome as { seed: number }).seed).toEqual(expect.any(Number))
  })

  it(`fails mid-run with an inference error when the prompt has ${FAIL_KEYWORD}`, async () => {
    const { outcome, events } = await runCollecting(request({ prompt: `prueba ${FAIL_KEYWORD}` }))

    expect(outcome).toBeInstanceOf(EngineError)
    expect(outcome).toMatchObject({ kind: 'inference' })
    expect(events[events.length - 1]).toEqual({ status: 'running', step: 2, totalSteps: 4 })
  })

  it(`fails while loading with out_of_memory when the prompt has ${OUT_OF_MEMORY_KEYWORD}`, async () => {
    const { outcome, events } = await runCollecting(
      request({ prompt: `prueba ${OUT_OF_MEMORY_KEYWORD}` }),
    )

    expect(outcome).toMatchObject({ kind: 'out_of_memory' })
    expect(events[events.length - 1]?.status).toBe('loading_model')
  })

  it('stops with a cancelled error when aborted', async () => {
    vi.useFakeTimers()
    const engine = createMockEngine({ render: async () => resultBlob })
    const controller = new AbortController()

    const running = engine.run(request(), () => {}, controller.signal).catch((e: unknown) => e)
    await vi.advanceTimersByTimeAsync(500)
    controller.abort()

    expect(await running).toMatchObject({ kind: 'cancelled' })
  })
})

describe('abortableSleep', () => {
  it('rejects immediately if already aborted', async () => {
    const controller = new AbortController()
    controller.abort()

    await expect(abortableSleep(1000, controller.signal)).rejects.toMatchObject({
      kind: 'cancelled',
    })
  })
})

describe('isMockEngineEnabled', () => {
  it('is on in development by default', () => {
    expect(isMockEngineEnabled({ DEV: true })).toBe(true)
  })

  it('can be turned off in development', () => {
    expect(isMockEngineEnabled({ DEV: true, VITE_ENABLE_MOCK_ENGINE: 'false' })).toBe(false)
  })

  it('is never on in production builds', () => {
    expect(isMockEngineEnabled({ DEV: false, VITE_ENABLE_MOCK_ENGINE: 'true' })).toBe(false)
  })
})
