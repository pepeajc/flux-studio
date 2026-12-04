import { randomSeed } from '@/modules/editor/parameters'
import { renderMockResult } from './renderMock'
import { EngineError, type GenerationEngine, type JobProgress } from './types'

/**
 * Development-only engine that walks through the real job states with realistic pacing and
 * returns a visibly marked image. It lets the whole Editor flow be built and tested before any
 * model or backend job exists (phase 2). Never enabled in production builds (see index.ts).
 *
 * Prompt keywords to exercise error handling:
 * - `#fallo`   → fails mid-run with an `inference` error
 * - `#memoria` → fails while loading the model with an `out_of_memory` error
 */

export const MOCK_ENGINE_ID = 'mock'
export const FAIL_KEYWORD = '#fallo'
export const OUT_OF_MEMORY_KEYWORD = '#memoria'

/** Total time spent on denoising steps, regardless of how many steps are requested. */
const RUN_BUDGET_MS = 2_000

export interface MockEngineOptions {
  render?: (image: File, seed: number) => Promise<Blob>
  sleep?: (ms: number, signal: AbortSignal) => Promise<void>
  now?: () => number
}

export function abortableSleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) return reject(new EngineError('cancelled', 'Edición cancelada.'))
    const timer = setTimeout(resolve, ms)
    signal.addEventListener(
      'abort',
      () => {
        clearTimeout(timer)
        reject(new EngineError('cancelled', 'Edición cancelada.'))
      },
      { once: true },
    )
  })
}

export function createMockEngine(options: MockEngineOptions = {}): GenerationEngine {
  const render = options.render ?? renderMockResult
  const sleep = options.sleep ?? abortableSleep
  const now = options.now ?? (() => performance.now())

  return {
    id: MOCK_ENGINE_ID,
    name: 'Motor simulado',
    simulated: true,

    async run(request, onProgress, signal) {
      const started = now()
      const seed = request.parameters.seed ?? randomSeed()
      const emit = (progress: JobProgress) => onProgress(progress)

      emit({ status: 'queued' })
      await sleep(150, signal)
      emit({ status: 'preparing' })
      await sleep(300, signal)
      emit({ status: 'loading_model' })
      await sleep(600, signal)
      if (request.prompt.includes(OUT_OF_MEMORY_KEYWORD)) {
        throw new EngineError('out_of_memory', 'No hay memoria suficiente para cargar el modelo.')
      }

      const totalSteps = request.parameters.steps
      const stepMs = RUN_BUDGET_MS / totalSteps
      for (let step = 1; step <= totalSteps; step++) {
        emit({ status: 'running', step, totalSteps })
        await sleep(stepMs, signal)
        if (step === Math.ceil(totalSteps / 2) && request.prompt.includes(FAIL_KEYWORD)) {
          throw new EngineError('inference', 'El motor falló a mitad de la edición.')
        }
      }

      emit({ status: 'saving' })
      const image = await render(request.image, seed)
      await sleep(200, signal)
      emit({ status: 'completed' })

      return {
        image,
        engineId: MOCK_ENGINE_ID,
        engineName: 'Motor simulado',
        simulated: true,
        seed,
        durationMs: Math.round(now() - started),
      }
    },
  }
}
