import { api, ApiError, assetUrl, jobEventsUrl } from '@/services/api'
import type { GenerationResponse, JobResponse, ServerErrorKind } from '@/types/api'
import {
  EngineError,
  type EngineErrorKind,
  type GenerationEngine,
  type GenerationResult,
  type JobProgress,
} from './types'

/** Consecutive stream errors (with no message in between) before giving up on the job. */
export const MAX_STREAM_ERRORS = 3

const LOST_CONNECTION = 'Se perdió la conexión con la API durante la edición.'

const SERVER_KINDS: Partial<Record<ServerErrorKind, EngineErrorKind>> = {
  not_installed: 'not_installed',
  out_of_memory: 'out_of_memory',
  license: 'license',
  auth: 'auth',
  quota: 'quota',
  content: 'content',
  invalid_input: 'invalid_input',
  inference: 'inference',
  cancelled: 'cancelled',
  interrupted: 'interrupted',
}

export function toEngineError(error: unknown): EngineError {
  if (error instanceof EngineError) return error
  if (error instanceof ApiError) {
    if (error.kind === 'network' || error.kind === 'timeout') {
      return new EngineError('connection', error.message)
    }
    const kind = (error.serverKind && SERVER_KINDS[error.serverKind]) || 'inference'
    return new EngineError(kind, error.message)
  }
  return new EngineError('inference', 'La edición falló por un error inesperado.')
}

export function toProgress(job: JobResponse): JobProgress {
  return job.step !== null && job.total_steps !== null
    ? { status: job.status, step: job.step, totalSteps: job.total_steps }
    : { status: job.status }
}

export function toResult(generation: GenerationResponse): GenerationResult {
  if (!generation.output || !generation.engine) {
    throw new EngineError('inference', 'La edición terminó sin imagen de resultado.')
  }
  return {
    generationId: generation.id,
    imageUrl: assetUrl(generation.output.id),
    downloadUrl: assetUrl(generation.output.id, true),
    engineId: generation.engine.id,
    engineName: generation.engine.name,
    simulated: generation.engine.simulated,
    seed: generation.seed_used ?? 0,
    durationMs: generation.duration_ms ?? 0,
  }
}

/** The subset of EventSource this engine uses, so tests can provide a fake. */
export interface EventStream {
  addEventListener(type: 'job', listener: (event: MessageEvent<string>) => void): void
  onerror: ((event: Event) => void) | null
  close(): void
}

export interface ApiEngineDeps {
  client?: Pick<typeof api, 'createGeneration' | 'cancelJob' | 'getHistoryItem'>
  openStream?: (url: string) => EventStream
}

/**
 * Runs edits on the backend: uploads with POST /generations, follows the job over SSE
 * (`job` events) and fetches the finished generation. Cancelling asks the API to cancel and
 * waits for the `cancelled` event, so the UI only says "cancelled" once it really is.
 */
export function createApiEngine(deps: ApiEngineDeps = {}): GenerationEngine {
  const client = deps.client ?? api
  const openStream =
    deps.openStream ?? ((url: string) => new EventSource(url) as unknown as EventStream)

  return {
    async run(request, onProgress, signal) {
      if (signal.aborted) throw new EngineError('cancelled', 'Edición cancelada.')

      const form = new FormData()
      form.append('image', request.image, request.image.name)
      form.append('prompt', request.prompt)
      form.append('model_preference', request.modelPreference)
      form.append('parameters', JSON.stringify(request.parameters))
      if (request.maxInputSide) form.append('max_input_side', String(request.maxInputSide))
      if (request.angle) form.append('angle', request.angle)
      if (request.effect) form.append('effect', JSON.stringify(request.effect))
      if (request.lora) {
        form.append(
          'lora',
          JSON.stringify({ adapter_id: request.lora.adapterId, scale: request.lora.scale }),
        )
      }

      let created: GenerationResponse
      try {
        created = await client.createGeneration(form)
      } catch (error) {
        throw toEngineError(error)
      }
      const jobId = created.job.id
      onProgress(toProgress(created.job))

      return new Promise<GenerationResult>((resolve, reject) => {
        const stream = openStream(jobEventsUrl(jobId))
        let settled = false
        let streamErrors = 0

        const onAbort = () => {
          // Ask, then wait for the `cancelled` event. If the job already finished, the request
          // fails with a conflict and the terminal event that is on its way settles the run.
          client.cancelJob(jobId).catch(() => {})
        }

        const settle = (outcome: () => void) => {
          if (settled) return
          settled = true
          stream.close()
          signal.removeEventListener('abort', onAbort)
          outcome()
        }

        signal.addEventListener('abort', onAbort, { once: true })

        stream.addEventListener('job', (event) => {
          streamErrors = 0
          const job = JSON.parse(event.data) as JobResponse
          onProgress(toProgress(job))

          if (job.status === 'completed') {
            settle(() => {
              client
                .getHistoryItem(created.id)
                .then((generation) => resolve(toResult(generation)))
                .catch((error: unknown) => reject(toEngineError(error)))
            })
          } else if (job.status === 'cancelled') {
            settle(() => reject(new EngineError('cancelled', 'Edición cancelada.')))
          } else if (job.status === 'failed') {
            const kind = (job.error && SERVER_KINDS[job.error.kind]) || 'inference'
            const message = job.error?.message ?? 'La edición falló.'
            settle(() => reject(new EngineError(kind, message)))
          }
        })

        // EventSource reconnects on its own and the API resends the current state, so a
        // blip is harmless. Give up only after several errors in a row.
        stream.onerror = () => {
          streamErrors += 1
          if (streamErrors >= MAX_STREAM_ERRORS) {
            settle(() => reject(new EngineError('connection', LOST_CONNECTION)))
          }
        }
      })
    },
  }
}
