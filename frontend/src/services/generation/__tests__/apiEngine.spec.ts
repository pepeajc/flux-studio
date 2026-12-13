import { describe, expect, it, vi } from 'vitest'

import {
  createApiEngine,
  MAX_STREAM_ERRORS,
  type ApiEngineDeps,
  type EventStream,
} from '../apiEngine'
import { EngineError, type GenerationRequest, type JobProgress } from '../types'
import { generationFixture, jobFixture } from '@/__tests__/fixtures'
import { ApiError, apiBaseUrl } from '@/services/api'
import type { JobResponse } from '@/types/api'

type Client = NonNullable<ApiEngineDeps['client']>

class FakeStream implements EventStream {
  onerror: ((event: Event) => void) | null = null
  closed = false
  private listener: ((event: MessageEvent<string>) => void) | null = null

  constructor(readonly url: string) {}

  addEventListener(_type: 'job', listener: (event: MessageEvent<string>) => void) {
    this.listener = listener
  }

  close() {
    this.closed = true
  }

  send(job: Partial<JobResponse>) {
    this.listener?.(new MessageEvent('job', { data: JSON.stringify(jobFixture(job)) }))
  }

  fail() {
    this.onerror?.(new Event('error'))
  }
}

const request: GenerationRequest = {
  image: new File(['x'], 'foto.png', { type: 'image/png' }),
  prompt: 'cambia el cielo',
  modelPreference: 'fast',
  parameters: { seed: 7, steps: 4, guidance: 3.5 },
}

function setup(req: GenerationRequest = request) {
  const streams: FakeStream[] = []
  const client = {
    createGeneration: vi.fn<Client['createGeneration']>(async () => generationFixture()),
    cancelJob: vi.fn<Client['cancelJob']>(async () => jobFixture({ status: 'running' })),
    getHistoryItem: vi.fn<Client['getHistoryItem']>(async () =>
      generationFixture({
        job: jobFixture({ status: 'completed' }),
        output: { ...generationFixture().input, id: 'out-1', filename: 'foto-editada.png' },
        engine: { id: 'mock', name: 'Motor simulado', simulated: true },
        seed_used: 7,
        duration_ms: 2900,
      }),
    ),
  }
  const engine = createApiEngine({
    client,
    openStream: (url) => {
      const stream = new FakeStream(url)
      streams.push(stream)
      return stream
    },
  })
  const progress: JobProgress[] = []
  const controller = new AbortController()
  const run = engine.run(req, (p) => progress.push(p), controller.signal)
  const stream = async () => {
    await vi.waitFor(() => expect(streams).toHaveLength(1))
    return streams[0]!
  }
  return { client, run, stream, progress, controller }
}

describe('api engine', () => {
  it('uploads the request as multipart form data', async () => {
    const { client, run, stream } = setup()
    ;(await stream()).send({ status: 'cancelled' })
    await run.catch(() => {})

    const form = client.createGeneration.mock.calls[0]![0]
    expect(form.get('prompt')).toBe('cambia el cielo')
    expect(form.get('model_preference')).toBe('fast')
    expect(JSON.parse(form.get('parameters') as string)).toEqual(request.parameters)
    expect((form.get('image') as File).name).toBe('foto.png')
    expect(form.has('lora')).toBe(false)
    expect(form.has('angle')).toBe(false)
    expect(form.has('max_input_side')).toBe(false)
  })

  it('sends the working-copy size when set', async () => {
    const { client, run, stream } = setup({ ...request, maxInputSide: 1024 })
    ;(await stream()).send({ status: 'cancelled' })
    await run.catch(() => {})

    const form = client.createGeneration.mock.calls[0]![0]
    expect(form.get('max_input_side')).toBe('1024')
  })

  it('sends the camera angle when there is one', async () => {
    const { client, run, stream } = setup({ ...request, modelPreference: 'angles', angle: 'low30' })
    ;(await stream()).send({ status: 'cancelled' })
    await run.catch(() => {})

    const form = client.createGeneration.mock.calls[0]![0]
    expect(form.get('model_preference')).toBe('angles')
    expect(form.get('angle')).toBe('low30')
  })

  it('sends the LoRA adapter in the backend shape', async () => {
    const { client, run, stream } = setup({
      ...request,
      lora: { adapterId: 'lora-1', scale: 0.5 },
    })
    ;(await stream()).send({ status: 'cancelled' })
    await run.catch(() => {})

    const form = client.createGeneration.mock.calls[0]![0]
    expect(JSON.parse(form.get('lora') as string)).toEqual({ adapter_id: 'lora-1', scale: 0.5 })
  })

  it('follows the job events and resolves with the stored result', async () => {
    const { run, stream, progress } = setup()
    const events = await stream()
    expect(events.url).toBe(`${apiBaseUrl}/jobs/job-1/events`)

    events.send({ status: 'loading_model' })
    events.send({ status: 'running', step: 2, total_steps: 4 })
    events.send({ status: 'completed' })
    const result = await run

    expect(progress).toEqual([
      { status: 'queued' },
      { status: 'loading_model' },
      { status: 'running', step: 2, totalSteps: 4 },
      { status: 'completed' },
    ])
    expect(result).toEqual({
      generationId: 'gen-1',
      imageUrl: `${apiBaseUrl}/assets/out-1`,
      downloadUrl: `${apiBaseUrl}/assets/out-1?download=true`,
      engineId: 'mock',
      engineName: 'Motor simulado',
      simulated: true,
      seed: 7,
      durationMs: 2900,
    })
    expect(events.closed).toBe(true)
  })

  it('rejects with the server error kind when the job fails', async () => {
    const { run, stream } = setup()
    ;(await stream()).send({
      status: 'failed',
      error: { kind: 'out_of_memory', message: 'No hay memoria suficiente.' },
    })

    await expect(run).rejects.toMatchObject({
      kind: 'out_of_memory',
      message: 'No hay memoria suficiente.',
    })
  })

  it('maps an interrupted job to its own kind', async () => {
    const { run, stream } = setup()
    ;(await stream()).send({
      status: 'failed',
      error: { kind: 'interrupted', message: 'Cerrada.' },
    })

    await expect(run).rejects.toMatchObject({ kind: 'interrupted' })
  })

  it('cancels through the API and waits for the confirmation', async () => {
    const { client, run, stream, controller } = setup()
    const events = await stream()

    controller.abort()
    expect(client.cancelJob).toHaveBeenCalledWith('job-1')
    let settled = false
    void run.catch(() => (settled = true))
    await Promise.resolve()
    expect(settled).toBe(false) // not cancelled until the API says so

    events.send({ status: 'cancelled' })
    await expect(run).rejects.toMatchObject({ kind: 'cancelled' })
  })

  it('turns a refused upload into a typed error', async () => {
    const client = {
      createGeneration: vi.fn<Client['createGeneration']>(async () => {
        throw new ApiError('http', 'Ningún motor está instalado todavía.', 409, 'not_installed')
      }),
      cancelJob: vi.fn<Client['cancelJob']>(),
      getHistoryItem: vi.fn<Client['getHistoryItem']>(),
    }
    const engine = createApiEngine({ client, openStream: () => new FakeStream('') })

    await expect(engine.run(request, () => {}, new AbortController().signal)).rejects.toMatchObject(
      { kind: 'not_installed', message: 'Ningún motor está instalado todavía.' },
    )
  })

  it('reports a connection error when the API is unreachable', async () => {
    const client = {
      createGeneration: vi.fn<Client['createGeneration']>(async () => {
        throw new ApiError('network', 'No se pudo conectar con la API')
      }),
      cancelJob: vi.fn<Client['cancelJob']>(),
      getHistoryItem: vi.fn<Client['getHistoryItem']>(),
    }
    const engine = createApiEngine({ client, openStream: () => new FakeStream('') })

    await expect(
      engine.run(request, () => {}, new AbortController().signal),
    ).rejects.toBeInstanceOf(EngineError)
  })

  it('tolerates stream blips but gives up after repeated errors', async () => {
    const { run, stream } = setup()
    const events = await stream()

    events.fail()
    events.send({ status: 'running', step: 1, total_steps: 4 }) // reconnected: counter resets
    for (let i = 0; i < MAX_STREAM_ERRORS; i++) events.fail()

    await expect(run).rejects.toMatchObject({ kind: 'connection' })
    expect(events.closed).toBe(true)
  })
})
